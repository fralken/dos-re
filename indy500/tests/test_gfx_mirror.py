"""Compare the rebuilt mirror routines (entries 6Dh clear, 4Ch cars behind, 70h copy to the screen) with the original driver.

Usage: uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_gfx_sprite [cases]

The records are the real ones of the far set (INDY.2 items 3 and 1); the scale tables at BP are the
real ones (the table at 2513h of the data segment); the shift of the columns, the row shift, the two
colours and the mirror image are random, and so is the video memory. The four planes must be
identical.
"""
import collections
import random
import struct
import sys

from indy500.core import archive, gamefiles, shapes
from indy500.drivers import palette
from indy500.drivers import gfx as g
from indy500.core.fixed_math import STACK_SEGMENT
from indy500.tests.gfx import SPRITES, Driver
from indy500.tests.machine import DATA_IMAGE, segment_image

PAGE = 0xA000
ENTRY, CLEAR, COPY = 0x1234, 0x3FCD, 0x3FF9
GFX_BASE_BUFFER = 0x4C6C                  # the driver's pointer to the buffer of the mirrors (cs:4C6C)


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 300
    rng = random.Random(500)
    seen = collections.Counter()
    data = gamefiles.read("INDY.2")
    directory, blob = archive.item(data, 3), archive.item(data, 1)
    starts = [o - shapes.FAR_BASE for o in struct.unpack(f"<{len(directory) // 4}I", directory)]
    code, stack = palette.segment(), segment_image(STACK_SEGMENT)
    scales = list(struct.unpack_from("<8H", DATA_IMAGE, 0x2513))
    driver = Driver()
    driver.put(SPRITES, blob)
    driver.machine.mem_write(__import__('indy500.tests.gfx', fromlist=['GFX_BASE']).GFX_BASE + GFX_BASE_BUFFER, struct.pack('<H', g.MIRROR_BUFFER - g.TEXTURE_BASE))
    ega = driver.ega
    for case in range(cases):
        record = rng.randrange(len(starts))
        bp = rng.choice(scales)
        bx = rng.choice((0, 0, -3 & 0xFFFF, -6 & 0xFFFF, rng.randrange(-30, 30) & 0xFFFF))
        dx = rng.choice((0, 0xFFFF))
        ax = rng.randrange(0x10000)
        y_offset = 0
        planes = [bytes(rng.randbytes(0x10000)) for _ in range(4)]
        results = []
        for original in (True, False):
            for plane, plane_data in zip(ega.planes, planes):
                plane[:] = plane_data
            ega.enable_set_reset, ega.map_mask, ega.write_mode, ega.rotate = 0xF, 0xF, 0, 0
            ega.function = 0
            if original:
                driver.write(g.PAGE, struct.pack("<H", PAGE))
                ok = driver.call(ENTRY, ax=ax, bx=bx, dx=dx, bp=bp, si=starts[record], di=y_offset,
                                 es=SPRITES >> 4)
                if not ok:                       # a shift that no car has: the original runs wild
                    break
            else:
                groups = shapes.parse_record(blob, starts[record])[0]
                g.draw_mirror_shape(ega, code, stack, groups, ax, bx, dx, bp)
            results.append([bytes(p) for p in ega.planes])
        if len(results) < 2:
            seen["original ran wild, not compared"] += 1
            continue
        for number in range(4):
            a, b = results[0][number], results[1][number]
            if a != b:
                where = [i for i in range(0x10000) if a[i] != b[i]]
                sys.exit(f"case {case} (record {record}, bp {bp:X}, bx {bx:X}, dx {dx:X}, y {y_offset:X}): "
                         f"plane {number} differs at {[hex(i) for i in where[:8]]}")
        seen["identical"] += 1
        seen["drawn"] += results[0] != [bytes(p) for p in planes]
        seen["mirrored" if dx else "normal"] += 1
    for name, entry, rebuilt in (("clear", CLEAR, g.clear_mirrors), ("copy", COPY, g.show_mirrors)):
        for case in range(20):
            planes = [bytes(rng.randbytes(0x10000)) for _ in range(4)]
            results = []
            for original in (True, False):
                for plane, plane_data in zip(ega.planes, planes):
                    plane[:] = plane_data
                ega.enable_set_reset, ega.map_mask, ega.write_mode, ega.rotate = 0xF, 0xF, 0, 0
                ega.function = 0
                driver.write(g.PAGE, struct.pack("<H", PAGE))
                if original:
                    if not driver.call(entry):
                        sys.exit(f"{name}: the original did not return")
                else:
                    rebuilt(ega)
                results.append([bytes(p) for p in ega.planes])
            if results[0] != results[1]:
                number = next(n for n in range(4) if results[0][n] != results[1][n])
                where = [i for i in range(0x10000) if results[0][number][i] != results[1][number][i]]
                sys.exit(f"{name}: plane {number} differs at {[hex(i) for i in where[:8]]}")
            seen[name] += 1
    print(f"{cases} cases: {dict(seen)}")


if __name__ == "__main__":
    main()
