"""Differential test of the wheel slip and brakes against the original bytes in Unicorn.

Usage: uv run --with unicorn python -m indy500.tests.test_wheel_slip [cases]

Each case runs 0000:2142-2451 and the rebuild on the same random game state and compares
the whole 64 KB data segment.
"""
import collections, random, sys

from unicorn import UC_HOOK_CODE, UcError
from unicorn.x86_const import (UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_SP,
                               UC_X86_REG_SS)

from indy500.core import car_state
from indy500.physics import tyre_forces as t
from indy500.core.memory import Memory
from indy500.physics import wheel_slip as s
from indy500.physics.motion import MASS
from indy500.tests.machine import DATA, DATA_IMAGE, STACK, machine

START, END = 0x2142, 0x2452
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
        machine.emu_start(START, 0, count=5000)
    except UcError:
        return None
    return bytes(machine.mem_read(DATA, 0x10000)) if reached else None


def random_state(rng):
    m = Memory(DATA_IMAGE)
    wild = rng.random() < 0.2

    def put(address, low, high):
        m[address] = rng.randrange(0x10000) if wild else rng.randrange(low, high) & 0xFFFF

    slow = rng.random() < 0.3
    for velocity in (car_state.VELOCITY_X, car_state.VELOCITY_Y):
        put(velocity, *((-800, 800) if slow else (-15000, 15000)))
    put(car_state.YAW_RATE, -800, 800)
    m[car_state.HEADING] = rng.randrange(0x10000)
    if rng.random() < 0.4:                      # car moving roughly where it points
        speed = rng.randrange(0, 15000)
        x, y = s.polar(speed, (m[car_state.HEADING] + rng.randrange(-1500, 1500)) & 0xFFFF)
        m[car_state.VELOCITY_X], m[car_state.VELOCITY_Y] = x, -y & 0xFFFF
    put(car_state.STEERING, -3200, 3200)
    put(MASS, 500, 12000)
    put(s.STOP_DIVISOR, 3000, 20000)
    put(t.BRAKE, 0, 0xFFFF)
    for wheel in range(4):
        put(t.LIMIT_BASE[wheel], 0, 0x7FFF)
        put(t.ROLLING_RESISTANCE + 2 * wheel, 0, 3000)
        if rng.random() < 0.3:                  # resistance larger than the stopping force
            m[t.ROLLING_RESISTANCE + 2 * wheel] = rng.randrange(0x10000)
    if rng.random() < 0.15:                     # other curves, rising and falling
        for entry in range(66):
            m[s.GRIP_CURVE + 2 * entry] = rng.randrange(0x10000)
    m.data[t.SURFACE_FLAGS] = rng.randrange(256) if rng.random() < 0.3 else 0
    m.data[s.SLIP_SOUND] = rng.randrange(256)
    return m


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 60000
    rng = random.Random(500)
    seen = collections.Counter()
    for number in range(cases):
        m = random_state(rng)
        a = original(m.data)
        try:
            s.wheel_slip(m)
            b = bytes(m.data)
        except ZeroDivisionError:
            b = None
        except OverflowError as error:
            if "arctangent" in str(error):      # the original reads outside its table
                seen["outside table, not compared"] += 1
                continue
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
    print(f"{cases} cases: {dict(seen)}")


if __name__ == "__main__":
    main()
