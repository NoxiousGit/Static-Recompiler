"""Compare the original reachability switches with their generated index tables."""

import argparse
from pathlib import Path
import re


DISPATCHERS = {"resume": "resume_dispatch", "guest_return": "return_dispatch",
               "guest_virtual_call": "virtual_dispatch"}
CASE = re.compile(r"i32 (\d+), label (%\w+)")


def compare(old, new):
    for label, table in DISPATCHERS.items():
        switch = re.search(rf"(?m)^{label}:\n.*?\bswitch i32 %\w+, label %bad_target \[(.*?)\n  \]",
                           old, re.S)
        index_data = re.search(rf"@{table}_index = [^\n]+constant \[(\d+) x i16\] \[(.*?)\n\]",
                               new, re.S)
        targets = re.search(rf"@{table}_destinations = [^\n]+constant \[(\d+) x ptr\] \[(.*?)\n\]",
                            new, re.S)
        lookup = re.search(rf"\bsub i32 (%\w+), (\d+)\n  %\w+ = icmp ult i32 %\w+, (\d+)\n"
                           rf"  br i1 %\w+, label %{table}_lookup, label %bad_target", new)
        if not all((switch, index_data, targets, lookup)):
            raise ValueError(f"Missing generated control flow for {label}")
        legacy = {int(number): destination for number, destination in CASE.findall(switch[1])}
        labels = re.findall(r"ptr blockaddress\(@translated, (%\w+)\)", targets[2])
        indices = list(map(int, re.findall(r"i16 (\d+)", index_data[2])))
        if labels[0] != "%bad_target" or len(indices) != int(index_data[1]) or len(labels) != int(targets[1]):
            raise ValueError(f"Invalid table shape for {label}")
        first, width = map(int, lookup.groups()[1:])
        if width != len(indices):
            raise ValueError(f"Index guard size differs for {label}")
        recovered = {first + slot: labels[value] for slot, value in enumerate(indices) if value}
        for address, target in legacy.items():
            if target != "%done":
                continue
            host_check = (f"icmp eq i32 {lookup[1]}, {address}\n")
            if host_check not in new or f"label %done, label %{table}_bounds" not in new:
                raise ValueError("Host return sentinel changed")
            recovered[address] = "%done"
        if recovered != legacy:
            delta = recovered.items() ^ legacy.items()
            raise ValueError(f"Destinations differ in {label}: {sorted(delta)[:8]}")
        print(f"{label}: {len(legacy)} identical targets, {len(indices)} checked encoded addresses")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    compare(args.reference.read_text(encoding="utf-8"), args.candidate.read_text(encoding="utf-8"))
