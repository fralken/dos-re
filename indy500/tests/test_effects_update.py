"""Compare the movement of the crash effects (0000:C77C) with the original in Unicorn.

Usage: uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_effects_update [cases] [steps]

A few random effects are made by the rebuilt creation (sparks, debris, crashes), then the original and the rebuild update them many times, each
from its own previous result: the whole data segment and the area of the points must be identical after every step.
"""
import collections
import random
import sys

from unicorn import UcError
from unicorn.x86_const import UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_SP, UC_X86_REG_SS

from indy500.sim import effects
from indy500.sim import wall_response as w
from indy500.tests.machine import DATA, DATA_IMAGE, PRISTINE, STACK, STOP, finished, machine

ENTRY = 0xC77C
AREA = effects.SLOTS * effects.POINT_BLOCK


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 100
    steps = int(sys.argv[2]) if len(sys.argv) > 2 else 120
    machine.mem_write(0, PRISTINE)
    machine.mem_write(0x4F52, b"\xc3")
    stack_image = bytes(machine.mem_read(STACK, 0x10000))
    rng = random.Random(500)
    seen = collections.Counter()
    for case in range(cases):
        m = w.Memory(bytearray(DATA_IMAGE))
        stack = w.Memory(bytearray(stack_image))
        for address in (effects.CAMERA_X, effects.CAMERA_Y):
            m[address] = rng.randrange(0x10000)
        m[0x2C20], m[effects.REPLAY_WRITE], m[effects.REPLAY_START] = 0x8000, effects.REPLAY_RESTART, 0xE808
        for _ in range(rng.randrange(1, 12)):
            energy = rng.choice((rng.randrange(0, 0x96), rng.randrange(0x96, 0x190), rng.randrange(0x190, 0x800)))
            effects.effect(m, stack, rng.randrange(0x10000), rng.randrange(0x10000), rng.randrange(0x10000),
                           rng.randrange(0x10000), rng.randrange(0x10000), energy)
        for step in range(steps):
            machine.mem_write(DATA, bytes(m.data))
            machine.mem_write(STACK, bytes(stack.data))
            stack_sp = 0xF000
            machine.mem_write(STACK + stack_sp, bytes([STOP & 0xFF, STOP >> 8]))
            for register, value in ((UC_X86_REG_CS, 0), (UC_X86_REG_DS, DATA >> 4), (UC_X86_REG_SS, STACK >> 4),
                                    (UC_X86_REG_SP, stack_sp)):
                machine.reg_write(register, value)
            finished.clear()
            try:
                machine.emu_start(ENTRY, 0, count=400000)
            except UcError as error:
                sys.exit(f"case {case} step {step}: {error}")
            if not finished:
                sys.exit(f"case {case} step {step}: the original did not return")
            expected_data = bytes(machine.mem_read(DATA, 0x10000))
            expected_stack = bytes(machine.mem_read(STACK + effects.POINTS, AREA))
            effects.update(m, stack)
            if bytes(m.data) != expected_data:
                where = [f"{i:04X}: {expected_data[i]:02X} != {m.data[i]:02X}" for i in range(0x10000) if expected_data[i] != m.data[i]]
                sys.exit(f"case {case} step {step}: data differs {where[:10]}")
            got = bytes(stack.data[effects.POINTS:effects.POINTS + AREA])
            if got != expected_stack:
                where = [i for i in range(AREA) if got[i] != expected_stack[i]]
                sys.exit(f"case {case} step {step}: points differ at {where[:8]}")
            seen["identical steps"] += 1
            seen["bounce sounds"] += any(m.data[effects.SOUND_LEVELS + k] for k in range(3))
            effects.clear_flags(m)                           # what the drawing of the frame does to each effect
        seen["effects over"] += m[effects.COUNT] == 0
    print(f"{cases} cases of {steps} steps: {dict(seen)}")


if __name__ == "__main__":
    main()
