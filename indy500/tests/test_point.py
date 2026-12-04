"""Compare the processor of the points (0000:6F20, the discs of the sparks) with the rebuilt `Scene.point_object` in Unicorn.

Usage: uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_point [cases]

The game code and the graphics driver run together in a machine with the video model; random cameras (the rebuilt `set_camera`), random
points of the stack segment near them, colours, size indices (the patterns of the table at 220Ch) and the parameter of the object: the four
planes and the data segment (but for two scratch words) must be identical.
"""
import collections
import random
import struct
import sys

from unicorn import UC_ARCH_X86, UC_HOOK_CODE, UC_MODE_16, Uc, UcError
from unicorn.x86_const import UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_SI, UC_X86_REG_SP, UC_X86_REG_SS

from indy500.render3d import common
from indy500.render3d.camera import set_camera
from indy500.drivers import gfx as g
from indy500.drivers import palette
from indy500.render3d import scene
from indy500.core.memory import Memory
from indy500.hardware.ega import Ega
from indy500.core.fixed_math import signed
from indy500.tests import ega_unicorn
from indy500.tests.machine import DATA, DATA_IMAGE, PRISTINE, STACK, STOP, segment_image
from indy500.core.fixed_math import STACK_SEGMENT

DRIVER = 0xCDF0
OBJECT = 0x7000
SCRATCH = {0x223, 0x224, 0x9980, 0x9981, *range(0xB330, 0xB350)}      # the pen byte, the saved BP and the record of the projected point


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 400
    machine = Uc(UC_ARCH_X86, UC_MODE_16)
    machine.mem_map(0, 0xA0000)
    machine.mem_map(0xB0000, 0x50000)
    machine.mem_write(0, PRISTINE)
    machine.mem_write(DRIVER, palette.segment())
    ega = Ega()
    ega_unicorn.attach(machine, ega)
    stopped = []

    def watch(uc, address, size, data):
        if address == STOP:
            stopped.append(True)
            uc.emu_stop()

    machine.hook_add(UC_HOOK_CODE, watch)
    stack_image = segment_image(STACK_SEGMENT)
    rng = random.Random(500)
    seen = collections.Counter()
    mine = Ega()
    for case in range(cases):
        state = Memory(bytearray(DATA_IMAGE))
        stack = Memory(bytearray(stack_image))
        g.initialise_memory(state)
        state[g.PAGE] = 0xA000
        angle = lambda: rng.choice((rng.randrange(0x10000), rng.randrange(-3000, 3000) & 0xFFFF, 0))
        set_camera(state, rng.randrange(0x10000), rng.randrange(0x10000), rng.randrange(0x10000), angle(), angle(), angle())
        state[0xB330] = 0xB332
        address = rng.randrange(0x7000, 0xC000) & ~7
        camera = [state[a] for a in common.CAMERA]
        spread = rng.choice((100, 600, 3000))
        if rng.random() < 0.8:                           # a point in front of the camera: along the rows of the matrix
            depth = rng.randrange(8, 4000)
            across, above = rng.randrange(-depth, depth), rng.randrange(-depth // 2, depth // 2)
            rows = [[signed(state[a]) / 0x4000 for a in names] for names in
                    (common.MATRIX["depth"], common.MATRIX["side"], common.MATRIX["up"])]
            point = [camera[k] + depth * rows[0][k] + across * rows[1][k] + above * rows[2][k] / 2 for k in range(3)]
            for offset, value in zip((2, 4, 6), point):
                stack[address + offset] = int(value) & 0xFFFF
        else:
            for offset, centre in zip((2, 4, 6), camera):
                stack[address + offset] = (centre + rng.randrange(-spread, spread)) & 0xFFFF
        stack[address] = 0
        colour, size = rng.randrange(1, 16), rng.choice((0, 1, 2, 3, 0, 1, rng.randrange(0, 8)))
        parameter = rng.choice((rng.randrange(1, 40), rng.randrange(0x10000), 10))
        for number, value in enumerate((common.POINT, colour << 8 | size, address, parameter)):
            state[OBJECT + 2 * number] = value
        planes = [rng.randbytes(0x10000) for _ in range(4)]
        for target in (ega, mine):
            for plane, data in zip(target.planes, planes):
                plane[:] = data
            g.initialise(target)
        machine.mem_write(DATA, bytes(state.data))
        machine.mem_write(STACK, bytes(stack.data))
        for register, value in ((UC_X86_REG_CS, 0), (UC_X86_REG_DS, DATA >> 4), (UC_X86_REG_SS, STACK >> 4),
                                (UC_X86_REG_SP, 0xF000), (UC_X86_REG_SI, OBJECT + 2)):
            machine.reg_write(register, value)
        machine.mem_write(STACK + 0xF000, struct.pack("<H", STOP))
        stopped.clear()
        try:
            machine.emu_start(common.POINT, 0, count=400000)
        except UcError as error:
            sys.exit(f"case {case}: {error}")
        if not stopped:
            sys.exit(f"case {case}: the original did not return")
        expected = bytes(machine.mem_read(DATA, 0x10000))
        view = scene.Scene(mine, state, stack)
        view.draw_object(OBJECT)
        different = [i for i in range(0x10000) if expected[i] != state.data[i] and i not in SCRATCH]
        if different:
            print('rows', state[0x24], state[0x26], 'column limit', state[0x22], 'row limit', state[0x1C], 'param', parameter, 'size', size)
            print([(hex(i), expected[i], state.data[i]) for i in different[:10]])
            sys.exit(f"case {case}: data differs at {[hex(i) for i in different[:8]]} ({len(different)} bytes)")
        for number in range(4):
            if ega.planes[number] != mine.planes[number]:
                where = [i for i in range(0x10000) if ega.planes[number][i] != mine.planes[number][i]]
                sys.exit(f"case {case}: plane {number} differs at {[hex(i) for i in where[:8]]} (colour {colour}, size {size}, parameter {parameter})")
        drawn = any(ega.planes[p] != planes[p] for p in range(4))
        seen["drawn" if drawn else "not in view"] += 1
    print(f"{cases} cases: {dict(seen)}")


if __name__ == "__main__":
    main()
