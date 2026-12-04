"""Differential test of the tyre forces against the original bytes in Unicorn.

Usage: uv run --with unicorn python -m indy500.tests.test_tyre_forces [cases]

Each case runs 0000:26DC-2ABF and the rebuild on the same random game state and compares
the whole 64 KB data segment.
"""
import collections, random, sys

from unicorn import UC_HOOK_CODE, UcError
from unicorn.x86_const import (UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_SP,
                               UC_X86_REG_SS)

from indy500.core import car_state
from indy500.physics import tyre_forces as t
from indy500.core.memory import Memory
from indy500.physics.motion import ACROSS_FORCE, ALONG_FORCE, MASS
from indy500.tests.machine import DATA, DATA_IMAGE, STACK, machine

START, END = 0x26DC, 0x2AC0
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
    wild = rng.random() < 0.3

    def put(address, low, high):
        m[address] = rng.randrange(0x10000) if wild else rng.randrange(low, high) & 0xFFFF

    for wheel in range(4):
        at = 2 * wheel
        for address, low, high in (
                (t.WHEEL_ACROSS, -6000, 6000), (t.WHEEL_ALONG, -6000, 6000),
                (t.VELOCITY_ANGLE, -9000, 9000), (t.WHEEL_SPEED, 0, 20000),
                (t.ROLLING_RESISTANCE, 0, 2000), (t.GRIP, 0, 30000), (t.BRAKE_FORCE, 0, 20000),
                (t.DEMAND, 0, 30000), (t.SLIDE_LIMIT, 0, 0x7FFF),
                (t.SLIDE_AMOUNT, 0, 6000), (ALONG_FORCE, -600, 600),
                (ACROSS_FORCE, -900, 900)):
            put(address + at, low, high)
        put(t.LIMIT_BASE[wheel], 0, 0x7FFF)
        put(t.LOAD[wheel], 0, 0x2000)
    for address in (t.REAR_BRAKE, t.DRIVE_PEDAL, t.BRAKE):
        put(address, 0, 0xFFFF)
    if rng.random() < 0.2:                      # stiffness near zero
        for address in (t.REAR_BRAKE, t.DRIVE_PEDAL, t.BRAKE):
            m[address] = rng.randrange(128)
    if rng.random() < 0.1:                      # values around the squeal thresholds
        for address in (t.REAR_BRAKE, t.DRIVE_PEDAL):
            m[address] = rng.choice((0, 0x4000, 0x4001))
        for wheel in (0, 1):
            m[t.WHEEL_ALONG + 2 * wheel] = rng.choice((1, -1)) * rng.choice(
                (299, 300, 3999, 4000)) & 0xFFFF
    put(MASS, 500, 12000)
    put(t.TILT_A, -2000, 2000)
    put(t.TILT_B, -2000, 2000)
    put(t.SOUND_SOURCE, 0, 2000)
    m[t.REVERSE] = rng.randrange(0x10000)
    for address in (t.SQUEAL, t.SQUEAL_PEAK, t.SURFACE_FLAGS, t.SQUEAL_PLAYING,
                    t.SQUEAL_STEP):
        m.data[address] = rng.randrange(256)
    m.data[car_state.DAMAGE_FLAGS] = rng.randrange(256) if rng.random() < 0.2 else 0
    return m


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 100000
    rng = random.Random(500)
    seen = collections.Counter()
    for number in range(cases):
        m = random_state(rng)
        before = bytes(m.data)
        a = original(before)
        if a is None:
            sys.exit(f"case {number}: the original did not reach the end")
        try:
            t.tyre_forces(m)
        except OverflowError as error:
            if "arctangent" not in str(error):
                raise
        b = bytes(m.data)
        if a != b:
            where = [f"{i:04X}: {a[i]:02X} != {b[i]:02X}" for i in range(0x10000) if a[i] != b[i]]
            sys.exit(f"case {number}: {where[:12]}")
        seen["identical"] += 1
        seen["with damage"] += bool(before[car_state.DAMAGE_FLAGS] & 15)
    print(f"{cases} cases: {dict(seen)}")


if __name__ == "__main__":
    main()
