"""Compare the creation of the crash effects (0000:C8D1) with the original in Unicorn.

Usage: uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_effects [cases]

Random pool (slots free or used, the count right or not), camera, place on the track, velocity, colours and energy (sparks, debris
and the crash, both sides of the limits): the whole data segment and the area of the points in the stack segment must be identical.
"""
import collections
import random
import struct
import sys

from unicorn import UcError
from unicorn.x86_const import UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_SP, UC_X86_REG_SS

from indy500.sim import effects, scene
from indy500.sim import wall_response as w
from indy500.tests.machine import DATA, DATA_IMAGE, PRISTINE, STACK, STOP, finished, machine

ENTRY = 0xC8D1
REPLAY_SEGMENT = 0x8000


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 500
    machine.mem_write(0, PRISTINE)                        # the effect routine is not cut short here
    machine.mem_write(0x4F52, b"\xc3")
    stack_image = bytes(machine.mem_read(STACK, 0x10000))
    rng = random.Random(500)
    seen = collections.Counter()
    for case in range(cases):
        m = w.Memory(bytearray(DATA_IMAGE))
        stack = w.Memory(bytearray(stack_image))
        for index in range(effects.SLOTS):
            m[effects.POOL + effects.SLOT_BYTES * index] = rng.choice((0, 0, 0x800F, 0x8002, 5))
        m[effects.COUNT] = rng.choice((rng.randrange(0, 19), sum(1 for i in range(effects.SLOTS)
                                                                if m[effects.POOL + effects.SLOT_BYTES * i])))
        if rng.random() < 0.1:                           # no free slot
            for index in range(effects.SLOTS):
                m[effects.POOL + effects.SLOT_BYTES * index] = 0x800F
            m[effects.COUNT] = effects.SLOTS
        for address in (effects.CAMERA_X, effects.CAMERA_Y):
            m[address] = rng.randrange(0x10000)
        m.data[effects.LEVEL] = rng.randrange(0x80)
        m[0x2C20] = REPLAY_SEGMENT
        m[effects.REPLAY_WRITE] = rng.choice((effects.REPLAY_RESTART, rng.randrange(0xE808, 0xFFC4, 2), 0xFFB8))
        m[effects.REPLAY_START] = rng.choice((m[effects.REPLAY_WRITE], rng.randrange(0xE808, 0xFFC4, 2)))
        energy = rng.choice((rng.randrange(0, 0x96), rng.randrange(0x96, 0x190), rng.randrange(0x190, 0x1000),
                             0x95, 0x96, 0x18F, 0x190, rng.randrange(0x10000)))
        args = (rng.randrange(0x10000), rng.randrange(0x10000), rng.randrange(0x10000), rng.randrange(0x10000),
                rng.randrange(0x10000), energy)
        for number, value in enumerate(args):             # the original reads them at BP+2 ... BP+0Ch
            stack[0xF002 + 2 * number] = value
        stack[0xF000] = STOP
        machine.mem_write(DATA, bytes(m.data))
        machine.mem_write(STACK, bytes(stack.data))
        for register, value in ((UC_X86_REG_CS, 0), (UC_X86_REG_DS, DATA >> 4), (UC_X86_REG_SS, STACK >> 4),
                                (UC_X86_REG_SP, 0xF000)):
            machine.reg_write(register, value)
        finished.clear()
        try:
            machine.emu_start(ENTRY, 0, count=400000)
        except UcError as error:
            sys.exit(f"case {case}: {error}")
        if not finished:
            sys.exit(f"case {case}: the original did not return")
        expected_data = bytes(machine.mem_read(DATA, 0x10000))
        expected_stack = bytes(machine.mem_read(STACK + effects.POINTS, effects.SLOTS * effects.POINT_BLOCK))
        effects.effect(m, stack, *args)
        if bytes(m.data) != expected_data:
            where = [f"{i:04X}: {expected_data[i]:02X} != {m.data[i]:02X}" for i in range(0x10000) if expected_data[i] != m.data[i]]
            sys.exit(f"case {case} (energy {energy:X}): data differs {where[:10]}")
        got = bytes(stack.data[effects.POINTS:effects.POINTS + effects.SLOTS * effects.POINT_BLOCK])
        if got != expected_stack:
            where = [i for i in range(len(got)) if got[i] != expected_stack[i]]
            sys.exit(f"case {case} (energy {energy:X}): points differ at {where[:8]}")
        kind = "sparks" if energy < 0x96 else "debris" if energy < 0x190 else "crash"
        seen[kind] += 1
        seen["no slot"] += m[effects.COUNT] == effects.SLOTS
    print(f"{cases} cases: {dict(seen)}")


if __name__ == "__main__":
    main()
