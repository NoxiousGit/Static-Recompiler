"""Resolve already-defined ARM-to-ARM Mach-O BR24 branches at a fixed layout."""

import argparse
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import struct


@dataclass(frozen=True)
class Section:
    ordinal: int
    name: bytes
    segment: bytes
    header: int
    address: int
    size: int
    file_offset: int
    reloc_offset: int
    reloc_count: int

    def contains(self, address):
        return self.address <= address < self.address + self.size


def parse_object(data):
    magic, cpu, subtype, kind, commands, length, _ = struct.unpack_from("<7I", data)
    if (magic, cpu, subtype & 0xffffff, kind) != (0xfeedface, 12, 6, 1):
        raise ValueError("expected little-endian ARMv6 MH_OBJECT")
    header_end = 28 + length
    if header_end > len(data):
        raise ValueError("truncated Mach-O load commands")
    sections = {}
    symtab = None
    cursor = 28
    for _ in range(commands):
        tag, size = struct.unpack_from("<2I", data, cursor)
        if size < 8 or cursor + size > header_end:
            raise ValueError("invalid Mach-O load command")
        if tag == 1:
            nsects, = struct.unpack_from("<I", data, cursor + 48)
            if 56 + nsects * 68 != size:
                raise ValueError("invalid ARM32 LC_SEGMENT size")
            for index in range(nsects):
                offset = cursor + 56 + index * 68
                name, segment, addr, count, fileoff, _, reloff, nreloc = struct.unpack_from(
                    "<16s16s6I", data, offset
                )
                ordinal = len(sections) + 1
                sections[ordinal] = Section(ordinal, name.rstrip(b"\0"), segment.rstrip(b"\0"),
                                            offset, addr, count, fileoff, reloff, nreloc)
        elif tag == 2:
            if size != 24 or symtab is not None:
                raise ValueError("invalid LC_SYMTAB")
            symtab = struct.unpack_from("<4I", data, cursor + 8)
        cursor += size
    if cursor != header_end:
        raise ValueError("Mach-O load-command length mismatch")
    return sections, symtab


def defined_symbol(data, symtab, index):
    if symtab is None:
        raise ValueError("external relocation requires LC_SYMTAB")
    fileoff, count, stroff, strsize = symtab
    if index >= count or fileoff + 12 * count > len(data) or stroff + strsize > len(data):
        raise ValueError("invalid Mach-O symbol table index or extent")
    stridx, kind, section, desc, value = struct.unpack_from("<IBBHI", data, fileoff + 12 * index)
    if stridx >= strsize:
        raise ValueError("invalid symbol name offset")
    end = data.find(b"\0", stroff + stridx, stroff + strsize)
    if end < 0:
        raise ValueError("unterminated Mach-O symbol name")
    name = data[stroff + stridx:end].decode("ascii")
    if kind & 0xee != 0x0e or not section:
        raise ValueError(f"unresolved or non-section symbol {name}")
    if desc & 0x8:
        raise ValueError(f"ARM/Thumb BR24 interworking requires a separate relocation path: {name}")
    return name, section, value


def apply_br24(data):
    sections, symtab = parse_object(data)
    linked = bytearray(data)
    ledger = []
    for section in sections.values():
        if not section.reloc_count:
            continue
        if ((section.segment, section.name) != (b"__TEXT", b"__text")
                or section.file_offset + section.size > len(data)
                or section.reloc_offset + 8 * section.reloc_count > len(data)):
            raise ValueError("unsupported relocation section or extent")

        seen = set()
        for index in range(section.reloc_count):
            offset, info = struct.unpack_from("<2I", data, section.reloc_offset + 8 * index)
            flags = info >> 24
            symbol = info & 0xffffff
            if offset & 0x80000000 or flags not in (0x55, 0x5d):
                raise ValueError(f"unsupported relocation flags {flags:#x}")
            if offset in seen or offset % 4 or offset + 4 > section.size:
                raise ValueError("invalid ARM BR24 relocation offset")
            seen.add(offset)
            pc = section.address + offset
            fileoff = section.file_offset + offset
            word, = struct.unpack_from("<I", data, fileoff)
            if word >> 28 == 0xf or (word & 0x0e000000) != 0x0a000000:
                raise ValueError("ARM BR24 currently expects ARM B/BL")
            immediate = word & 0xffffff
            signed = (immediate ^ 0x800000) - 0x800000
            decoded = pc + 8 + signed * 4
            if flags == 0x5d:
                name, ordinal, value = defined_symbol(data, symtab, symbol)
                if pc >= 0x02000000 or ordinal != section.ordinal or not section.contains(value):
                    raise ValueError(f"unsupported symbol placement for {name}")
                target = value + decoded
            else:
                if symbol != section.ordinal:
                    raise ValueError("ARM BR24 section relocation references a different section")
                name, target = "__TEXT,__text", decoded
            delta = target - pc - 8
            if not section.contains(target) or target % 4 or not -(1 << 25) <= delta < 1 << 25:
                raise ValueError(f"ARM BR24 target {target:#x} is not encodable in the text section")
            replacement = (word & 0xff000000) | ((delta >> 2) & 0xffffff)
            struct.pack_into("<I", linked, fileoff, replacement)
            ledger.append({
                "site": hex(pc), "binding": "symbol" if flags == 0x5d else "section",
                "symbol": name, "target": hex(target),
                "input_word": f"{word:08x}", "output_word": f"{replacement:08x}",
            })
        # Ghidra imports this fixed-layout analysis view without reapplying BR24.
        struct.pack_into("<2I", linked, section.header + 48, 0, 0)
    if not ledger:
        raise ValueError("no ARM BR24 relocations found")
    return linked, ledger


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("destination", type=Path)
    cli.add_argument("ledger", type=Path)
    args = cli.parse_args()
    if len({p.resolve() for p in (args.source, args.destination, args.ledger)}) != 3:
        cli.error("source, destination and ledger must be distinct paths")
    original = args.source.read_bytes()
    linked, ledger = apply_br24(original)
    args.destination.write_bytes(linked)
    args.ledger.write_text(json.dumps({
        "input_sha256": hashlib.sha256(original).hexdigest(),
        "output_sha256": hashlib.sha256(linked).hexdigest(),
        "relocations": ledger,
    }, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

