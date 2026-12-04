"""Differential test of the track geometry against the original bytes in Unicorn.

Usage: uv run --with unicorn python -m indy500.tests.test_track [positions]

Part 1 runs 0000:2D01-2EAD and the rebuild on random plane positions. Part 2 calls
0000:4779 for every distance along the track with several lateral positions. In both the
whole 64 KB data segment must match.
"""
import collections, random, struct, sys

from unicorn import UC_HOOK_CODE, UcError
from unicorn.x86_const import (UC_X86_REG_AX, UC_X86_REG_BX, UC_X86_REG_CS,
                               UC_X86_REG_DS, UC_X86_REG_SP, UC_X86_REG_SS)

from indy500.core import car_state
from indy500.track import track as k
from indy500.core.memory import Memory
from indy500.tests.machine import DATA, DATA_IMAGE, STACK, machine

POSITION, POSITION_END, DIRECTION, RETURN = 0x2D01, 0x2EAE, 0x4779, 0xFFF0
reached = []


def stop_at_end(uc, address, size, data):
    if address == POSITION_END:
        reached.append(True)
        uc.emu_stop()


def run(start, registers=()):
    """Run from start; return the data segment, or None after a fault."""
    machine.mem_write(STACK + 0xEFFE, struct.pack("<H", RETURN))
    for register, value in ((UC_X86_REG_CS, 0), (UC_X86_REG_DS, DATA >> 4),
                            (UC_X86_REG_SS, STACK >> 4), (UC_X86_REG_SP, 0xEFFE),
                            *registers):
        machine.reg_write(register, value)
    reached.clear()
    try:
        machine.emu_start(start, RETURN if start == DIRECTION else 0, count=2000)
    except UcError:
        return None
    return bytes(machine.mem_read(DATA, 0x10000))


def coordinate(rng, half):
    pick = rng.random()
    if pick < 0.15:
        return rng.randrange(0x10000)
    if pick < 0.35:                             # on and next to the borders of the parts
        return (rng.choice((-1, 1)) * half + rng.randrange(-3, 4)) & 0xFFFF
    if pick < 0.5:
        return rng.randrange(-200, 200) & 0xFFFF
    return rng.randrange(-15500, 15500) & 0xFFFF


def positions(count, rng, seen):
    m = Memory(DATA_IMAGE)
    machine.mem_write(DATA, bytes(m.data))
    for number in range(count):
        m[car_state.X] = coordinate(rng, k.HALF_X)
        m[car_state.Y] = coordinate(rng, rng.choice((k.HALF_Y, k.HALF_Y, 8500)))
        for address in (k.ALONG_LAP, k.LATERAL, k.LIMIT_INNER, k.LIMIT_OUTER):
            m[address] = rng.randrange(0x10000)
        machine.mem_write(DATA, bytes(m.data))
        a = run(POSITION)
        if a is not None and not reached:
            sys.exit(f"position {number}: the original did not reach the end")
        try:
            k.track_position(m)
            b = bytes(m.data)
        except ZeroDivisionError:
            b = None
        except OverflowError:                   # the original reads outside a table
            seen["position outside a table, not compared"] += 1
            continue
        if a is None or b is None:
            if (a is None) != (b is None):
                sys.exit(f"position {number}: fault only in "
                         f"{'original' if a is None else 'rebuild'}")
            seen["position divide fault in both"] += 1
            continue
        if a != b:
            where = [f"{i:04X}: {a[i]:02X} != {b[i]:02X}" for i in range(0x10000) if a[i] != b[i]]
            sys.exit(f"position {number} X {m[car_state.X]:04X} Y {m[car_state.Y]:04X}: {where[:12]}")
        seen["position identical"] += 1


def directions(rng, seen):
    m = Memory(DATA_IMAGE)
    machine.mem_write(DATA, bytes(m.data))
    words = (k.TRACK_ANGLE, k.ACROSS_SLOPE, k.ALONG_SLOPE, k.ROAD_HEIGHT)
    edges = [0xCF, 0xD0, 0xD0 + 0x2B, 0xD0 + 0x2C, 0xD0 + 0x2D, 0xD0 + 0x40, 0xD0 + 0x41]
    for along in range(0x10000):
        laterals = [rng.choice(edges), rng.randrange(0xD0, 641), rng.randrange(-50, 700),
                    rng.randrange(0x10000)]
        for lateral in laterals:
            lateral &= 0xFFFF
            junk = rng.randbytes(2)
            for address in words:
                m.data[address:address + 2] = junk
                machine.mem_write(DATA + address, junk)
            registers = ((UC_X86_REG_AX, along), (UC_X86_REG_BX, lateral))
            a = run(DIRECTION, registers)
            if a is None:
                sys.exit(f"direction {along:04X} {lateral:04X}: the original faulted")
            try:
                k.track_direction(m, along, lateral)
            except OverflowError:
                seen["direction outside a table, not compared"] += 1
                m = Memory(a)
                continue
            if a != m.data:
                where = [f"{i:04X}: {a[i]:02X} != {m.data[i]:02X}" for i in range(0x10000)
                         if a[i] != m.data[i]]
                sys.exit(f"direction {along:04X} {lateral:04X}: {where[:12]}")
            seen["direction identical"] += 1


def main():
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 200000
    machine.hook_add(UC_HOOK_CODE, stop_at_end)
    rng, seen = random.Random(500), collections.Counter()
    positions(count, rng, seen)
    directions(rng, seen)
    print(dict(seen))


if __name__ == "__main__":
    main()
