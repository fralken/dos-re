"""The views of the function keys in the status bar against the original code.

Usage: uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_setup_bar [cases for each view]

The code of the game and its driver run in Unicorn at their places (the driver at 0CDF:0000), with the pieces that the driver's own start-up puts in the
off-screen planes. For each view and for random values of the settings, 4E4C draws the bar and the routine of the view that 4E7C calls at every frame prints its values; the rebuild
(`status_bar`, `setup_bar`) does the same on empty pages and the four planes of the page are compared.
"""
import random
import struct
import sys

from unicorn import x86_const as x

from indy500.core import archive, gamefiles
from indy500.core.memory import Memory
from indy500.drivers import gfx, palette
from indy500.hardware.ega import Ega
from indy500.render3d import gauges, setup_bar, status_bar
from indy500.tests.machine import DATA, header, image
from indy500.tests.test_gfx_resources import GFX, STACK, STOP, run_start_up

DRIVER, DRAW, UPDATES = 0xCDF0, 0x4E4C, 0x1618          # the driver, the routine that draws the bar, the table of the routines of each frame
PAGE_BYTES = 8000
CARS_AT, CAR_SIZE, CAR_COUNT = 0xC000, 0x50, 40          # records for the standings, in a part of the data segment that the views do not use


def machine():
    ega, uc = run_start_up()
    uc.mem_write(DRIVER, bytes(uc.mem_read(GFX, 0x10000)))   # the driver as its start-up left it, moved to its place...
    uc.mem_write(0, image[header:header + DRIVER])           # ...and the code of the game before it
    raw = archive.item(gamefiles.read("INDY.2"), 21)         # the buffer of the car pictures that the start-up converted: AX=1 reads it again
    at = bytes(uc.mem_read(0, 0xA0000)).find(raw[:200])
    assert at > 0 and at % 16 == 0, "the buffer of the car pictures was not found"
    uc.mem_write(DATA + 4, struct.pack("<H", at >> 4))
    return ega, uc


def call(uc, offset, ax):
    for name, value in (("AX", ax), ("DS", DATA >> 4), ("ES", DATA >> 4), ("SS", STACK >> 4), ("CS", 0), ("SP", 0xFFE0)):
        uc.reg_write(getattr(x, "UC_X86_REG_" + name), value)
    uc.mem_write(STACK + 0xFFE0, struct.pack("<H", STOP))
    uc.emu_start(offset, STOP, count=5_000_000)


def randomise(m, rng, view):
    """Values in the ranges that the game gives them."""
    data = m.data
    m[0x12], m[0x14] = 0xA000, 0xA200                        # the page that is drawn on and the other one
    m[0x9560] = rng.choice((0, 0, 1, 2))
    data[0x9855] = rng.choice((0xFF, 0))
    data[0x9853] = rng.choice((0, rng.randrange(16)))
    m[0x9630] = 0x1DF8 + 0x17F * rng.randrange(17)
    m[0x962C] = 0x2FF8 + 0x31B * rng.randrange(17)
    for address in (0x9690, 0x96B4, 0x9648, 0x966C):
        m[address] = rng.randrange(3)
    for address in (0x96AA, 0x96CE, 0x9662, 0x9686):
        m[address] = rng.randrange(0x2000, 0xF000)
    for base in (0x96AE, 0x96D2, 0x9666, 0x968A):
        for i in range(3):
            m[base + 2 * i] = rng.randrange(0x3A00, 0x7000)
    for address in (0x97FB, 0x9800, 0x9807, 0x980C):
        m[address] = rng.randrange(0x800, 0x1400)
    for address in (0x97F5, 0x97F9, 0x97ED, 0x97F1):
        m[address] = rng.randrange(-0x100, 0x101) & 0xFFFF
    m[0x984F] = (100 * rng.randrange(-10, 11)) & 0xFFFF
    for address in (0x9788, 0x9786, 0x9784, 0x9782):
        m[address] = rng.randrange(0, 1000)
    m[0x9796] = rng.randrange(0, 0x600)
    m[0x9794] = rng.randrange(0, 0x600)
    m[0x9708] = rng.randrange(0, 0x400)
    m[0x9798] = rng.choice((0, rng.randrange(1, 500)))
    m[0x9698], m[0x96BC] = rng.randrange(0, 0x353), rng.randrange(0, 0x353)
    m[0x9650], m[0x9674] = rng.randrange(0, 0x2BD), rng.randrange(0, 0x2BD)
    data[0xA518] = rng.randrange(1, 201)
    m[0x9857] = rng.choice((1, 0x21, rng.randrange(2, 33)))
    cars = [CARS_AT + CAR_SIZE * i for i in range(CAR_COUNT)]
    order = rng.sample(cars, len(cars))
    for i, car in enumerate(order):
        m.data[car:car + CAR_SIZE] = bytes(CAR_SIZE)
        m[car + 0x36] = m[car + 0x3A] = order[(i + 1) % len(order)]
        m[car + 0x19] = rng.randrange(16) | rng.randrange(16) << 8
        data[car + 0x43] = rng.randrange(1, 100)
        data[car + 0x34] = rng.choice((0, 0, 0, 2, 4))
        data[car + 0x42] = rng.choice((0, rng.randrange(1, 200)))
        data[car + 4] = rng.randrange(0, data[0xA518])
        m[car + 0x40] = rng.randrange(0, 0x800)
        m[car + 0x3E] = rng.randrange(0, 2400)
        m[car + 0x1C], m[car + 0x1E] = rng.randrange(0x10000), rng.randrange(0, 40)
    m[0x9A4E] = m[0x9A50] = order[0]


def rebuilt(m, code, view, indy2):
    ega = Ega()
    gfx.initialise(ega)
    gauges.load_pieces(ega, indy2)
    little_car = setup_bar.load(ega, indy2)
    status_bar.draw_title(ega, m, code)
    bar = setup_bar.Bar(ega, m, code, little_car)
    bar.draw(view)
    bar.text.colour(0xF)
    bar.update(view)
    return ega


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 12
    original, uc = machine()
    code, indy2 = palette.segment(), gamefiles.read("INDY.2")
    base = bytes(uc.mem_read(DATA, 0x10000))
    rng, failed = random.Random(1), []
    for view in range(1, 28):
        for case in range(cases):
            m = Memory(bytearray(base))
            randomise(m, rng, view)
            uc.mem_write(DATA, bytes(m.data))
            for plane in original.planes:
                plane[:0x4000] = bytes(0x4000)
            gfx.initialise(original)
            call(uc, DRAW, view)
            original.set_reset = 0xF                          # what 4E7C does before the routine of the view: the colour is white
            uc.mem_write(DATA + 0x15D0, struct.pack("<H", view))
            call(uc, struct.unpack_from("<H", base, UPDATES + 2 * view)[0], view)
            ega = rebuilt(m, code, view, indy2)
            wrong = [(p, i) for p in range(4) for i in range(PAGE_BYTES) if original.planes[p][i] != ega.planes[p][i]]
            if wrong:
                rows = sorted({i // 40 for _, i in wrong})
                columns = sorted({i % 40 for _, i in wrong})
                failed.append(view)
                print(f"view {view} case {case}: {len(wrong)} bytes differ, rows {rows[0]}-{rows[-1]}, columns {columns[0]}-{columns[-1]}, planes {sorted({p for p, _ in wrong})}")
                break
    if failed:
        sys.exit(f"views that differ: {failed}")
    print(f"setup bar: views 1 to 27, {cases} random cases each, the four planes of the page identical")


if __name__ == "__main__":
    main()
