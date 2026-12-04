"""Differential test of the suspension against the original bytes in Unicorn.

Usage: uv run --with unicorn python -m indy500.tests.test_suspension [cases]

Each case runs 0000:1D1E-2141 and the rebuild on the same random game state and compares
the whole 64 KB data segment. The surface routine 420A is also compared on its own, for
every distance along the track and several distances across it.
"""
import collections, random, struct, sys

from unicorn import UC_HOOK_CODE, UcError
from unicorn.x86_const import (UC_X86_REG_AX, UC_X86_REG_BX, UC_X86_REG_CS,
                               UC_X86_REG_DS, UC_X86_REG_EFLAGS, UC_X86_REG_SP,
                               UC_X86_REG_SS)

from indy500.core import car_state
from indy500.physics import motion as p
from indy500.physics import suspension as q
from indy500.physics import tyre_forces as t
from indy500.core.memory import Memory
from indy500.tests.machine import DATA, DATA_IMAGE, STACK, STOP, machine

START, END = 0x1D1E, 0x2142
reached = []


def stop_at_end(uc, address, size, data):
    if address == END:
        reached.append(True)
        uc.emu_stop()


machine.hook_add(UC_HOOK_CODE, stop_at_end)


def original(state):
    machine.mem_write(DATA, bytes(state))
    for register, value in ((UC_X86_REG_CS, 0), (UC_X86_REG_DS, DATA >> 4),
                            (UC_X86_REG_SS, STACK >> 4), (UC_X86_REG_SP, 0xF000)):
        machine.reg_write(register, value)
    reached.clear()
    try:
        machine.emu_start(START, 0, count=3000)
    except UcError:
        return None
    return bytes(machine.mem_read(DATA, 0x10000)) if reached else None


def random_state(rng):
    m = Memory(DATA_IMAGE)
    wild = rng.random() < 0.1

    def put(address, low, high):
        m[address] = rng.randrange(0x10000) if wild else rng.randrange(low, high) & 0xFFFF

    m[car_state.HEADING] = rng.randrange(0x10000)
    m[car_state.TRACK_ANGLE] = (m[car_state.HEADING] + rng.randrange(-0x3000, 0x3000)) & 0xFFFF
    if rng.random() < 0.2:
        m[car_state.TRACK_ANGLE] = rng.randrange(0x10000)
    # Around the ends of the stretches of the surface test, or anywhere on the lap.
    if rng.random() < 0.5:
        ends = (0, 0x254E, 0x2684, 0x26AC, 0x289B, 0x4D58, 0x52F8, 0x6E64, 0x7404, 0x9060,
                0x92F4, 0x9AB0)
        m[car_state.ALONG_LAP] = (rng.choice(ends) + rng.randrange(-60, 60)) & 0xFFFF
    else:
        m[car_state.ALONG_LAP] = rng.randrange(0x9AB0)
    put(car_state.LATERAL, -80, 360)
    for entry in range(256):
        if rng.random() < 0.02:
            m[q.BUMP_TABLE + 2 * entry] = rng.randrange(0x10000)
    for wheel in range(4):
        at = 2 * wheel
        put(t.SLIDE_LIMIT + at, 0, 0xFFFF)
        put(t.ROLLING_RESISTANCE + at, 0, 3000)
        put(q.HEIGHT + at, -200, 200)
        put(q.BASE_LOAD + at, 0, 6000)
        put(q.SPRING[wheel], 4, 60)
        put(q.WHEEL_ANGLE_BASE + 4 * wheel, -200, 200)
    put(p.TOTAL_ACROSS, -4000, 4000)
    put(p.TOTAL_ALONG, -4000, 4000)
    for value in (q.FRONT_ROLL, q.REAR_ROLL, q.LEFT_PITCH, q.RIGHT_PITCH):
        put(value, -800, 800)
        if rng.random() < 0.05:
            m[value] = 0
    put(q.ROLL, -1500, 1500)
    put(q.PITCH, -1500, 1500)
    put(q.ROLL_SPLIT, 2000, 30000)
    put(q.PITCH_SPLIT, 2000, 30000)
    put(q.ROLL_DAMPING, 0, 0x7FFF)
    put(q.PITCH_DAMPING, 0, 0x7FFF)
    return m


def check_surface(rng):
    """Compare 420A for every position along the track; return the number of calls."""
    machine.mem_write(DATA, DATA_IMAGE)
    m = Memory(DATA_IMAGE)
    calls = 0
    for along in range(0x10000):
        for across in (*rng.sample(range(0x80, 0x130), 12), rng.randrange(0x10000)):
            machine.mem_write(STACK + 0xEFFE, struct.pack("<H", STOP))
            for register, value in ((UC_X86_REG_CS, 0), (UC_X86_REG_DS, DATA >> 4),
                                    (UC_X86_REG_SS, STACK >> 4), (UC_X86_REG_SP, 0xEFFE),
                                    (UC_X86_REG_AX, along), (UC_X86_REG_BX, across)):
                machine.reg_write(register, value)
            machine.emu_start(0x420A, STOP, count=200)
            a = (bool(machine.reg_read(UC_X86_REG_EFLAGS) & 1),
                 machine.reg_read(UC_X86_REG_AX))
            b = q.surface(m, along, across)
            if a != b:
                sys.exit(f"surface({along:04X}, {across:04X}): {a} != {b}")
            calls += 1
    return calls


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 60000
    rng = random.Random(500)
    seen = collections.Counter()
    for number in range(cases):
        m = random_state(rng)
        a = original(m.data)
        try:
            q.suspension(m)
            b = bytes(m.data)
        except (ZeroDivisionError, OverflowError):
            b = None
        if a is None or b is None:
            if (a is None) != (b is None):
                sys.exit(f"case {number}: fault only in {'original' if a is None else 'rebuild'}")
            seen["divide fault in both"] += 1
            continue
        if a != b:
            where = [f"{i:04X}: {a[i]:02X} != {b[i]:02X}" for i in range(0x10000) if a[i] != b[i]]
            sys.exit(f"case {number}: {where[:12]}")
        seen["identical"] += 1
        seen["grass"] += bool(b[t.SURFACE_FLAGS])
    print(f"{cases} cases: {dict(seen)}")
    print(f"surface routine: {check_surface(rng)} calls identical")


if __name__ == "__main__":
    main()
