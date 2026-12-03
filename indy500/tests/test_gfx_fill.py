"""Compare the rebuilt polygon fill (entry 28h of the graphics driver) with the original.

Usage: uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_gfx_fill [cases]

Random edge tables, random rows, random video memory and random graphics controller state (colour,
logical operation): the four planes must be identical after each fill, solid (28h) or with the
checkerboard (40h).
"""
import collections
import random
import struct
import sys

from indy500.sim import gfx_driver as g
from indy500.sim import wall_response as w
from indy500.tests.gfx import Driver

LEFT, RIGHT, PAGE = 0x1000, 0x1400, 0xA000
ENTRY = 0xA3A
PATTERN_ENTRY = 0xE6E


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 500
    rng = random.Random(500)
    seen = collections.Counter()
    driver = Driver()
    for case in range(cases):
        first = rng.randrange(0, 100)
        last = first + rng.randrange(-1, 40) if rng.random() < 0.95 else first
        rows = range(0, 200)
        left = [rng.randrange(0, 320) for _ in rows]
        right = [min(319, max(0, l + rng.choice((0, 1, 7, 8, 9, 30, rng.randrange(-60, 120))))) for l in left]
        if rng.random() < 0.2:
            right = [rng.randrange(0, 320) for _ in rows]           # crossed edges
        planes = [bytearray(rng.randbytes(0x10000)) for _ in range(4)]
        for plane, data in zip(driver.ega.planes, planes):
            plane[:] = data
        ega = driver.ega
        ega.set_reset, ega.enable_set_reset = rng.randrange(16), 0xF
        ega.function = rng.choice((0, 0, 0, 1, 2, 3))
        ega.map_mask, ega.write_mode, ega.rotate = 0xF, 0, 0
        state = dict(set_reset=ega.set_reset, function=ega.function)
        driver.write(g.PAGE, struct.pack("<H", PAGE))
        driver.write(g.FIRST_ROW, struct.pack("<HHHH", first, last & 0xFFFF, LEFT, RIGHT))
        driver.write(LEFT, struct.pack("<200H", *left))
        driver.write(RIGHT, struct.pack("<200H", *right))
        pattern = rng.random() < 0.4
        if not driver.call(PATTERN_ENTRY if pattern else ENTRY):
            sys.exit(f"case {case}: the original did not return")
        expected = [bytes(p) for p in ega.planes]
        for plane, data in zip(ega.planes, planes):                      # the rebuild, from the same start
            plane[:] = data
        ega.set_reset, ega.function = state["set_reset"], state["function"]
        m = w.Memory(bytearray(0x2000))
        m[g.PAGE], m[g.FIRST_ROW], m[g.LAST_ROW] = PAGE, first, last & 0xFFFF
        m[g.LEFT_TABLE], m[g.RIGHT_TABLE] = LEFT, RIGHT
        for index in range(200):
            m[LEFT + 2 * index], m[RIGHT + 2 * index] = left[index], right[index]
        (g.fill_pattern if pattern else g.fill_polygon)(ega, m)
        for number in range(4):
            if bytes(ega.planes[number]) != expected[number]:
                where = [i for i in range(0x10000) if ega.planes[number][i] != expected[number][i]]
                sys.exit(f"case {case}: plane {number} differs at {[hex(i) for i in where[:8]]}")
        seen["identical"] += 1
        seen["pattern" if pattern else "solid"] += 1
        seen["rows"] += max(0, last - first + 1)
    print(f"{cases} cases: {dict(seen)}")


if __name__ == "__main__":
    main()
