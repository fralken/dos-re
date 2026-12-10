"""The main menu of the running game (Spice86) against the rebuilt menu.

    python3 -m indy500.live.live_menu

The game must be running with /A and show the main menu (leave the demo with Escape and answer the question with Enter, or press Escape in a session). For each
item of the menu the planes of both pages are read from the video memory and compared with the menu that `menus.menu` makes with that item selected; the
game is driven with the Down key (the selection moves on over the items that are not available). Prints the number of bytes that differ on each page.
"""
import sys
import time

from indy500.core import gamefiles
from indy500.core.memory import Memory
from indy500.core import bitmap, archive
from indy500.drivers import gfx, palette
from indy500.engine.boot import data_image
from indy500.hardware.ega import Ega
from indy500.live import link
from indy500.live.live_opening import DS, pages
from indy500.menus.menu import Menu

MAIN = dict(title=0x3228, box=(4, 4, 0x23, 0x15), count=9, strings=0x3247, attributes=0x323E)


def key(name, hold=0.15):
    link.call("send_keyboard_key", {"key": name, "isPressed": True})
    time.sleep(hold)
    link.call("send_keyboard_key", {"key": name, "isPressed": False})


def rebuilt(selected):
    m, ega, code = Memory(data_image()), Ega(), palette.segment()
    gfx.initialise(ega)
    gfx.load_emblem(ega, bitmap.decode(archive.item(gamefiles.read("INDY.2"), gfx.EMBLEM_ITEM)))
    menu = Menu(m, ega, code)
    menu.show(selected=2, **MAIN)
    menu.draw_frame()
    menu.draw_items()
    while m[0x3202] != selected:
        menu.key(0x50)
    return [bytes(p[:0x1F40]) for p in ega.planes]


def main():
    link.call("pause_emulator")
    if link.words(DS, 0x3206, 1)[0] != MAIN["title"]:
        link.release()
        sys.exit("the main menu is not on the screen")
    link.call("resume_emulator")
    worst = 0
    for selected in (2, 3, 4, 5, 6, 7, 8, 2):
        time.sleep(1.0)
        link.call("pause_emulator")
        live = pages()
        link.call("resume_emulator")
        index = link.words(DS, 0x3202, 1)[0] if False else None
        expected = rebuilt(selected)
        counts = {page: sum(a != b for plane in range(4) for a, b in zip(live[page][plane], expected[plane])) for page in live}
        print(f"selected {selected}: bytes that differ  A000 {counts['A000']}  A200 {counts['A200']}")
        worst = max(worst, min(counts.values()))
        key("Down")
    link.release()
    sys.exit(0 if worst == 0 else 1)


if __name__ == "__main__":
    main()
