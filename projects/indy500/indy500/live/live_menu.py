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
from indy500.live.replay_frames import wait
from indy500.menus import screens
from indy500.menus.menu import Menu
from indy500.menus.screens import FILE, MAIN, RACE, SETUP, TEAMS


KEY_LOOP = 0xB4CB


def key(name, hold=0.15):
    link.call("send_keyboard_key", {"key": name, "isPressed": True})
    time.sleep(hold)
    link.call("send_keyboard_key", {"key": name, "isPressed": False})


def stop_in_loop():
    """Stop the game at the top of the loop of the keys (0B4CB). A menu keeps copying one page over the other through the latches of the EGA: reading the video
    memory in the middle of a copy changes the latches and spoils the screen of the game, so it must not be paused anywhere."""
    if not wait(KEY_LOOP, 10):
        link.release()
        sys.exit("the loop of the keys of the menu was not reached")


def where(live, expected):
    """The rows and columns that hold the differences (for the report)."""
    cells = [(row, col) for plane in range(4) for row in range(4 * 8, 21 * 8 + 1) for col in range(4, 36) if live[plane][row * 40 + col] != expected[plane][row * 40 + col]]
    if not cells:
        return ""
    return f"rows {min(r for r, _ in cells)}-{max(r for r, _ in cells)} columns {min(c for _, c in cells)}-{max(c for _, c in cells)}"


def differ(live, expected):
    """The bytes that differ inside the box of the main menu (from the top of row 4 to the bottom outline, columns 4 to 35 of the text cells): what lies outside depends on the screen before."""
    return sum(live[plane][row * 40 + col] != expected[plane][row * 40 + col]
               for plane in range(4) for row in range(4 * 8, 21 * 8 + 1) for col in range(4, 36))


def select(menu, m, selected):
    while m[0x3202] != selected:
        menu.key(0x50)


def rebuilt(selected, sub=None, chosen=0, state=(0, 0), question=False):
    """The main menu with `selected` and, if `sub` is given, over it the menu that Enter opens with `chosen` selected."""
    m, ega, code = Memory(data_image()), Ega(), palette.segment()
    gfx.initialise(ega)
    gfx.load_emblem(ega, bitmap.decode(archive.item(gamefiles.read("INDY.2"), gfx.EMBLEM_ITEM)))
    menu = Menu(m, ega, code)
    menu.show(selected=2, **MAIN)
    menu.draw_frame()
    menu.draw_items()
    select(menu, m, selected)
    if question:
        screens.quit_question(menu)
    if sub:
        if sub is SETUP:
            screens.setup(menu, *state)
        else:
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


def option_state():
    """The sound (C360: A886 & 3) and the detail of the graphics (1036: 956A, 9568) of the running game."""
    sound = link.words(DS, 0xA886, 1)[0] & 3
    auto = link.words(DS, 0x956A, 1)[0] & 1
    return sound, 0 if auto else link.words(DS, 0x9568, 1)[0] + 1


def question():
    """The question of Quit: compare it, then answer N."""
    go_to(8)
    key("Enter")
    time.sleep(1.5)
    link.call("pause_emulator")                 # the question does not draw while it waits for the answer
    live = pages()
    link.call("resume_emulator")
    counts = {page: differ(live[page], rebuilt(8, question=True)) for page in live}
    print(f"quit question: bytes that differ  A000 {counts['A000']}  A200 {counts['A200']}")
    key("N")
    time.sleep(1.0)
    return max(counts.values())


failures = []


def submenu(name, sub, main_item, items):
    """Open the menu of `main_item` of the main menu (Down from Practice, then Enter) and compare it for each of its `items`, then leave it with Escape."""
    go_to(main_item)
    key("Enter")
    for chosen in items:
        time.sleep(1.8)
        stop_in_loop()
        live = pages()
        chosen = link.words(DS, 0x3202, 1)[0]
        state = option_state()
        link.release()
        expected = rebuilt(main_item, sub, chosen, state)
        counts = {page: differ(live[page], expected) for page in live}
        print(f"{name}, item {chosen}: bytes that differ  A000 {counts['A000']}  A200 {counts['A200']}  {where(live['A000'], expected) if max(counts.values()) else ''}")
        failures.append(max(counts.values()))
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
    failures.clear()
    go_to(2)
    for selected in (2, 3, 4, 5, 6, 7, 8, 2):
        time.sleep(1.8)
        stop_in_loop()
        live = pages()
        selected = link.words(DS, 0x3202, 1)[0]
        link.release()
        expected = rebuilt(selected)
        counts = {page: differ(live[page], expected) for page in live}
        print(f"selected {selected}: bytes that differ  A000 {counts['A000']}  A200 {counts['A200']}  {where(live['A000'], expected) if max(counts.values()) else ''}")
        worst = max(worst, max(counts.values()))
        key("Down")
    for name, sub, main_item in (("race", RACE, 4), ("teams", TEAMS, 5), ("file", FILE, 6), ("setup", SETUP, 7)):
        submenu(name, sub, main_item, range(sub["count"]))
    worst = max(worst, question())
    link.release()
    worst = max([worst] + failures)
    sys.exit(0 if worst == 0 else 1)


if __name__ == "__main__":
    main()
