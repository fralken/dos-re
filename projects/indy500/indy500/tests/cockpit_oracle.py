"""The cockpit view against the original frame: from a live snapshot of the memory (`work/indy500/snap/snapN.bin` and `.json`, taken at 6AFF), the rest of
the frame and one whole frame of the original run in Unicorn (the oracle of `docs/graphics.md`); the rebuilt `Cockpit.render` draws the memory of the start
of that whole frame, and the two pages are compared where the original wrote.

    uv run --python 3.13 --with unicorn==2.1.4 --with numpy python -m indy500.tests.cockpit_oracle [N ...]

Not part of the test suite: it needs the snapshots of a live session. Left out of the comparison: the rectangles of the three sprites of entry 4Fh (the
tyres and the upper edge of the dashboard). Their driver routine 427C copies the solid runs from the off-screen video memory (A600h, write mode 1), and
the runs and their descriptors are put there by the compilation of the sprites at the start of the driver (0380-0525), which a snapshot of the main memory
does not hold. Those sprites were compared with the screenshots of the snapshots instead. A byte counts as written even if the bit mask let only some of
its pixels through: the needles, which the original draws only where they changed, can show a pixel or two there (they have their own test, test_gauges).
"""
import json
import pathlib
import sys

import numpy as np
from unicorn import UC_ARCH_X86, UC_HOOK_CODE, UC_MODE_16, Uc, UcError
from unicorn import x86_const as x

from indy500.core import archive, gamefiles
from indy500.core.memory import Memory
from indy500.drivers import gfx
from indy500.drivers.gfx import cockpit as gfx_cockpit
from indy500.frontends.game.cockpit import Cockpit
from indy500.hardware.ega import Ega
from indy500.tests import ega_unicorn

SNAPSHOTS = pathlib.Path(__file__).resolve().parents[4] / "work" / "indy500" / "snap"
WAIT = 0x0C0A                       # the main loop waits there for the counter of the frames
FLIP_WAIT, FLIP_FLAG = 0x0619, 0x0265   # the driver waits for the page flip (the retrace ends it)
FRAMES, CAMERA, CAMERA_COPY = 0x9584, 0x9540, 0x9584
DRIVER_SEGMENT, PAGE_SEGMENT = 0x0CDF, 0x12
SCENE_TOP, SCENE_BOTTOM = 24, 148
SEGMENTS = ("CS", "DS", "ES", "SS")


def original_frame(number):
    """The memory at the start of the whole frame (data and stack segments), the page the original drew on and the offsets it wrote."""
    snap = (SNAPSHOTS / f"snap{number}.bin").read_bytes()
    cpu = json.loads((SNAPSHOTS / f"snap{number}.json").read_text())["cpu"]
    value = lambda v: int(v, 16) if isinstance(v, str) else v
    uc = Uc(UC_ARCH_X86, UC_MODE_16)
    uc.mem_map(0, 0xA0000)
    uc.mem_map(0xB0000, 0x50000)
    uc.mem_write(0, snap)
    video = Ega()
    ega_unicorn.attach(uc, video)
    for register in ("AX", "BX", "CX", "DX", "SI", "DI", "SP", "BP", "CS", "DS", "ES", "SS"):
        key = register if register in SEGMENTS else "E" + register      # the snapshot names EAX.. and CS..
        uc.reg_write(getattr(x, "UC_X86_REG_" + register), value(cpu[key]) & 0xFFFF)
    uc.reg_write(x.UC_X86_REG_EFLAGS, 0x202)
    code, data, stack = value(cpu["CS"]) * 16, value(cpu["DS"]) * 16, value(cpu["SS"]) * 16
    flip = code + DRIVER_SEGMENT * 16 + FLIP_WAIT
    uc.hook_add(UC_HOOK_CODE, lambda u, a, s, d: u.mem_write(u.reg_read(x.UC_X86_REG_DS) * 16 + FLIP_FLAG, b"\x00"), begin=flip, end=flip)

    def run(begin, until, limit):
        try:
            uc.emu_start(begin, until, count=limit)
        except UcError as error:
            sys.exit(f"snapshot {number}: {error}")

    run(code + value(cpu["IP"]), code + WAIT, 3_000_000)
    camera = bytes(uc.mem_read(data + CAMERA, 24))
    uc.mem_write(data + CAMERA_COPY, camera)                   # the same camera again, and one frame due
    uc.mem_write(data + FRAMES, (1).to_bytes(2, "little"))
    start = Memory(bytearray(uc.mem_read(data, 0x10000)))
    start.stack = Memory(bytearray(uc.mem_read(stack, 0x10000)))
    video.planes = [bytearray(0x10000) for _ in range(4)]
    items = gamefiles.read("INDY.2")
    gfx.load_resources(video, {item: archive.item(items, item) for item in (4, 9, 11)})
    written = set()
    write = video.write

    def recorded(offset, byte):
        written.add(offset)
        write(offset, byte)

    video.write = recorded
    run(code + WAIT, 0, 6_000_000)
    page = (start[PAGE_SEGMENT] - 0xA000) * 16
    return start, video.planes, page, written


def pixels(planes, offset):
    rows = offset + np.arange(200)[:, None] * 40 + np.arange(40)[None, :]
    out = np.zeros((200, 320), dtype=np.uint8)
    for plane, data in enumerate(planes):
        out |= (np.unpackbits(np.frombuffer(bytes(data), dtype=np.uint8)[rows], axis=1) << plane).astype(np.uint8)
    return out


def sprite_boxes(cockpit, m):
    """The rectangles (rows, byte columns) of the sprites that entry 4Fh draws for this memory."""
    boxes, blit = [], gfx_cockpit.blit_sprite

    def record(ega, sprite, column, row, page=0):
        rows = gfx_cockpit._packed(sprite)
        width = max((cell for line in rows for cell, _, _ in line), default=0) + 1
        boxes.append((row, min(row + len(rows), SCENE_BOTTOM), column // 8, column // 8 + width))

    gfx_cockpit.blit_sprite = record
    try:
        gfx_cockpit.draw_tyres(Ega(), Memory(bytearray(m.data)), cockpit.sprites, {}, 0)
    finally:
        gfx_cockpit.blit_sprite = blit
    return boxes


def main():
    numbers = sys.argv[1:] or sorted(path.stem[4:] for path in SNAPSHOTS.glob("snap*.json"))
    for number in numbers:
        start, planes, page, written = original_frame(number)
        cockpit = Cockpit()
        boxes = sprite_boxes(cockpit, start)
        cockpit.render(start, 0)
        mine, theirs = pixels(cockpit.ega.planes, 0), pixels(planes, page)
        cells = np.zeros(200 * 40, dtype=bool)
        for offset in written:
            if 0 <= offset - page < 200 * 40:
                cells[offset - page] = True
        compared = np.repeat(cells.reshape(200, 40), 8, axis=1)
        for top, bottom, left, right in boxes:
            compared[top:bottom, left * 8:right * 8] = False
        differ = (mine != theirs) & compared
        scene = slice(SCENE_TOP, SCENE_BOTTOM)
        print(f"snapshot {number}: scene rows {SCENE_TOP}-{SCENE_BOTTOM - 1}: {int(differ[scene].sum())} pixels differ of {int(compared[scene].sum())} "
              f"compared; elsewhere (what the original redrew of the bar and the dashboard): {int(differ.sum() - differ[scene].sum())} of "
              f"{int(compared.sum() - compared[scene].sum())}")


if __name__ == "__main__":
    main()
