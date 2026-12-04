"""Compare the lines of the scene (0000:6AFF with 62EF, the clipper 6620 and its plane routines) with the rebuilt `sim/clip.py` in Unicorn.

Usage: uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_clip [cases]

The game code and the graphics driver run together with the video model; random cameras, a pair of points in front of, around or behind the camera
(the second one often out of view, so that the line is cut by every plane), random colours: the four planes and the data segment (but for the point
records and the scratch words) must be identical.
"""
import collections
import random
import struct
import sys

from unicorn import UC_ARCH_X86, UC_HOOK_CODE, UC_MODE_16, Uc, UcError
from unicorn.x86_const import UC_X86_REG_AX, UC_X86_REG_CS, UC_X86_REG_CX, UC_X86_REG_DS, UC_X86_REG_SI, UC_X86_REG_SP, UC_X86_REG_SS

from indy500.render3d import common
from indy500.render3d.camera import set_camera
from indy500.render3d import clip
from indy500.render3d import scene
from indy500.drivers import palette
from indy500.drivers import gfx as g
from indy500.core.memory import Memory
from indy500.hardware.ega import Ega
from indy500.core.fixed_math import STACK_SEGMENT, signed
from indy500.tests import ega_unicorn
from indy500.tests.machine import DATA, DATA_IMAGE, PRISTINE, STACK, STOP, segment_image

DRIVER, ENTRY, LIST = 0xCDF0, 0x6AFF, 0x7000
SCRATCH = {0x223, 0x224, 0x225, 0x9960, 0x9961, 0x9980, 0x9981, *range(0xB330, 0xB600)}
POINTS = (0x7100, 0x7108)


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 500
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
        camera = [state[a] for a in common.CAMERA]
        rows = [[signed(state[a]) / 0x4000 for a in names] for names in (common.MATRIX["depth"], common.MATRIX["side"], common.MATRIX["up"])]
        for address in POINTS:
            kind = rng.random()
            if kind < 0.75:
                depth = rng.randrange(-600, 4000) if kind < 0.2 else rng.randrange(4, 4000)
                across, above = rng.randrange(-2 * abs(depth) - 50, 2 * abs(depth) + 50), rng.randrange(-abs(depth) - 50, abs(depth) + 50)
                point = [camera[k] + depth * rows[0][k] + across * rows[1][k] + above * rows[2][k] / 2 for k in range(3)]
                for offset, value in zip((2, 4, 6), point):
                    stack[address + offset] = int(value) & 0xFFFF
            else:
                for offset, centre in zip((2, 4, 6), camera):
                    stack[address + offset] = (centre + rng.randrange(-3000, 3000)) & 0xFFFF
            stack[address] = 0
        for number, address in enumerate(POINTS):
            state[LIST + 2 * number] = address
        colour = rng.randrange(1, 16)
        polyline = rng.random() < 0.5                          # a polyline of 6912/69E7 (n + 1 points) or one segment of 6AFF
        translate = rng.random() < 0.7
        entry = ENTRY
        if polyline:
            count = rng.randrange(1, 5)
            for index in range(count + 1):
                address = 0x7100 + 8 * index
                if index >= 2:
                    for offset, value in zip((2, 4, 6), [stack[POINTS[index % 2] + o] ^ (rng.randrange(0x400) if rng.random() < 0.5 else 0) for o in (2, 4, 6)]):
                        stack[address + offset] = value & 0xFFFF
                    stack[address] = 0
                else:
                    address = POINTS[index]
            addresses = [POINTS[0], POINTS[1]] + [0x7100 + 8 * index for index in range(2, count + 1)]
            state[LIST], state[LIST + 2] = colour << 8 | 1, count
            for number, address in enumerate(addresses):
                state[LIST + 4 + 2 * number] = address
            entry = 0x6912 if translate else 0x69E7
        planes = [rng.randbytes(0x10000) for _ in range(4)]
        for target in (ega, mine):
            for plane, data in zip(target.planes, planes):
                plane[:] = data
            g.initialise(target)
        machine.mem_write(DATA, bytes(state.data))
        machine.mem_write(STACK, bytes(stack.data))
        for register, value in ((UC_X86_REG_CS, 0), (UC_X86_REG_DS, DATA >> 4), (UC_X86_REG_SS, STACK >> 4), (UC_X86_REG_SP, 0xF000),
                                (UC_X86_REG_SI, LIST), (UC_X86_REG_CX, 1), (UC_X86_REG_AX, colour << 8)):
            machine.reg_write(register, value)
        machine.mem_write(STACK + 0xF000, struct.pack("<H", STOP))
        stopped.clear()
        try:
            machine.emu_start(entry, 0, count=400000)
        except UcError as error:                              # the divide error of the original on a degenerate cut: the rebuild must fail too
            try:
                records = [clip.transform(state, stack[a + 2], stack[a + 4], stack[a + 6], translate) for a in (addresses if polyline else POINTS)]
                (clip.polyline(state, g, mine, records) if polyline else clip.segment(state, g, mine, *records))
            except ZeroDivisionError:
                seen["both fail"] += 1
                continue
            sys.exit(f"case {case}: {error}")
        if not stopped:
            sys.exit(f"case {case}: the original did not return")
        expected = bytes(machine.mem_read(DATA, 0x10000))
        view = scene.Scene(mine, state, stack)
        g.set_colour(mine, colour << 8)
        if polyline:
            records = [clip.transform(state, stack[a + 2], stack[a + 4], stack[a + 6], translate) for a in addresses]
            first, second = records[0], records[-1]
            clip.polyline(state, g, mine, records)
        else:
            first, second = (clip.transform(state, stack[a + 2], stack[a + 4], stack[a + 6]) for a in POINTS)
            clip.segment(state, g, mine, first, second)
        different = [i for i in range(0x10000) if expected[i] != state.data[i] and i not in SCRATCH]
        if different:
            sys.exit(f"case {case}: data differs at {[(hex(i), expected[i], state.data[i]) for i in different[:8]]} ({first}, {second})")
        for number in range(4):
            if ega.planes[number] != mine.planes[number]:
                where = [i for i in range(0x10000) if ega.planes[number][i] != mine.planes[number][i]]
                sys.exit(f"case {case}: plane {number} differs at {[hex(i) for i in where[:8]]} ({first}, {second})")
        drawn = any(ega.planes[p] != planes[p] for p in range(4))
        kind = "both in view" if not (first.outcode or second.outcode) else "cut" if not (first.outcode & second.outcode) else "out"
        seen[("polyline " if polyline else "") + kind + (", drawn" if drawn else ", nothing")] += 1
    print(f"{cases} cases identical: {dict(sorted(seen.items()))}")


if __name__ == "__main__":
    main()
