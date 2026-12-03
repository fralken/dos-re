"""Compare the characters of the driver (entries 2Bh and 31h) with the rebuilt `sim/text.py`.

Usage: uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_gfx_text [cases]

Random video memory, colour, position (row, column) and characters (glyphs, new line, column commands): the planes and the
three words of the cursor must be identical. The latches are loaded from a byte of colour 0 at A600:[7394h], as the driver
does at start-up.
"""
import collections
import random
import struct
import sys

from indy500.sim import palette
from indy500.sim import gfx_driver as g
from indy500.sim import wall_response as w
from indy500.sim.text import Text
from indy500.tests.gfx import GFX_BASE, Driver

PAGE = 0xA000
POSITION, CHARACTER = 0xAD3, 0xAF6


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 300
    rng = random.Random(500)
    seen = collections.Counter()
    code = palette.segment()
    driver = Driver()
    ega = driver.ega
    for case in range(cases):
        planes = [bytes(rng.randbytes(0x10000)) for _ in range(4)]
        for plane, data in zip(ega.planes, planes):
            plane[:] = data
        offset = g.TEXTURE_BASE + 0x1080                    # the byte of colour 0 that the driver loads the latches from
        for plane in ega.planes:
            plane[offset] = 0
        driver.machine.mem_write(GFX_BASE + 0x7394, struct.pack("<H", 0x1080))
        reference = [bytes(plane) for plane in ega.planes]
        colour = rng.randrange(16)
        row, column = rng.randrange(0, 20), rng.randrange(0, 40)
        codes = [rng.choice((rng.randrange(0x20, 0x7F), rng.randrange(0x20, 0x7F), 0x0D, 0x80 + rng.randrange(0, 30)))
                 for _ in range(rng.randrange(1, 8))]
        m = w.Memory(bytearray(driver.memory(0, 0x10000)))
        text = Text(ega, m, code)
        results = []
        for original in (True, False):
            for plane, data in zip(ega.planes, reference):
                plane[:] = data
            ega.enable_set_reset, ega.map_mask, ega.write_mode, ega.rotate, ega.function = 0xF, 0xF, 0, 0, 0
            if original:
                driver.write(g.PAGE, struct.pack("<H", PAGE))
                g.set_colour(ega, colour << 8)
                ok = driver.call(POSITION, ax=column, bx=row)
                for value in codes:
                    ok = ok and driver.call(CHARACTER, ax=value)
                if not ok:
                    sys.exit(f"case {case}: the original did not return")
                cursor = tuple(int.from_bytes(driver.memory(a, 2), "little") for a in (0x228, 0x22A, 0x22C))
            else:
                text.colour(colour)
                text.move(column, row)
                for value in codes:
                    text.character(value)
                cursor = (m[0x228], m[0x22A], m[0x22C])
            results.append(([bytes(p) for p in ega.planes], cursor))
        if results[0] != results[1]:
            sys.exit(f"case {case}: planes or cursor differ ({results[0][1]} vs {results[1][1]}; codes {codes})")
        seen["identical"] += 1
    print(f"{cases} cases: {dict(seen)}")


if __name__ == "__main__":
    main()
