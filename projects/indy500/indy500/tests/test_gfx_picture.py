"""Compare the title pictures (entry 79h) with the original in Unicorn.

Usage: uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_gfx_picture

The original entry runs with the routines of the game that select and read an item of INDY.1 replaced by Python (the same files,
unpacked by core/archive.py). The four planes after each of the four pictures, on both pages, must be those of `draw_picture`."""
import struct
import sys

from unicorn import UC_HOOK_CODE
from unicorn import x86_const as x

from indy500.core import archive, gamefiles
from indy500.drivers import gfx as g
from indy500.tests.gfx import GFX_BASE, Driver

ENTRY, CEREMONY_ENTRY, STUB = 0x79, 0x7C, 0x70000
SELECT, READ, CLOSE = 0x139, 0x192, 0x14A
BUFFER = 0x8000                       # the segment of the picture buffer ([0006]) for the test


def main():
    files = {1: gamefiles.read("INDY.1"), 2: gamefiles.read("INDY.2")}
    cases = 0
    for page, offset in ((0xA000, 0), (0xA200, 0x2000)):
        driver = Driver()
        machine = driver.machine
        machine.mem_write(GFX_BASE + 0x48B1, struct.pack("<H", STUB >> 4))
        for entry in (SELECT, READ, CLOSE):
            machine.mem_write(STUB + entry, b"\xcb")
        current = {"stream": b"", "position": 0}

        def hook(uc, address, size, data):
            where = address - STUB
            if where not in (SELECT, READ, CLOSE):
                return
            read = lambda name: uc.reg_read(getattr(x, "UC_X86_REG_" + name))
            if where == SELECT:
                ax = read("AX")
                current["stream"], current["position"] = archive.item(files[ax & 0xFF], ax >> 8), 0
                uc.reg_write(x.UC_X86_REG_EFLAGS, read("EFLAGS") & ~1)
            elif where == READ:
                chunk = current["stream"][current["position"]:current["position"] + read("CX")]
                current["position"] += len(chunk)
                uc.mem_write(read("DS") * 16 + read("DX"), chunk)
                uc.reg_write(x.UC_X86_REG_AX, len(chunk))

        machine.hook_add(UC_HOOK_CODE, hook)
        driver.write(g.PAGE, struct.pack("<H", page))
        driver.write(0x06, struct.pack("<H", BUFFER))
        rebuilt = Driver().ega
        for number, item_number in enumerate(g.ITEMS):
            driver.ega.write_mode = 0
            if not driver.call(ENTRY, ax=number):
                sys.exit(f"picture {number}: the original did not return")
            g.draw_picture(rebuilt, archive.item(files[1], item_number)[:g.ITEM_SIZE], number, offset)
            for plane in range(4):
                if driver.ega.planes[plane] != rebuilt.planes[plane]:
                    where = [i for i in range(0x10000) if driver.ega.planes[plane][i] != rebuilt.planes[plane][i]]
                    sys.exit(f"page {page:X} picture {number} plane {plane} differs at {[hex(i) for i in where[:8]]} ({len(where)} bytes)")
            cases += 1
        for car in (0, 1, 2):                              # entry 7Ch: the six pictures of the ceremony with the colours of each car
            driver.write(0x348A, struct.pack("<H", car))
            rebuilt_ceremony = Driver().ega
            driver.ega.planes = [bytearray(len(plane)) for plane in driver.ega.planes]
            for number in range(4, 10):
                driver.ega.write_mode = 0
                if not driver.call(CEREMONY_ENTRY, ax=number):
                    sys.exit(f"ceremony picture {number}: the original did not return")
                g.draw_picture(rebuilt_ceremony, archive.item(files[2], g.CEREMONY_ITEM + number - 4)[:g.CEREMONY_SIZE], number, offset, car)
            for plane in range(4):
                if driver.ega.planes[plane] != rebuilt_ceremony.planes[plane]:
                    where = [i for i in range(0x10000) if driver.ega.planes[plane][i] != rebuilt_ceremony.planes[plane][i]]
                    sys.exit(f"page {page:X} ceremony, car {car}, plane {plane} differs at {[hex(i) for i in where[:8]]} ({len(where)} bytes)")
            cases += 6
    print(f"{cases} pictures identical in the four planes (4 bands on both pages)")


if __name__ == "__main__":
    main()
