"""Compare the rebuilt sky disc (entry 37h of the graphics driver) with the original in Unicorn.

Usage: uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_gfx_sky [cases]

Every pitch and roll the game calls it with (the camera within 780h and 6C0h, in 64ths), random video memory: the four planes must be identical.
"""
import random
import struct
import sys

from indy500.sim import gfx_driver as g
from indy500.core.memory import Memory
from indy500.core import palette
from indy500.tests.gfx import Driver

ENTRY = 0x37


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 300
    rng = random.Random(500)
    driver, code = Driver(), palette.segment()
    angles = [(pitch, roll) for pitch in range(-30, 31) for roll in range(-28, 29)]
    rng.shuffle(angles)
    for case in range(cases):
        pitch, roll = angles[case % len(angles)]
        planes = [bytearray(rng.randbytes(0x10000)) for _ in range(4)]
        results = []
        for original in (True, False):
            ega = driver.ega
            for plane, data in zip(ega.planes, planes):
                plane[:] = data
            g.initialise(ega)
            if original:
                driver.write(g.PAGE, struct.pack("<H", 0xA000))
                driver.write(0x18, struct.pack("<H", 0x7C))
                if not driver.call(ENTRY, ax=pitch & 0xFFFF, bx=roll & 0xFFFF):
                    sys.exit(f"case {case} (pitch {pitch}, roll {roll}): the original did not return")
            else:
                m = Memory(bytearray(0x10000))
                m[0x18] = 0x7C
                g.sky_disc(ega, m, code, pitch, roll)
            results.append([bytes(p) for p in ega.planes])
        if results[0] != results[1]:
            number = next(n for n in range(4) if results[0][n] != results[1][n])
            where = [i for i in range(0x10000) if results[0][number][i] != results[1][number][i]]
            sys.exit(f"case {case} (pitch {pitch}, roll {roll}): plane {number} differs at {[hex(i) for i in where[:8]]} ({len(where)} bytes)")
    print(f"{cases} cases identical")


if __name__ == "__main__":
    main()
