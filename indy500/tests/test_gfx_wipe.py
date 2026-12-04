"""Compare the rolling line of the end of the replay (entry 64h) with the original in Unicorn.

Usage: uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_gfx_wipe [cases]
"""
import random
import struct
import sys

from indy500.drivers import gfx as g
from indy500.drivers import palette
from indy500.tests.gfx import Driver

ENTRY = 0x64


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 300
    rng = random.Random(500)
    driver, code = Driver(), palette.segment()
    for case in range(cases):
        row = rng.choice((rng.randrange(0, 0x7C, 2), rng.randrange(0, 200), 0x7A, 0, 146, 147, 148))
        planes = [bytearray(rng.randbytes(0x10000)) for _ in range(4)]
        results = []
        for original in (True, False):
            ega = driver.ega
            for plane, data in zip(ega.planes, planes):
                plane[:] = data
            ega.enable_set_reset, ega.set_reset, ega.map_mask, ega.write_mode, ega.rotate, ega.function = 0xF, rng.randrange(16) if False else 3, 0xF, 0, 0, 0
            ega.bit_mask = 0xFF
            if original:
                driver.write(g.PAGE, struct.pack("<HHH", 0xA200, 0xA000, 0xA200))
                if not driver.call(ENTRY, ax=row):
                    sys.exit(f"case {case}: the original did not return")
            else:
                g.wipe_line(ega, row, code)
            results.append([bytes(p) for p in ega.planes])
        if results[0] != results[1]:
            number = next(n for n in range(4) if results[0][n] != results[1][n])
            where = [i for i in range(0x10000) if results[0][number][i] != results[1][number][i]]
            sys.exit(f"case {case} row {row}: plane {number} differs at {[hex(i) for i in where[:8]]}")
    print(f"{cases} cases identical")


if __name__ == "__main__":
    main()
