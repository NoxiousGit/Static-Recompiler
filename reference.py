"""Run the original Mach-O section bytes on Unicorn's ARM1176 CPU model."""
import argparse
import itertools
import json
from pathlib import Path
from random import Random
import struct
import sys

from lower import FLAGS, MEMORY_BASE, MEMORY_SIZE, RETURN_PC, parse

RECORD = struct.Struct("<17I64s")
CPSR_MASK = sum(1 << bit for bit in FLAGS.values())


def mach_text(path):
    data = path.read_bytes()
    magic, cpu, subtype, filetype, ncmds, _, _ = struct.unpack_from("<7I", data)
    if (magic, cpu, subtype & 0xffffff, filetype) != (0xfeedface, 12, 6, 1):
        raise ValueError("expected an ARMv6 Mach-O object")
    cursor = 28
    for _ in range(ncmds):
        command, size = struct.unpack_from("<2I", data, cursor)
        if command == 1:
            count, = struct.unpack_from("<I", data, cursor + 48)
            for index in range(count):
                section = cursor + 56 + 68 * index
                name = data[section:section + 16].split(b"\0", 1)[0]
                segment = data[section + 16:section + 32].split(b"\0", 1)[0]
                if (segment, name) == (b"__TEXT", b"__text"):
                    addr, length, offset, _, _, nreloc = struct.unpack_from("<6I", data, section + 32)
                    if nreloc:
                        raise ValueError("reference object requires relocation handling")
                    return addr, data[offset:offset + length]
        cursor += size
    raise ValueError("missing Mach-O text")


def generate(out, macho, raw_export):
    sys.path.insert(0, str(Path(__file__).parent / "out" / "python"))
    import unicorn as uc
    from unicorn import arm_const as arm

    (entry, thumb, _, _), instructions = parse(raw_export)
    addr, code = mach_text(macho)
    if addr != entry or code != b"".join(i.code for i in instructions.values()):
        raise ValueError("Ghidra text and independent Mach-O section disagree")
    engine = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_ARM)
    engine.ctl_set_cpu_model(arm.UC_CPU_ARM_1176)
    engine.mem_map(entry, 4096)
    engine.mem_write(addr, code)
    engine.mem_protect(entry, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    engine.mem_map(MEMORY_BASE, 4096, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    gprs = [getattr(arm, f"UC_ARM_REG_R{i}") for i in range(13)]
    gprs.extend([arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC])
    seen, edges = set(), set()
    previous = None

    def trace(cpu, address, size, _):
        nonlocal previous
        mode = (cpu.reg_read(arm.UC_ARM_REG_CPSR) >> 5) & 1
        if (address not in instructions or size != len(instructions[address].code)
                or mode != instructions[address].mode):
            raise AssertionError(f"unexpected reference instruction at {address:#x}")
        seen.add(address)
        if previous is not None:
            edges.add((previous, address))
        previous = address

    engine.hook_add(uc.UC_HOOK_CODE, trace)
    rng = Random(0x632064)
    limits = (0, 1, 2, 8, 9, 10, 0x7fffffff, 0x80000000, 0xfffffffe, 0xffffffff)
    pairs = itertools.chain(itertools.product(range(32), repeat=2),
                            itertools.product(limits, repeat=2),
                            ((rng.getrandbits(32), rng.getrandbits(32)) for _ in range(2048)))
    with (out / "cases.bin").open("wb") as inputs, (out / "windows-armv6.bin").open("wb") as outputs:
        for count, (x, y) in enumerate(pairs, 1):
            regs = [rng.getrandbits(32) for _ in gprs]
            regs[:4] = x, y, thumb | 1, MEMORY_BASE + 4 * (count % 14)
            regs[13:] = MEMORY_BASE + 64, RETURN_PC, entry
            flags = rng.randrange(16) << 28
            memory = rng.randbytes(MEMORY_SIZE)
            inputs.write(RECORD.pack(*regs, flags, memory))
            engine.reg_write(arm.UC_ARM_REG_CPSR, flags | 0x10)
            for reg, value in zip(gprs, regs, strict=True):
                engine.reg_write(reg, value)
            engine.mem_write(MEMORY_BASE, memory)
            previous = None
            engine.emu_start(entry, RETURN_PC, count=40)
            if engine.reg_read(arm.UC_ARM_REG_PC) != RETURN_PC:
                raise AssertionError(f"ARMv6 reference never returned in case {count}")
            result = [engine.reg_read(reg) for reg in gprs]
            flags = engine.reg_read(arm.UC_ARM_REG_CPSR) & CPSR_MASK
            memory = bytes(engine.mem_read(MEMORY_BASE, MEMORY_SIZE))
            outputs.write(RECORD.pack(*result, flags, memory))

    if seen != set(instructions):
        raise AssertionError("at least one instruction went untested")
    for source, dest in ((0x08, 0x0c), (0x08, 0x14), (0x3c, 0x3e), (0x3c, 0x40),
                         (0x1c, 0x30), (0x20, 0x38), (0x42, 0x24)):
        if (entry + source, entry + dest) not in edges:
            raise AssertionError(f"expected reference edge {source:#x}->{dest:#x} was not taken")
    summary = {
        "reference": f"Windows Unicorn {uc.__version__}, ARM1176",
        "vectors": count, "record_bytes": RECORD.size, "instructions_visited": len(seen),
        "unique_edges": len(edges), "edges": [[hex(a), hex(b)] for a, b in sorted(edges)],
        "cpsr_mask": hex(CPSR_MASK)
    }
    (out / "windows-reference.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="ascii")
    print(f"{summary['reference']}: {count} vectors, {len(seen)} instructions, {len(edges)} edges")


def compare(out, memory_size=MEMORY_SIZE):
    record = struct.Struct(f"<17I{memory_size}s")
    expected = (out / "windows-armv6.bin").read_bytes()
    actual = (out / "galaxy-arm64.bin").read_bytes()
    if len(expected) % record.size or not expected or len(actual) != len(expected):
        raise AssertionError(f"bad output size: expected {len(expected)}, actual {len(actual)}")
    for index, (left, right) in enumerate(zip(record.iter_unpack(expected), record.iter_unpack(actual), strict=True)):
        if left != right:
            raise AssertionError(f"vector {index}: ARMv6={left!r}, ARM64={right!r}")
    print(f"{len(expected) // record.size} exact matches, {len(expected)} bytes per platform")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("generate", "compare"))
    parser.add_argument("out", type=Path)
    parser.add_argument("--memory-size", type=int, default=MEMORY_SIZE)
    args = parser.parse_args()
    if args.action == "generate":
        generate(args.out, args.out / "fixture.macho", args.out / "fixture.pcode.tsv")
    else:
        compare(args.out, args.memory_size)
