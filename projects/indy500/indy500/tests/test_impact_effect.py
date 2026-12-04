"""Compare the arguments of the effect of a contact of the player's car (0000:2FB0-300E) with the original in Unicorn.

Usage: uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_impact_effect [cases]

Random impact, positions and records of the car: the original is run from 2FB0 until it calls C8D1 (the six words pushed are
read) or reaches 3011 (no call).
"""
import collections
import random
import struct
import sys

from unicorn import UC_HOOK_CODE, UcError
from unicorn.x86_const import UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_SP, UC_X86_REG_SS

from indy500.core import car_state
from indy500.core.memory import Memory
from indy500.gameplay import world
from indy500.tests.machine import DATA, DATA_IMAGE, PRISTINE, STACK, machine

ENTRY, CALL, DONE = 0x2FB0, 0xC8D1, 0x3011
captured = []


def watch(uc, address, size, data):
    if address == CALL:
        sp = uc.reg_read(UC_X86_REG_SP)
        captured.append(struct.unpack("<6H", bytes(uc.mem_read(STACK + sp + 2, 12))))
        uc.emu_stop()
    elif address == DONE:
        captured.append(None)
        uc.emu_stop()


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
    machine.mem_write(0, PRISTINE)
    machine.hook_add(UC_HOOK_CODE, watch)
    rng = random.Random(500)
    seen = collections.Counter()
    for case in range(cases):
        m = Memory(bytearray(DATA_IMAGE))
        m[car_state.IMPACT] = rng.choice((0, rng.randrange(1, 0x300), rng.randrange(0x10000)))
        for address in (0x9594, 0x9592, 0x9A5A + 6, 0x9A5A + 8, 0x9A5A + 0x19):
            m[address] = rng.randrange(0x10000)
        if rng.random() < 0.4:                           # the direction near the one of the track
            m[0x9A5A + 6] = (((-((m[0x9592] - 0x1B12) & 0xFFFF)) & 0xFFFF) + rng.randrange(-0x400, 0x400)) & 0xFFFF
        machine.mem_write(DATA, bytes(m.data))
        for register, value in ((UC_X86_REG_CS, 0), (UC_X86_REG_DS, DATA >> 4), (UC_X86_REG_SS, STACK >> 4),
                                (UC_X86_REG_SP, 0xF000)):
            machine.reg_write(register, value)
        captured.clear()
        try:
            machine.emu_start(ENTRY, 0, count=2000)
        except UcError as error:
            sys.exit(f"case {case}: {error}")
        if not captured:
            sys.exit(f"case {case}: the original went elsewhere")
        got = world.impact_effect(m)
        if captured[0] != got:
            sys.exit(f"case {case}: original {captured[0]}, rebuild {got}")
        seen["call" if got else "no call"] += 1
    print(f"{cases} cases: {dict(seen)}")


if __name__ == "__main__":
    main()
