"""Compare the cameras of the Instant Replay (0000:ACBE) with the original in Unicorn.

Usage: uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_replay_camera [cases]

Random views, places of the reference car on the lap, directions, constants of the cameras, leader car and leftovers of earlier frames: the whole data
segment must be identical after the original and the rebuild have made the camera.
"""
import collections
import random
import struct
import sys

from unicorn import UcError
from unicorn.x86_const import UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_SP, UC_X86_REG_SS

from indy500.sim import replay_camera as rc
from indy500.sim import wall_response as w
from indy500.tests.machine import DATA, DATA_IMAGE, PRISTINE, STACK, STOP, finished, machine

ENTRY = 0xACBE


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
    machine.mem_write(0, PRISTINE)
    rng = random.Random(500)
    seen = collections.Counter()
    for case in range(cases):
        m = w.Memory(bytearray(DATA_IMAGE))
        view = rng.choice((0, 1, 2, 3, 4, 5, 5, 6))
        m.data[rc.VIEW] = view
        m[rc.REFERENCE] = rng.choice((rng.randrange(0x9AB0), rng.randrange(0x9AB0), rng.randrange(0x1000, 0x2000), rng.randrange(0x7000, 0x8000)))
        m[rc.REFERENCE + 2] = rng.choice((rng.randrange(0x400, 0x3800), rng.randrange(0x10000)))
        m[rc.REFERENCE + 4] = rng.randrange(0x10000)
        m[rc.BEHIND_LATERAL], m[rc.BEHIND_AHEAD] = rng.choice((0x12C0, rng.randrange(0x10000))), rng.choice((0x46, rng.randrange(0x10000)))
        car = 0x2000
        m[rc.LEADER_CAR] = car
        m[car + 8], m[car + 10] = rng.randrange(0x9AB0), rng.randrange(0x400, 0x3800)
        for address in (rc.TARGET_DIRECTION, rc.OFFSET_ROLL, 0x2EB2, 0x2EB4, 0x95CA, 0x95CC, 0x95CE, 0x9996, 0x9998):
            m[address] = rng.randrange(0x10000)
        machine.mem_write(DATA, bytes(m.data))
        machine.mem_write(STACK + 0xF000, struct.pack("<H", STOP))
        for register, value in ((UC_X86_REG_CS, 0), (UC_X86_REG_DS, DATA >> 4), (UC_X86_REG_SS, STACK >> 4), (UC_X86_REG_SP, 0xF000)):
            machine.reg_write(register, value)
        finished.clear()
        try:
            machine.emu_start(ENTRY, 0, count=400000)
        except UcError as error:
            sys.exit(f"case {case} (view {view}): {error}")
        if not finished:
            sys.exit(f"case {case} (view {view}): the original did not return")
        expected = bytes(machine.mem_read(DATA, 0x10000))
        rc.camera(m)
        if bytes(m.data) != expected:
            where = [f"{i:04X}: {expected[i]:02X} != {m.data[i]:02X}" for i in range(0x10000) if expected[i] != m.data[i]]
            sys.exit(f"case {case} (view {view}): data differs {where[:12]}")
        seen[f"view {view}"] += 1
    print(f"{cases} cases identical: {dict(sorted(seen.items()))}")


if __name__ == "__main__":
    main()
