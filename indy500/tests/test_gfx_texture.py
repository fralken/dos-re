"""Compare the rebuilt fill styles and textured fill (entries 3Dh and 46h) with the original.

Usage: uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_gfx_texture [cases]

Random edge tables, random styles, random texture bytes in the off-screen planes and random video
memory: the four planes must be identical after a style and a fill.
"""
import collections
import random
import struct
import sys

from indy500.sim import gfx_driver as g
from indy500.sim import wall_response as w
from indy500.tests.gfx import Driver

LEFT, RIGHT, PAGE = 0x1000, 0x1400, 0xA000
STYLE_ENTRY, FILL_ENTRY = 0xE0C, 0xF2E


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 300
    rng = random.Random(500)
    seen = collections.Counter()
    driver = Driver()
    ega = driver.ega
    for case in range(cases):
        first = rng.randrange(0, 100)
        last = first + rng.randrange(-1, 30)
        left = [rng.randrange(0, 320) for _ in range(200)]
        right = [min(319, max(0, l + rng.choice((0, 1, 7, 8, 9, 30, rng.randrange(-40, 100))))) for l in left]
        planes = [bytes(rng.randbytes(0x10000)) for _ in range(4)]
        ah = rng.choice((0, 8, 7, 1, 2))
        colour = rng.randrange(16)
        offsets = [rng.randrange(0, 0x800) for _ in range(4)]            # 230, 232, 234, 236
        results = []
        for original in (True, False):
            for plane, data in zip(ega.planes, planes):
                plane[:] = data
            ega.enable_set_reset, ega.map_mask, ega.write_mode, ega.rotate = 0xF, 0xF, 0, 0
            ega.function, ega.set_reset = 0, colour
            if original:
                driver.write(g.PAGE, struct.pack("<H", PAGE))
                driver.write(g.FIRST_ROW, struct.pack("<HHHH", first, last & 0xFFFF, LEFT, RIGHT))
                driver.write(LEFT, struct.pack("<200H", *left))
                driver.write(RIGHT, struct.pack("<200H", *right))
                driver.write(g.STYLE_BASE, struct.pack("<4H", *offsets))
                ok = driver.call(STYLE_ENTRY, ax=ah << 8) and driver.call(FILL_ENTRY)
                if not ok:
                    sys.exit(f"case {case}: the original did not return")
            else:
                m = w.Memory(bytearray(0x2000))
                m[g.PAGE], m[g.FIRST_ROW], m[g.LAST_ROW] = PAGE, first, last & 0xFFFF
                m[g.LEFT_TABLE], m[g.RIGHT_TABLE] = LEFT, RIGHT
                for index in range(200):
                    m[LEFT + 2 * index], m[RIGHT + 2 * index] = left[index], right[index]
                for index, value in enumerate(offsets):
                    m[g.STYLE_BASE + 2 * index] = value
                style = g.Style()
                g.set_fill_style(ega, m, style, ah << 8)
                g.fill_textured(ega, m, style)
            results.append([bytes(p) for p in ega.planes])
        for number in range(4):
            a, b = results[0][number], results[1][number]
            if a != b:
                where = [i for i in range(0x10000) if a[i] != b[i]]
                sys.exit(f"case {case} (style {ah}, rows {first}-{last}): plane {number} differs at {[hex(i) for i in where[:8]]}")
        seen["identical"] += 1
        seen[f"style {ah}"] += 1
    print(f"{cases} cases: {dict(seen)}")


if __name__ == "__main__":
    main()
