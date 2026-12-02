"""Differential test of the conversion of a track position to a plane position (9414).

Usage: uv run --with unicorn python -m indy500.tests.test_plane [cases]

Compares the whole 64 KB data segment after 0000:9414 with the rebuild, for every distance
round the lap in steps, random lateral positions and random values.
"""
import collections, random, struct, sys

from unicorn import UC_HOOK_CODE, UcError
from unicorn.x86_const import (UC_X86_REG_AX, UC_X86_REG_BX, UC_X86_REG_CS, UC_X86_REG_DS,
                               UC_X86_REG_SP, UC_X86_REG_SS)

from indy500.sim import plane
from indy500.sim import wall_response as w
from indy500.tests.test_wall_response import DATA, DATA_IMAGE, STACK, machine

RETURN = 0xFFF2
stops, reached = set(), []


def watch(uc, address, size, data):
    if address in stops:
        reached.append(address)
        uc.emu_stop()


def original(state, along, lateral):
    machine.mem_write(DATA, bytes(state))
    machine.mem_write(STACK + 0xEFFE, struct.pack("<H", RETURN))
    for register, value in ((UC_X86_REG_CS, 0), (UC_X86_REG_DS, DATA >> 4),
                            (UC_X86_REG_SS, STACK >> 4), (UC_X86_REG_SP, 0xEFFE),
                            (UC_X86_REG_AX, along), (UC_X86_REG_BX, lateral)):
        machine.reg_write(register, value)
    stops.clear()
    stops.add(RETURN)
    reached.clear()
    try:
        machine.emu_start(0x9414, 0, count=2000)
    except UcError:
        return None
    return bytes(machine.mem_read(DATA, 0x10000)) if reached else None


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 40000
    machine.hook_add(UC_HOOK_CODE, watch)
    rng, seen = random.Random(500), collections.Counter()
    edges = (0, 1, 0x26AC, 0x26AB, 0x26AD, 0x3624, 0x363C, 0x3DE0, 0x4D58, 0x4D57, 0x4D59,
             0x7404, 0x7405, 0x7403, 0x8378, 0x8B38, 0x9AAF, 0x1B12, 0x1B13)
    for number in range(cases):
        along = rng.choice((number * 7 % 39600, rng.randrange(0x10000), rng.choice(edges),
                            (rng.choice(edges) + rng.randrange(-4, 5)) % 0x10000))
        if rng.random() < 0.3:                  # the places where the road changes shape
            shape = rng.choice((0x26AC, 0x26AC + 0xF78, 0x26AC + 0xF78 + 0x7BC, 0x4D58, 0x7404,
                                0x7404 + 0xF78, 0x7404 + 0xF78 + 0x7BC, 0x26AC + 0x294,
                                0x26AC + 0xCE4, 0x7404 + 0x294, 0x7404 + 0xCE4))
            along = (0x1B12 - shape - rng.randrange(-2, 3)) % 0x9AB0
        lateral = rng.choice((rng.randrange(0x10000), rng.randrange(0, 0x3000), 0xFC0, 0xFBF,
                              0xFD0,
                              rng.randrange(0xF0, 0x700), rng.randrange(0x7000, 0x10000)))
        m = w.Memory(DATA_IMAGE)
        m.data[0x9990:0x99A0] = rng.randbytes(16)
        a = original(m.data, along, lateral)
        try:
            plane.track_to_plane(m, along, lateral)
        except OverflowError:
            seen["outside the tables, not compared"] += 1
            continue
        if a is None:
            sys.exit(f"case {number} ({along:#x}, {lateral:#x}): the original does not end")
        if a != m.data:
            where = [f"{i:04X}: {a[i]:02X} != {m.data[i]:02X}" for i in range(0x10000)
                     if a[i] != m.data[i]]
            sys.exit(f"case {number} ({along:#x}, {lateral:#x}): {where[:8]}")
        seen["identical"] += 1
    print(dict(seen))


if __name__ == "__main__":
    main()
