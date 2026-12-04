"""Compare the needles of the dashboard (driver entry 58h, 348A) with the rebuilt `sim/gauges.py`.

Usage: uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_gauges [cases]

A random record of the 11 gauges of a car (red or blue), random values that fit the gauge, old values that are
'nothing yet' or other values, a random screen and the real picture of the dashboard in the off-screen planes. The
gauges whose routine is not rebuilt are left unchanged (new = old). The planes and the record must be identical.
"""
import collections
import random
import struct
import sys

from indy500.core import archive, gamefiles
from indy500.drivers import palette
from indy500.drivers import gfx as g
from indy500.core.memory import Memory
from indy500.render3d import gauges
from indy500.hardware.ega import Ega
from indy500.tests.gfx import GFX_BASE, Driver
from indy500.tests.machine import DATA

ENTRY, PAGE = 0x348A, 0xA000
RANGES = {0: (0, 0x3000), 1: (0, 0xEE), 2: (0x90, 0x100), 3: (0, 0x30), 5: (0, 0x24),
          11: (0, 0x3400), 13: (0xB0, 0xFA), 14: (0, 0x30),
          4: (0, 5), 6: (0, 1), 7: (0, 0x2000), 8: (0, 0x2000), 9: (1, 9), 10: (0, 1),
          15: (0, 5), 17: (0, 1), 18: (0, 0x2000), 19: (0, 0x2000), 20: (1, 9), 21: (0, 1),
          22: (0, 0x3400), 23: (0, 0xEE), 24: (0, 999), 25: (0, 99), 26: (0, 5), 27: (0, 99), 28: (0, 1), 29: (0, 0x2000),
          30: (0, 0x2000), 31: (1, 9), 32: (0, 1)}


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 300
    rng = random.Random(500)
    seen = collections.Counter()
    data = gamefiles.read("INDY.2")
    code = palette.segment()
    driver = Driver()
    ega = driver.ega
    pictures = {number: archive.item(data, number) for number in (8, 9, 10)}
    driver.machine.mem_write(GFX_BASE + 0x4C68, struct.pack("<H", gauges.DASHBOARD_COPY))
    driver.machine.mem_write(GFX_BASE + 0x7396, struct.pack("<H", 0x1081))       # and the byte of colour 7 (the display)
    driver.machine.mem_write(GFX_BASE + 0x7394, struct.pack("<H", 0x1080))       # the byte of colour 0 the latches are loaded from
    driver.machine.mem_write(GFX_BASE + gauges.PIECE_TABLE, b"".join(struct.pack("<H", o) for o in gauges.PIECE_OFFSETS))
    driver.machine.mem_write(GFX_BASE + 0x48B5, struct.pack("<H", DATA >> 4))     # the driver restores DS from here
    for case in range(cases):
        car = rng.choice((0, 1, 2))
        picture = pictures[8 + car]
        planes = [bytearray(rng.randbytes(0x10000)) for _ in range(4)]
        for number, plane in enumerate(planes):
            offset = g.TEXTURE_BASE + gauges.DASHBOARD_COPY
            plane[offset:offset + 2080] = picture[number * 2080:(number + 1) * 2080]
            plane[gauges.PICTURE_ROWS:gauges.PICTURE_ROWS + 2080] = picture[number * 2080:(number + 1) * 2080]
        scratch = Ega()
        gauges.load_pieces(scratch, data)
        for number, plane in enumerate(planes):
            lo, hi = g.TEXTURE_BASE + gauges.PIECE_OFFSETS[0], g.TEXTURE_BASE + gauges.PIECE_OFFSETS[-1] + 0x80
            plane[lo:hi] = scratch.planes[number][lo:hi]
        for plane in ega.planes:
            pass
        m = Memory(bytearray(driver.memory(0, 0x10000)))
        m.data[0x348A] = car
        gauges.initialise(m)
        for index in range(gauges.GAUGES):
            entry = gauges.RECORD + 12 * index
            low, high = RANGES.get(m[entry] // 2, (0, 1))
            new = rng.randrange(low, high + 1)
            if m[entry] // 2 in RANGES:
                old = rng.choice((0xFFFF, rng.randrange(low, high + 1), new))
            else:
                new = old = rng.randrange(0x100)
            m[entry + 2], m[entry + 4] = new, old
            if old != 0xFFFF:                                  # the box that the last drawing left
                m[entry + 6], m[entry + 8] = rng.randrange(0x63, 0xA8), rng.randrange(0, 0x140)
                m.data[entry + 10], m.data[entry + 11] = rng.randrange(1, 6), rng.randrange(1, 20)
        for number, plane in enumerate(planes):
            plane[g.TEXTURE_BASE + 0x1080] = 0
            plane[g.TEXTURE_BASE + 0x1081] = 0xFF if number < 3 else 0
        reference = bytes(m.data)
        results = []
        for original in (True, False):
            for plane, plane_data in zip(ega.planes, planes):
                plane[:] = plane_data
            ega.enable_set_reset, ega.map_mask, ega.write_mode, ega.rotate, ega.function = 0xF, 0xF, 0, 0, 0
            ega.bit_mask = 0xFF
            if original:
                driver.write(0, reference)
                driver.write(g.PAGE, struct.pack("<H", PAGE))
                for address, value in g.VIEW_VARIABLES.items():
                    driver.write(address, struct.pack("<H", value))
                driver.write(g.PAGE, struct.pack("<H", PAGE))
                g.set_colour(ega, 0x0F00)
                if not driver.call(ENTRY, si=gauges.RECORD):
                    sys.exit(f"case {case}: the original did not return")
                record = driver.memory(gauges.RECORD, 12 * gauges.GAUGES)
                pen = driver.memory(0x21C, 8)
            else:
                mm = Memory(bytearray(reference))
                g.initialise_memory(mm)
                g.set_colour(ega, 0x0F00)
                gauges.draw(ega, mm, code)
                record = bytes(mm.data[gauges.RECORD:gauges.RECORD + 12 * gauges.GAUGES])
                pen = bytes(mm.data[0x21C:0x224])
            results.append(([bytes(p) for p in ega.planes], record, pen))
        if results[0][0] != results[1][0]:
            number = next(n for n in range(4) if results[0][0][n] != results[1][0][n])
            where = [i for i in range(0x10000) if results[0][0][number][i] != results[1][0][number][i]]
            for index in range(gauges.GAUGES):
                entry = gauges.RECORD + 12 * index
                print(index, [hex(Memory(bytearray(reference))[entry + 2 * k]) for k in range(6)])
            sys.exit(f"case {case} (car {car}): plane {number} differs at {[hex(i) for i in where[:8]]}")
        if results[0][1] != results[1][1]:
            sys.exit(f"case {case} (car {car}): the record differs\n{results[0][1].hex()}\n{results[1][1].hex()}")
        seen["identical"] += 1
        seen[f"car {car}"] += 1
    driver.machine.mem_write(GFX_BASE + 0x4C02, b"".join(struct.pack("<H", o) for o in gauges.FLAG_OFFSETS))
    for state in range(6):                                           # the flag of the status bar (5Bh, 0Ah)
        planes = [bytearray(rng.randbytes(0x10000)) for _ in range(4)]
        scratch = Ega()
        gauges.load_pieces(scratch, data)
        for number, plane in enumerate(planes):
            lo, hi = g.TEXTURE_BASE + min(gauges.FLAG_OFFSETS), g.TEXTURE_BASE + gauges.FLAG_OFFSETS[-1] + 0x40
            plane[lo:hi] = scratch.planes[number][lo:hi]
        results = []
        for original in (True, False):
            for plane, plane_data in zip(ega.planes, planes):
                plane[:] = plane_data
            ega.enable_set_reset, ega.map_mask, ega.write_mode, ega.rotate, ega.function = 0xF, 0xF, 0, 0, 0
            if original:
                driver.write(g.PAGE, struct.pack("<H", PAGE))
                if not driver.call(0x28C6, ax=0xA, bx=state):
                    sys.exit(f"flag {state}: the original did not return")
            else:
                gauges.draw_flag(ega, state)
            results.append([bytes(p) for p in ega.planes])
        if results[0] != results[1]:
            sys.exit(f"flag {state}: planes differ")
        seen["flags"] += 1
    print(f"{cases} cases: {dict(seen)}")


if __name__ == "__main__":
    main()
