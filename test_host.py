"""Compare translated Windows DLLs with Unicorn-generated ARMv6 states."""
import argparse
import ctypes
from pathlib import Path
import struct
from lower import Lower, parse

RECORD = struct.Struct('<17I64s')

def generate(source, output, indexed):
    meta, insns = parse(source)
    ir = Lower(meta, insns, shared_returns=True, indexed_dispatch=indexed).render()
    if indexed and '@return_dispatch_index' not in ir:
        raise ValueError('fixture did not exercise indexed return dispatch')
    output.write_text(ir, encoding='ascii')

def compare(library, corpus):
    dll = ctypes.CDLL(str(library.resolve()))
    translated = dll.translated
    translated.argtypes = [ctypes.c_void_p]
    translated.restype = ctypes.c_int
    inputs = (corpus / 'cases.bin').read_bytes()
    expected = (corpus / 'windows-armv6.bin').read_bytes()
    if not inputs or len(inputs) != len(expected) or len(inputs) % RECORD.size:
        raise ValueError('invalid reference corpus')
    for pos in range(0, len(inputs), RECORD.size):
        state = ctypes.create_string_buffer(inputs[pos:pos + RECORD.size], RECORD.size)
        status = translated(state)
        if status or state.raw != expected[pos:pos + RECORD.size]:
            raise AssertionError(f'vector {pos // RECORD.size}: status={status} or state mismatch')
    sample = bytearray(inputs[:RECORD.size])
    for register, value, wanted in ((3, 0x1fff8, 1), (3, struct.unpack_from('<I', sample, 12)[0] + 1, 1),
                                    (2, struct.unpack_from('<I', sample, 8)[0] & ~1, 2),
                                    (2, struct.unpack_from('<I', sample, 8)[0] + 2, 2)):
        invalid = bytearray(sample)
        struct.pack_into('<I', invalid, register * 4, value)
        state = ctypes.create_string_buffer(bytes(invalid), RECORD.size)
        if translated(state) != wanted:
            raise AssertionError(f'expected rejection status {wanted}')
    print(f'{library.name}: {len(inputs) // RECORD.size} exact matches, 4 rejection checks')

if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('action', choices=['generate', 'compare'])
    p.add_argument('source', type=Path)
    p.add_argument('destination', type=Path)
    p.add_argument('--indexed', action='store_true')
    a = p.parse_args()
    if a.action == 'generate': generate(a.source, a.destination, a.indexed)
    else: compare(a.source, a.destination)
