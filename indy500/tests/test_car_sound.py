"""Compare the rebuilt sound variables of the engine and of the nearby cars with the original.

Usage: uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_car_sound [cases]

0000:3360-362F runs in Unicorn on random fields of cars, with the cars near the player in the
lap and the slots of the sound in random states; the whole data segment must be identical. A
divide fault must happen in both.
"""
import collections
import random
import sys

from unicorn import UC_HOOK_CODE, UcError
from unicorn.x86_const import UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_SP, UC_X86_REG_SS

from indy500.sound import car_sound as cs
from indy500.field import cars as c
from indy500.physics import wall_response as w
from indy500.race.laps import PLAYER
from indy500.tests.machine import DATA, STACK, machine, patch_code
from indy500.tests.scenarios import random_cars

START, END = 0x3360, 0x362F
reached = []


def stop_at_end(uc, address, size, data):
    if address == END:
        reached.append(True)
        uc.emu_stop()


def original(state):
    machine.mem_write(DATA, state)
    for register, value in ((UC_X86_REG_CS, 0), (UC_X86_REG_DS, DATA >> 4),
                            (UC_X86_REG_SS, STACK >> 4), (UC_X86_REG_SP, 0xF000)):
        machine.reg_write(register, value)
    reached.clear()
    try:
        machine.emu_start(START, 0, count=20000)
    except UcError:
        return None
    return bytes(machine.mem_read(DATA, 0x10000)) if reached else None


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
    patch_code()
    machine.hook_add(UC_HOOK_CODE, stop_at_end)
    rng = random.Random(500)
    seen = collections.Counter()
    for case in range(cases):
        m, cars = random_cars(rng)
        m.data[cs.OPTIONS_WORD] &= 0xDF if rng.random() < 0.9 else 0xFF
        for car in cars:
            m.data[car + cs.RETIRED] = rng.choice((0, 0, 0, 1)) if car != PLAYER else 0
            m.data[car + cs.GAP_SIGN] = rng.randrange(256)
        m.data[cs.OPTIONS_WORD] = rng.choice((0, 0, 0x20, rng.randrange(256)))
        m.data[cs.ENGINE_LEVEL] = rng.randrange(256)
        for address in range(cs.SLOT_LEVEL, cs.SLOT_LEVEL + 4):
            m.data[address] = rng.randrange(256)
        for side in (c.PREVIOUS, c.NEXT):          # the cars near the player at the limits
            near = m[PLAYER + side]
            if near != PLAYER and rng.random() < 0.5:
                m.data[near + cs.RETIRED] = 0
                half = rng.choice((0, 1, 2, 0x3E7, 0x3E8, 0x3E9, 0x26AB, 0x26AC, 0x26AD, -1, -2,
                                   -0x3E7, -0x3E8, -0x3E9, -0x26AC, -0x26AD))
                m[near + c.ALONG] = (m[PLAYER + c.ALONG] + 2 * half) & 0xFFFF
        m[cs.ACTIVE] = rng.choice((0, 2))
        for slot in (0, 2):
            m[cs.TRACKED + slot] = rng.choice((0, rng.choice(cars), 0x1234))
            m[cs.RING_COUNT + slot] = rng.randrange(0, 16, 2) | rng.choice((0, 0, 1))
        m[cs.RING_POINTER] = 0xA830
        m[cs.RING_POINTER + 2] = 0xA840
        m[cs.GEARING] = rng.choice((0, 0, 1))
        for address in (cs.RPM, cs.POSITION, cs.REFERENCE):
            m[address] = rng.randrange(0x10000) if rng.random() < 0.3 else rng.randrange(0x3000)
        expected = original(bytes(m.data))
        try:
            cs.engine_and_nearby(m)
            error = False
        except ZeroDivisionError:
            error = True
        if (expected is None) != error:
            sys.exit(f"case {case}: fault only in {'original' if expected is None else 'rebuild'}")
        if expected is None:
            seen["divide fault in both"] += 1
            continue
        if bytes(m.data) != expected:
            where = [f"{i:04X}: {expected[i]:02X} != {m.data[i]:02X}" for i in range(0x10000)
                     if expected[i] != m.data[i]]
            sys.exit(f"case {case}: {where[:16]}")
        seen["identical"] += 1
        seen["a car ahead heard"] += m.data[cs.SLOT_LEVEL + m[cs.ACTIVE]] != 0
        seen["a car behind heard"] += m.data[cs.SLOT_LEVEL + (m[cs.ACTIVE] ^ 2)] != 0
    print(f"{cases} cases: {dict(seen)}")


if __name__ == "__main__":
    main()
