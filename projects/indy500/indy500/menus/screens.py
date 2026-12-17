"""The menus of the game: the description of each (the arguments of `Menu.show`) and what some of their functions do before or instead of drawing.

The strings and the attributes are in the data segment of the game; the boxes and the numbers of items are constants of the original's code
(0B287 the main menu, 0B6FF Race, 0B859 Teams, 0B7B5 File, 0B8BE Setup, 0B99D Quit)."""
from indy500.drivers import gfx
from indy500.menus.menu import SELECTED, TITLE

MAIN = dict(title=0x3228, box=(4, 4, 35, 21), count=9, strings=0x3247, attributes=0x323E)
RACE = dict(title=0x32D0, box=(9, 6, 30, 20), count=4, strings=0x32E7, attributes=0x32E3)
TEAMS = dict(title=0x343A, box=(10, 6, 29, 17), count=3, strings=0x3450, attributes=0x344D)
FILE = dict(title=0x336F, box=(8, 6, 31, 19), count=8, strings=0x3394, attributes=0x338C)
SETUP = dict(title=0x348C, box=(9, 6, 30, 20), count=7, strings=0x34CC, attributes=0x34C5)

# Setup: the colour byte of the marker printed after each option (0 black, so not seen, or 0Fh): three for the sound, four for the detail of the graphics
SOUND_MARKS = (0x34E9, 0x34FD, 0x3510)                  # sound on, engine off, sound off
DETAIL_MARKS = (0x3525, 0x3539, 0x3550, 0x3565)         # auto detect, low, medium, high
MARKED = 0x0F


def setup(menu, sound, detail):
    """0B8BE up to the drawing: the marks of the options in force (`sound` 0 on, 1 engine off, 2 off, as C360 gives it; `detail` 0 automatic, else 1 to 3, as
    1036 gives it) and the selection on the sound in force. The menu is then drawn with `draw_frame` and `draw_items`."""
    m = menu.m
    menu.show(selected=sound, **SETUP)
    for number, address in enumerate(SOUND_MARKS):
        m.data[address] = MARKED if number == sound else 0
    for number, address in enumerate(DETAIL_MARKS):
        m.data[address] = MARKED if number == detail else 0


def sound_key(m, option):
    """B529-B574, in the key loop of the menus after Ctrl+S (C368) has changed the option of the sound (`option` as C360 gives it): if the Setup menu is
    open, its mark and its selection go to the option in force (anything above 1 is off). True if so: the items are then drawn again (B475)."""
    if m[TITLE] != SETUP["title"]:
        return False
    item = min(option, len(SOUND_MARKS) - 1)
    for number, address in enumerate(SOUND_MARKS):
        m.data[address] = MARKED if number == item else 0
    m[SELECTED] = item
    return True


# Quit: the question, a box of its own (pen coordinates) over the menu
QUIT_BLANK, QUIT_QUESTION = 0x374A, 0x37A6              # two lists of commands: the blank lines and the question
QUIT_LEFT, QUIT_RIGHT, QUIT_TOP, QUIT_BOTTOM = 48, 272, 36, 64
YES, NO = 0x15, 0x31                                    # the scan codes of Y and N


def quit_question(menu):
    """0B99D up to the keys: the box and "QUIT TO DOS? (Y OR N)" in yellow, with the two white outlines. Y leaves the game, N goes back."""
    m, ega, text = menu.m, menu.ega, menu.text
    text.colour(0x0E)
    text.run(QUIT_BLANK)
    text.run(QUIT_QUESTION)
    text.colour(0x0F)
    left, right, top, bottom = QUIT_LEFT, QUIT_RIGHT, QUIT_TOP, QUIT_BOTTOM
    for _ in range(2):
        gfx.move_to(m, bottom, left)
        for y, x in ((top, left), (top, right), (bottom, right), (bottom, left)):
            gfx.line_to(ega, m, y, x)
        left, right, top, bottom = left + 1, right - 1, top + 1, bottom - 1


# The message box (0C0ED): a text, two white outlines and a wait for Enter; used for "NEW TEAM READY..." after a team is chosen (0BE26)
MESSAGE_BLANK, MESSAGE_PROMPT, TEAM_READY = 0x363E, 0x372B, 0x38FD     # two lists of commands and the text
MESSAGE_LEFT, MESSAGE_TOP, MESSAGE_RIGHT, MESSAGE_BOTTOM = 45, 40, 275, 104     # pen coordinates (the EGA mode)


def message_box(menu, message):
    """0C0ED up to the wait: the blank box and the prompt in yellow, the two white outlines, then `message` (the address of its text). The original then flips the
    pages and waits for Enter (the scan code 1Ch)."""
    m, ega, text = menu.m, menu.ega, menu.text
    text.colour(0x0E)
    text.run(MESSAGE_BLANK)
    text.run(MESSAGE_PROMPT)
    text.colour(0x0F)
    left, right, top, bottom = MESSAGE_LEFT, MESSAGE_RIGHT, MESSAGE_TOP, MESSAGE_BOTTOM
    for _ in range(2):
        gfx.move_to(m, bottom, left)
        for y, x in ((top, left), (top, right), (bottom, right), (bottom, left)):
            gfx.line_to(ega, m, y, x)
        left, right, top, bottom = left + 1, right - 1, top + 1, bottom - 1
    text.run(message)

# the texts of the File menu (0BAE6, 0BB93): the file could not be opened, read or written; the settings were loaded or saved
OPEN_ERROR, READ_ERROR, WRITE_ERROR, SETTINGS_LOADED, SETTINGS_SAVED = 0x37DF, 0x37FC, 0x3823, 0x38A3, 0x38B8
# the same for the instant replay file (0BBEA, 0BD1F)
REPLAY_OPEN_ERROR, REPLAY_READ_ERROR, REPLAY_WRITE_ERROR, REPLAY_LOADED, REPLAY_SAVED = 0x3848, 0x3863, 0x3883, 0x38CD, 0x38E5
