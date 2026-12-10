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
RACE = dict(title=0x32D0, box=(9, 6, 0x1E, 0x14), count=4, strings=0x32E7, attributes=0x32E3)         # the menu that Race opens
TEAMS = dict(title=0x343A, box=(10, 6, 0x1D, 0x11), count=3, strings=0x3450, attributes=0x344D)      # Teams
FILE = dict(title=0x336F, box=(8, 6, 0x1F, 0x13), count=8, strings=0x3394, attributes=0x338C)        # File


def key(name, hold=0.15):
    link.call("send_keyboard_key", {"key": name, "isPressed": True})
    time.sleep(hold)
    link.call("send_keyboard_key", {"key": name, "isPressed": False})


def differ(live, expected):
    """The bytes that differ inside the box of the main menu (from the top of row 4 to the bottom outline, columns 4 to 35 of the text cells): what lies outside depends on the screen before."""
    return sum(live[plane][row * 40 + col] != expected[plane][row * 40 + col]
               for plane in range(4) for row in range(4 * 8, 21 * 8 + 1) for col in range(4, 36))


def select(menu, m, selected):
    while m[0x3202] != selected:
        menu.key(0x50)


def rebuilt(selected, sub=None, chosen=0):
    """The main menu with `selected` and, if `sub` is given, over it the menu that Enter opens with `chosen` selected."""
    m, ega, code = Memory(data_image()), Ega(), palette.segment()
    gfx.initialise(ega)
    gfx.load_emblem(ega, bitmap.decode(archive.item(gamefiles.read("INDY.2"), gfx.EMBLEM_ITEM)))
    menu = Menu(m, ega, code)
    menu.show(selected=2, **MAIN)
    menu.draw_frame()
    menu.draw_items()
    select(menu, m, selected)
    if sub:
        menu.show(selected=0, **sub)
        menu.draw_frame()
        menu.draw_items()
        select(menu, m, chosen)
    return [bytes(p[:0x1F40]) for p in ega.planes]


def go_to(item):
    """Move the selection of the main menu to `item` with the Down key, reading the selection from the game."""
    for _ in range(12):
        link.call("pause_emulator")
        current = link.words(DS, 0x3202, 1)[0]
        title = link.words(DS, 0x3206, 1)[0]
        link.call("resume_emulator")
        if title == MAIN["title"] and current == item:
            return
        key("Down")
        time.sleep(0.5)
    sys.exit("could not move the selection of the main menu")


def submenu(name, sub, main_item, items):
    """Open the menu of `main_item` of the main menu (Down from Practice, then Enter) and compare it for each of its `items`, then leave it with Escape."""
    go_to(main_item)
    key("Enter")
    for chosen in items:
        time.sleep(1.0)
        link.call("pause_emulator")
        live = pages()
        chosen = link.words(DS, 0x3202, 1)[0]
        link.call("resume_emulator")
        expected = rebuilt(main_item, sub, chosen)
        counts = {page: differ(live[page], expected) for page in live}
        print(f"{name}, item {chosen}: bytes that differ  A000 {counts['A000']}  A200 {counts['A200']}")
        key("Down")
    key("Escape")
    time.sleep(1.0)


def main():
    link.call("pause_emulator")
    if link.words(DS, 0x3206, 1)[0] != MAIN["title"]:
        link.release()
        sys.exit("the main menu is not on the screen")
    link.call("resume_emulator")
    worst = 0
    go_to(2)
    for selected in (2, 3, 4, 5, 6, 7, 8, 2):
        time.sleep(1.0)
        link.call("pause_emulator")
        live = pages()
        link.call("resume_emulator")
        index = link.words(DS, 0x3202, 1)[0] if False else None
        expected = rebuilt(selected)
        counts = {page: differ(live[page], expected) for page in live}
        print(f"selected {selected}: bytes that differ  A000 {counts['A000']}  A200 {counts['A200']}")
        worst = max(worst, min(counts.values()))   # the game shows one of the two pages
        key("Down")
    for name, sub, main_item in (("race", RACE, 4), ("teams", TEAMS, 5), ("file", FILE, 6)):
        submenu(name, sub, main_item, range(sub["count"]))
    link.release()
    sys.exit(0 if worst == 0 else 1)


if __name__ == "__main__":
    main()
