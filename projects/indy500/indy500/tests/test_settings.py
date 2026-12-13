"""Differential test of the car settings against the original bytes in Unicorn.

Usage: uv run --with unicorn python -m indy500.tests.test_settings [cases]

Each case presses one key on a random state: "." (3BE8), "," (3BDC) or Enter (3B9E) on a
setting item, a turbo boost key (3AA0) or an anti-roll bar key (3AB6, 3AC7, 3AD8, 3AE9).
The whole 64 KB data segment must match.
"""
import collections, random, struct, sys

from unicorn import UcError
from unicorn.x86_const import (UC_X86_REG_BX, UC_X86_REG_CS, UC_X86_REG_DS,
                               UC_X86_REG_SP, UC_X86_REG_SS)

from indy500.race import settings as s
from indy500.physics import tyres as y
from indy500.core.car_state import tyre_field
from indy500.core.memory import Memory
from indy500.tests.machine import DATA, DATA_IMAGE, STACK, finished, machine

RETURN = 0xFFF0
CHANGE = {1: 0x3BE8, -1: 0x3BDC}
CONFIRM, BOOST_KEY = 0x3B9E, 0x3AA0
BARS = {(s.FRONT_BAR, -1): 0x3AB6, (s.FRONT_BAR, 1): 0x3AC7,
        (s.REAR_BAR, -1): 0x3AD8, (s.REAR_BAR, 1): 0x3AE9}


def original(state, start, bx=0):
    """Return the data segment after the key, or None after a fault."""
    machine.mem_write(DATA, bytes(state))
    machine.mem_write(STACK + 0xEFFE, struct.pack("<H", RETURN))
    for register, value in ((UC_X86_REG_CS, 0), (UC_X86_REG_DS, DATA >> 4),
                            (UC_X86_REG_SS, STACK >> 4), (UC_X86_REG_SP, 0xEFFE),
                            (UC_X86_REG_BX, bx)):
        machine.reg_write(register, value)
    finished.clear()
    try:
        machine.emu_start(start, 0, count=500)
    except UcError:
        return None
    return bytes(machine.mem_read(DATA, 0x10000)) if finished else None


def around(rng, low, high, step):
    """A value near the limits of a setting, inside them, or anything."""
    pick = rng.random()
    if pick < 0.45:
        return rng.choice((low, high)) + rng.choice((-step, -1, 0, 1, step)) & 0xFFFF
    if pick < 0.9:
        return rng.randrange(low, high + 1, abs(step) or 1) & 0xFFFF
    return rng.randrange(0x10000)


def random_state(rng):
    m = Memory(DATA_IMAGE)
    for address in range(0x95E0, 0x98A0):
        m.data[address] = rng.randrange(256)
    for setting in s.SETTINGS.values():
        m[setting.stored] = around(rng, setting.low, setting.high, setting.step)
    m[s.FUEL_SETTING] = around(rng, s.FUEL_STEP, s.FUEL_FULL, s.FUEL_STEP)
    for wheel in range(4):
        m[tyre_field(wheel, y.COMPOUND)] = rng.choice((0, 1, 2, 0, 1, 2, 3, 0xFFFF))
        m[tyre_field(wheel, y.TEMPERATURES[1])] = rng.randrange(15000, 26000)
        m[tyre_field(wheel, s.PRESSURE_SETTING)] = around(rng, 0x2800, 0x5000, 0x200)
    m[s.TYRE_AIR] = rng.randrange(14000, 22000) if rng.random() < 0.95 else rng.randrange(64)
    for bar in (s.FRONT_BAR, s.REAR_BAR):
        m[bar] = around(rng, s.BAR_MIN, s.BAR_MAX, s.BAR_STEP)
    if rng.random() < 0.9:
        for address in (0x97FD, 0x9802, 0x9809, 0x980E):
            m[address] = rng.randrange(0x7FF, 0x1000)
    m[s.GEAR] = rng.randrange(4)
    m[s.SESSION] = rng.choice((0, 0, 1, 2, 2))
    m.data[s.PIT_FLAGS] = rng.randrange(256)
    m[s.SELECTED] = rng.randrange(2, 28)
    return m


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 200000
    rng, seen = random.Random(500), collections.Counter()
    for number in range(cases):
        m = random_state(rng)
        kind = rng.choice(("change",) * 6 + ("confirm", "boost", "bar"))
        direction = rng.choice((1, -1))
        key = rng.randrange(1, 10)
        bar = rng.choice((s.FRONT_BAR, s.REAR_BAR))
        item = m[s.SELECTED]
        if kind == "change":
            a = original(m.data, CHANGE[direction])
            action = lambda: s.change(m, direction)
        elif kind == "confirm":
            a = original(m.data, CONFIRM)
            action = lambda: s.confirm(m)
        elif kind == "boost":
            a = original(m.data, BOOST_KEY, key + 1)    # the scancode
            action = lambda: s.turbo_boost(m, key)
        else:
            a = original(m.data, BARS[bar, direction])
            action = lambda: s.anti_roll_bar(m, bar, direction)
        valid = all(m[tyre_field(wheel, y.COMPOUND)] < 3 for wheel in range(4))
        what = f"case {number}: {kind} item {item} direction {direction}"
        try:
            action()
            b = m.data
        except ZeroDivisionError:
            b = None
        except OverflowError:                   # the original reads outside a table
            if valid:
                sys.exit(f"{what}: the rebuild left the compound tables")
            seen["outside the compound tables, not compared"] += 1
            continue
        if a is None or b is None:
            if (a is None) != (b is None):
                sys.exit(f"{what}: fault only in {'original' if a is None else 'rebuild'}")
            seen["divide fault in both"] += 1
            continue
        if a != b:
            where = [f"{i:04X}: {a[i]:02X} != {b[i]:02X}" for i in range(0x10000) if a[i] != b[i]]
            sys.exit(f"{what}: {where[:12]}")
        seen[f"{kind} identical"] += 1
    print(f"{cases} cases: {dict(seen)}")


if __name__ == "__main__":
    main()
