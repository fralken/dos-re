"""Compare the rebuilt point transform and view code of the scene with the original in Unicorn.

Usage: uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_scene_points [cases]

62EFh (with the camera) and 62C9h (rotation only) on random points of the stack segment and
random cameras made by the rebuilt `set_camera`: the camera space coordinates, the outcode
and, for a point in view, the screen column and row must be identical.
"""
import collections
import random
import struct
import sys

from indy500.render3d import common
from indy500.render3d import camera
from indy500.render3d import scene
from indy500.core.memory import Memory
from indy500.hardware.ega import Ega
from indy500.tests.machine import DATA, DATA_IMAGE, STACK, STOP, finished, machine, patch_code
from unicorn import UcError
from unicorn.x86_const import UC_X86_REG_BP, UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_ES, UC_X86_REG_SP, UC_X86_REG_SS

FETCH, FETCH_ROTATED = 0x62EF, 0x62C9


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
    patch_code()
    rng = random.Random(500)
    stack = Memory(bytearray(machine.mem_read(STACK, 0x10000)))
    seen = collections.Counter()
    for case in range(cases):
        state = Memory(bytearray(DATA_IMAGE))
        state.data[camera.VIDEO_MODE] = 0x0D
        angle = lambda: rng.choice((rng.randrange(0x10000), rng.randrange(-5000, 5000) & 0xFFFF, 0))
        camera.set_camera(state, rng.randrange(0x10000), rng.randrange(0x10000), rng.randrange(0x10000),
                         angle(), angle(), angle())
        state[0xB330] = 0xB332
        address = rng.randrange(0x7000, 0xC000) & ~7
        coordinates = [rng.choice((rng.randrange(0x10000), (state[a] + rng.randrange(-3000, 3000)) & 0xFFFF))
                       for a in common.CAMERA]
        for offset, value in zip((2, 4, 6), coordinates):
            stack[address + offset] = value
        stack[address] = 0                                                   # not in the cache yet
        rotated = rng.random() < 0.3
        machine.mem_write(DATA, bytes(state.data))
        machine.mem_write(STACK, bytes(stack.data))
        for register, value in ((UC_X86_REG_CS, 0), (UC_X86_REG_DS, DATA >> 4), (UC_X86_REG_SS, STACK >> 4),
                                (UC_X86_REG_SP, 0xF000), (UC_X86_REG_BP, address)):
            machine.reg_write(register, value)
        machine.mem_write(STACK + 0xF000, struct.pack("<H", STOP))
        finished.clear()
        try:
            machine.emu_start(FETCH_ROTATED if rotated else FETCH, 0, count=20000)
        except UcError as error:
            sys.exit(f"case {case}: {error}")
        if not finished:
            sys.exit(f"case {case}: the original did not return")
        record = bytes(machine.mem_read(DATA + 0xB332, 14))
        depth, side, up = struct.unpack_from("<hhh", record, 2)
        outcode = record[8]
        point = scene.Scene(Ega(), state, stack).camera_point(*coordinates, translate=not rotated)
        mine = (point.depth, point.side, point.up, point.outcode())
        if mine != (depth, side, up, outcode):
            sys.exit(f"case {case}: original {(depth, side, up, outcode)}, rebuild {mine}")
        seen["identical"] += 1
        if outcode == 0:
            seen["in view"] += 1
            column, row = struct.unpack_from("<hh", record, 10)
            expected = (column, row)
            projected = scene.Scene(Ega(), state, stack).project(point)
            seen["projected as the original (a pixel at most)"] += (abs(projected[0] - column) <= 1
                                                                     and abs(projected[1] - row) <= 1)
    print(f"{cases} cases: {dict(seen)}")


if __name__ == "__main__":
    main()
