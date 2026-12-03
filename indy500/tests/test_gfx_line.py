"""Compare the rebuilt pen, colour and line routines of the graphics driver with the original.

Usage: uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_gfx_line [cases]

Entries 1Fh (colour), 22h (move) and 25h (line): random start and end, rows, columns, steep and flat
lines, random video memory and random logical operation. The planes and the four variables of the
pen must be identical.
"""
import collections
import random
import struct
import sys

from indy500.sim import gfx_driver as g
from indy500.sim import wall_response as w
from indy500.tests.gfx import Driver

PAGE = 0xA000
COLOUR, MOVE, LINE = 0x1F, 0x22, 0x25
ENTRY = {COLOUR: 0x67E, MOVE: 0x685, LINE: 0x6B1}


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 500
    rng = random.Random(500)
    seen = collections.Counter()
    driver = Driver()
    ega = driver.ega
    for case in range(cases):
        planes = [bytes(rng.randbytes(0x10000)) for _ in range(4)]
        y0, x0 = rng.randrange(0, 190), rng.randrange(0, 320)
        kind = rng.choice(("any", "any", "row", "column", "steep", "flat", "short"))
        y1, x1 = rng.randrange(0, 190), rng.randrange(0, 320)
        if kind == "row": y1 = y0
        elif kind == "column": x1 = x0
        elif kind == "steep": x1 = x0 + rng.randrange(-8, 9); y1 = y0 + rng.choice((-1, 1)) * rng.randrange(20, 80)
        elif kind == "flat": y1 = y0 + rng.randrange(-8, 9); x1 = x0 + rng.choice((-1, 1)) * rng.randrange(20, 120)
        elif kind == "short": y1 = y0 + rng.randrange(-3, 4); x1 = x0 + rng.randrange(-3, 4)
        y1, x1 = min(max(y1, 0), 190), min(max(x1, 0), 319)
        colour, function = rng.randrange(16), rng.choice((0, 0, 0, 1, 2, 3))
        results = []
        for original in (True, False):
            for plane, data in zip(ega.planes, planes):
                plane[:] = data
            ega.enable_set_reset, ega.map_mask, ega.write_mode, ega.rotate = 0xF, 0xF, 0, 0
            ega.function = function
            if original:
                driver.write(g.PAGE, struct.pack("<H", PAGE))
                ok = driver.call(ENTRY[COLOUR], ax=colour << 8)
                ok = ok and driver.call(ENTRY[MOVE], ax=y0, bx=x0)
                ok = ok and driver.call(ENTRY[LINE], ax=y1, bx=x1)
                if not ok:
                    sys.exit(f"case {case}: the original did not return")
                pen = driver.memory(g.PEN_X, 6)
            else:
                m = w.Memory(bytearray(0x400))
                g.set_colour(ega, colour << 8)
                g.move_to(m, y0, x0)
                g.line_to(ega, m, y1, x1)
                pen = bytes(m.data[g.PEN_X:g.PEN_X + 6])
            results.append(([bytes(p) for p in ega.planes], pen))
        if results[0][1] != results[1][1]:
            sys.exit(f"case {case} ({kind}) from {y0},{x0} to {y1},{x1}: pen {results[0][1].hex()} != {results[1][1].hex()}")
        for number in range(4):
            a, b = results[0][0][number], results[1][0][number]
            if a != b:
                where = [i for i in range(0x10000) if a[i] != b[i]]
                sys.exit(f"case {case} ({kind}) from {y0},{x0} to {y1},{x1}: plane {number} differs at {[hex(i) for i in where[:8]]}")
        seen["identical"] += 1
        seen[kind] += 1
    print(f"{cases} cases: {dict(seen)}")


if __name__ == "__main__":
    main()
