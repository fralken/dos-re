"""Differential test of the rigid body step against the original bytes in Unicorn.

Usage: uv run --with unicorn python -m indy500.tests.test_motion [cases]

Each case runs 0000:2AC0-2CCB and the rebuild on the same random game state and compares
the whole 64 KB data segment.
"""
import collections, random, sys

from unicorn import UcError
from unicorn.x86_const import (UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_SP,
                               UC_X86_REG_SS)

from indy500.core import car_state
from indy500.physics import motion as p
from indy500.core.memory import Memory
from indy500.tests.machine import DATA, DATA_IMAGE, STACK, machine
from unicorn import UC_HOOK_CODE

START, END = 0x2AC0, 0x2CCC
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

    for wheel in range(4):
        put(p.ALONG_FORCE + 2 * wheel, -600, 600)
        put(p.ACROSS_FORCE + 2 * wheel, -900, 900)
    put(car_state.STEERING, -3000, 3000)
    m[car_state.HEADING] = rng.randrange(0x10000)
    put(p.MASS, 500, 3000)
    for arm in (p.REAR_ARM, p.FRONT_ARM, p.HALF_TRACK):
        put(arm, 1, 200)
    slow = rng.random() < 0.3
    for velocity in (car_state.VELOCITY_X, car_state.VELOCITY_Y):
        put(velocity, *((-30, 30) if slow else (-20000, 20000)))
    put(car_state.YAW_RATE, -800, 800)
    put(p.PREVIOUS_YAW_RATE, -800, 800)
    put(car_state.SPEED, 0, 2000 if slow else 20000)
    put(p.FOURTH_WHEEL_STATE, -100, 100)
    for address in (car_state.X_FRACTION, car_state.X_FRACTION + 2, car_state.Y_FRACTION + 1, car_state.Y_FRACTION + 2):
        m.data[address] = rng.randrange(256)
    for address in (car_state.X, car_state.Y, car_state.MOVE_X, car_state.MOVE_Y):
        put(address, -14000, 14000)
    return m


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 100000
    rng = random.Random(500)
    seen = collections.Counter()
    for number in range(cases):
        m = random_state(rng)
        a = original(m.data)
        try:
            p.step(m)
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
