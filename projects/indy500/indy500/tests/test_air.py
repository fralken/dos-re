"""Differential test of the weight, slope and air forces against the original bytes in Unicorn.

Usage: uv run --with unicorn python -m indy500.tests.test_air [cases]

Each case runs 0000:14C9-1645 and the rebuild on the same random game state and compares
the whole 64 KB data segment.
"""
import collections, random, sys

from unicorn import UC_HOOK_CODE, UcError
from unicorn.x86_const import (UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_SP,
                               UC_X86_REG_SS)

from indy500.core import car_state
from indy500.physics import air as a
from indy500.physics import tyre_forces as t
from indy500.core.memory import Memory
from indy500.physics.motion import MASS
from indy500.tests.machine import DATA, DATA_IMAGE, STACK, machine

START, END = 0x14C9, 0x1646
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
    wild = rng.random() < 0.15

    def put(address, low, high):
        m[address] = rng.randrange(0x10000) if wild else rng.randrange(low, high) & 0xFFFF

    put(a.SLOPE_ALONG, -2000, 2000)
    put(a.SLOPE_ACROSS, -2000, 2000)
    for angle in (a.TRACK_ANGLE, car_state.HEADING, car_state.VELOCITY_ANGLE):
        m[angle] = rng.randrange(0x10000)
    if rng.random() < 0.5:                      # moving about where the car points
        m[car_state.VELOCITY_ANGLE] = m[car_state.HEADING] + rng.randrange(-2000, 2000) & 0xFFFF
    if rng.random() < 0.05:                     # at a right angle: forward part near zero
        m[car_state.VELOCITY_ANGLE] = (m[car_state.HEADING] + rng.choice((0x4000, 0xC000))
                               + rng.randrange(-100, 101)) & 0xFFFF
    put(car_state.SPEED, 0, 16000)
    for velocity in (car_state.VELOCITY_X, car_state.VELOCITY_Y, car_state.YAW_RATE):
        put(velocity, -15000, 15000)
    put(MASS, 500, 12000)
    put(a.REAR_DOWNFORCE, 0, 0x7FFF)
    put(a.FRONT_DOWNFORCE, 0, 0x7FFF)
    put(a.YAW_FACTOR, -8000, 8000)
    for wheel in range(4):
        put(t.LOAD[wheel], 0, 0x3000)
        if rng.random() < 0.1:                  # around the load that leaves no grip
            m[t.LOAD[wheel]] = a.FULL_LOAD - a.LOAD_BIAS + rng.randrange(-2, 3)
    return m


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 60000
    rng = random.Random(500)
    seen = collections.Counter()
    for number in range(cases):
        m = random_state(rng)
        before = original(m.data)
        try:
            a.air_and_slope(m)
            rebuilt = bytes(m.data)
        except ZeroDivisionError:
            rebuilt = None
        if before is None or rebuilt is None:
            if (before is None) != (rebuilt is None):
                sys.exit(f"case {number}: fault only in {'original' if before is None else 'rebuild'}")
            seen["divide fault in both"] += 1
            continue
        if before != rebuilt:
            where = [f"{i:04X}: {before[i]:02X} != {rebuilt[i]:02X}" for i in range(0x10000)
                     if before[i] != rebuilt[i]]
            sys.exit(f"case {number}: {where[:12]}")
        seen["identical"] += 1
    print(f"{cases} cases: {dict(seen)}")


if __name__ == "__main__":
    main()
