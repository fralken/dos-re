"""Compare the emblem of the main menu (entry 5Bh with AX = 9) with the original in Unicorn.

Usage: uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_gfx_emblem

The start-up of the driver runs in Unicorn (as in test_gfx_resources), then entry 5Bh with AX = 9 on both pages. The planes of the page and the
off-screen piece must be those of `load_emblem` and `draw_emblem`."""
import struct
import sys

from unicorn import x86_const as x

from indy500.core import archive, bitmap, gamefiles
from indy500.drivers import gfx as g
from indy500.hardware.ega import Ega
from indy500.tests.machine import DATA
from indy500.tests.test_gfx_resources import GFX, STACK, STOP, run_start_up


def main():
    original, uc = run_start_up()
    rebuilt = Ega()
    picture = bitmap.decode(archive.item(gamefiles.read("INDY.2"), g.EMBLEM_ITEM))
    g.load_emblem(rebuilt, picture)
    start, size = g.OFF_SCREEN + g.EMBLEM_OFFSET, g.EMBLEM_COLUMNS * g.EMBLEM_ROWS
    for plane in range(4):
        if original.planes[plane][start:start + size] != rebuilt.planes[plane][start:start + size]:
            sys.exit(f"the piece in the off-screen planes differs in plane {plane}")
    for page, offset in ((0xA000, 0), (0xA200, 0x2000)):
        uc.mem_write(DATA + 0x12, struct.pack("<H", page))
        for name, value in (("AX", 9), ("BX", 0), ("DS", DATA >> 4), ("SS", STACK >> 4), ("CS", GFX >> 4), ("SP", 0xFFE0)):
            uc.reg_write(getattr(x, "UC_X86_REG_" + name), value)
        uc.mem_write(STACK + 0xFFE0, struct.pack("<HH", STOP, 0))
        uc.reg_write(x.UC_X86_REG_EFLAGS, 0x202)
        uc.emu_start(GFX + 0x5B, STOP, count=2_000_000)
        g.draw_emblem(rebuilt, offset)
        for plane in range(4):                       # the page (the off-screen planes hold other pieces that this test does not load)
            if original.planes[plane][:0x4000] != rebuilt.planes[plane][:0x4000]:
                where = [i for i in range(0x4000) if original.planes[plane][i] != rebuilt.planes[plane][i]]
                sys.exit(f"page {page:X}: plane {plane} differs at {[hex(i) for i in where[:8]]} ({len(where)} bytes)")
    print("emblem: the piece in the off-screen planes and the picture on both pages are identical in the four planes")


if __name__ == "__main__":
    main()
