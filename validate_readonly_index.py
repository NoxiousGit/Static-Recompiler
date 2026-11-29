"""Prepare differential input for the original and indexed LLVM readonly readers."""

import argparse
from pathlib import Path
import random
import re
import struct

from lower import readonly_intervals


WIDTHS = (1, 2, 4, 8)
GLOBAL = re.compile(r"@guest_ro(\d+) = private constant \[(\d+) x i8\]")
READER = re.compile(r"define internal \{ i\d+, i1 \} @guest_read_ro([1248])\(")
RANGE = re.compile(r"sub i32 %address, (\d+).*?ptr @guest_ro(\d+),", re.S)


def block(lines, end):
    result = []
    for line in lines:
        result.append(line)
        if line == end:
            return "".join(result)
    raise ValueError(f"Missing end marker {end!r}")


def extract(path):
    constants = []
    indexes = []
    readers = {}
    with path.open(encoding="ascii") as ir:
        for line in ir:
            if GLOBAL.match(line):
                constants.append(line)
            elif line.startswith("@guest_ro_index"):
                indexes.append(line + block(ir, "]\n"))
            elif match := READER.match(line):
                readers[int(match[1])] = line + block(ir, "}\n")
    if readers.keys() != set(WIDTHS):
        raise ValueError(f"Incomplete readonly readers in {path}")
    return constants, indexes, readers


def compare_function(width, linear, indexed):
    kind = f"{{ i{8 * width}, i1 }}"
    return f"""define zeroext i1 @compare_ro{width}(i32 %address) {{
    %expected = call {kind} @guest_linear_ro{width}(i32 %address)
    %actual = call {kind} @guest_indexed_ro{width}(i32 %address)
    %ev = extractvalue {kind} %expected, 0
    %av = extractvalue {kind} %actual, 0
    %ef = extractvalue {kind} %expected, 1
    %af = extractvalue {kind} %actual, 1
    %same_value = icmp eq i{8 * width} %ev, %av
    %same_flag = icmp eq i1 %ef, %af
    %ok = and i1 %same_value, %same_flag
    ret i1 %ok
}}
""" + linear.replace("@guest_read_ro", "@guest_linear_ro") + indexed.replace(
        "@guest_read_ro", "@guest_indexed_ro")


def prepare(original, candidate, output):
    constants, _, legacy = extract(original)
    new_constants, indexes, indexed = extract(candidate)
    if constants != new_constants or len(indexes) != len(WIDTHS):
        raise ValueError("Readonly bytes changed or indexed readers are missing")
    lengths = {int(m[1]): int(m[2]) for line in constants if (m := GLOBAL.match(line))}
    sources = [(n, int(base), int(region)) for n, reader in legacy.items() for base, region in RANGE.findall(reader)]
    if not sources:
        raise ValueError("Missing original reader ranges")
    bits = (1 << 32) - 1
    addresses = {0, bits}
    for width, base, region in sources:
        last = base + lengths[region] - width
        for boundary in (base, last):
            addresses.update((boundary + delta) & bits for delta in range(-8, 9))
    generator = random.Random(17)
    addresses.update(generator.getrandbits(32) for _ in range(2048))
    output.mkdir(parents=True, exist_ok=True)
    functions = [compare_function(n, legacy[n], indexed[n]) for n in WIDTHS]
    (output / "readonly-compare.ll").write_text("".join(constants + indexes + functions), encoding="ascii")
    (output / "readonly-addresses.bin").write_bytes(struct.pack(f"<{len(addresses)}I", *sorted(addresses)))
    print(f"{len(addresses)} addresses across {len(WIDTHS)} access widths")


def check_overlap():
    # The first compact range overlays a subset of a larger source at the same virtual address.
    regions = [(0, 4, b"1234"), (1, 0, b"abcdefghijkl"), (2, 0xfffffff8, b"abcdefgh")]
    for width in WIDTHS:
        valid = [region for region in regions if len(region[2]) >= width and region[1] % min(width, 4) == 0]
        intervals = readonly_intervals(valid, width)
        for address in (*range(16), *range(0xfffffff4, 1 << 32)):
            original = next(((base, index) for index, base, data in valid
                             if base <= address <= base + len(data) - width), None)
            indexed = next(((base, index) for lo, hi, base, index in intervals if lo <= address <= hi), None)
            if original != indexed:
                raise ValueError(f"Readonly priority differs at {address:#x} for width {width}")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("original", type=Path)
    cli.add_argument("indexed", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    check_overlap()
    prepare(args.original, args.indexed, args.output)
