"""Check the resources that the rebuilt driver puts in the off-screen planes against the original.

Usage: uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_gfx_resources

The original start-up code of the driver (entry 88h) runs in Unicorn; the routines of the game that it
calls to select and read the items of INDY.2 are replaced by Python (the same files, unpacked
by sim/archive.py). Where the raw pictures land in the four planes must be what
`gfx.load_resources` writes.
"""
import struct
import sys

from unicorn import UC_HOOK_CODE, UC_HOOK_INTR, UC_ARCH_X86, UC_MODE_16, Uc, UcError
from unicorn import x86_const as x

from indy500.core import archive, gamefiles
from indy500.drivers import palette
from indy500.drivers import gfx as g
from indy500.hardware.ega import Ega
from indy500.tests import ega_unicorn
from indy500.tests.machine import DATA, DATA_IMAGE

GFX, STUB, STACK, STOP = 0x30000, 0x70000, 0x50000, 0xFFF0
SELECT, READ, ALLOCATE = (0x139, 0xB3), 0x192, 0x1A8
CALLBACKS = (0x139, 0x192, 0x1A8, 0xB3, 0x9DF, 0xA39, 0xAB8)


def run_start_up():
    uc = Uc(UC_ARCH_X86, UC_MODE_16)
    uc.mem_map(0, 0xA0000)
    uc.mem_map(0xB0000, 0x50000)
    uc.mem_write(GFX, palette.segment())
    uc.mem_write(DATA, DATA_IMAGE)
    ega = Ega()
    ega_unicorn.attach(uc, ega)
    uc.mem_write(GFX + 0x48B1, struct.pack("<H", STUB >> 4))           # segment of the callbacks
    for offset in CALLBACKS:
        uc.mem_write(STUB + offset, b"\xcb")
    files = {1: gamefiles.read("INDY.1"), 2: gamefiles.read("INDY.2")}
    current, heap = {"stream": b"", "position": 0}, [0x8000]
    read = lambda name: uc.reg_read(getattr(x, "UC_X86_REG_" + name))

    def hook(u, address, size, data):
        offset = address - STUB
        if not (0 <= offset < 0x1000 and offset in CALLBACKS):
            return
        ax, bx, cx, dx, ds = read("AX"), read("BX"), read("CX"), read("DX"), read("DS")
        if offset in SELECT:
            current["stream"], current["position"] = archive.item(files[ax & 0xFF], ax >> 8), 0
            u.reg_write(x.UC_X86_REG_EFLAGS, read("EFLAGS") & ~1)
        elif offset == READ:
            chunk = current["stream"][current["position"]:current["position"] + cx]
            current["position"] += len(chunk)
            u.mem_write(ds * 16 + dx, chunk)
            u.reg_write(x.UC_X86_REG_AX, len(chunk))
        elif offset == ALLOCATE:
            u.reg_write(x.UC_X86_REG_AX, heap[0])
            heap[0] += bx + 1

    uc.hook_add(UC_HOOK_CODE, hook)
    uc.hook_add(UC_HOOK_INTR, lambda u, number, data: None)
    for name, value in (("AX", 0x56), ("DS", DATA >> 4), ("ES", STUB >> 4), ("SS", STACK >> 4),
                        ("CS", GFX >> 4), ("SP", 0xFFE0)):
        uc.reg_write(getattr(x, "UC_X86_REG_" + name), value)
    uc.mem_write(STACK + 0xFFE0, struct.pack("<HH", STOP, 0))
    uc.reg_write(x.UC_X86_REG_EFLAGS, 0x202)
    try:
        uc.emu_start(GFX + 0x88, STOP, count=50_000_000)
    except UcError as error:
        sys.exit(f"the start-up code stopped: {error}")
    return ega, uc


def main():
    original, _ = run_start_up()
    rebuilt = Ega()
    data = gamefiles.read("INDY.2")
    g.load_resources(rebuilt, {number: archive.item(data, number) for number, _, _ in g.RESOURCES})
    for number, offset, size in g.RESOURCES:
        for plane in range(4):
            start = g.TEXTURE_BASE + offset
            if original.planes[plane][start:start + size] != rebuilt.planes[plane][start:start + size]:
                sys.exit(f"item {number}: plane {plane} differs")
    print("resources: items 4, 9 and 11 are where the driver puts them, in the four planes")


if __name__ == "__main__":
    main()
