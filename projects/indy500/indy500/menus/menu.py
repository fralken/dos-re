"""The menu engine of the game (0B355 the frame, 0B475 the items, 0B4CB the keys): a menu is a few words of the data segment and a table of strings.

The words (`MENU_*`): the title record, the box (left column and top row, right column and bottom row, in text cells), the number of items, the
table of the strings of the items, the table of their attributes, and the selected item. An attribute is the colour of the item (7 normal, 8 dim); an item
of attribute 8 is not available and the selection skips it. The strings are lists of commands for the text routine (`drivers.text.Text.run`). Status: `hypothesized`
until compared with the running game (`live/live_menu.py`)."""
from indy500.drivers import gfx
from indy500.drivers.text import Text

TITLE, COLUMN, ROW, LAST_COLUMN, LAST_ROW = 0x3206, 0x320C, 0x320E, 0x3210, 0x3212
COUNT, STRINGS, ATTRIBUTES, SELECTED = 0x3204, 0x3208, 0x320A, 0x3202
MAIN_TITLE = 0x3228                       # the title record of the main menu: it also has the emblem
WHITE, UNAVAILABLE, CANCELLED = 0x0F, 8, 0xFFFF
BLANK, END_OF_LINE = 0x20, 0x0D                   # the characters the driver prints: a blank, and the end of the line

# the keys: the scan codes that the original reads in the table of its keyboard handler (cs:4C89 + code)
ESCAPE, ENTER, SPACE, DOWN, TAB, BACKSPACE, UP = 0x01, 0x1C, 0x39, 0x50, 0x0F, 0x0E, 0x48
LEFT_SHIFT, RIGHT_SHIFT = 0x2A, 0x36


class Menu:
    def __init__(self, m, ega, code, page=0):
        self.m, self.ega, self.code, self.page = m, ega, code, page
        self.text = Text(ega, m, code, page)

    def show(self, title, box, count, strings, attributes, selected=0):
        """What the function of a menu does before 0B355: put its description in the data segment (`box` is column, row, last column, last row; `strings` and `attributes` the addresses of the tables)."""
        m = self.m
        m[TITLE] = title
        m[COLUMN], m[ROW], m[LAST_COLUMN], m[LAST_ROW] = box
        m[COUNT], m[STRINGS], m[ATTRIBUTES], m[SELECTED] = count, strings, attributes, selected

    def draw_frame(self):
        """0B355: clear the box with spaces, draw its two white outlines (the second one a pixel inside the first), and print the title (the main menu also
        has its emblem)."""
        m, ega = self.m, self.ega
        self.text.move(m[COLUMN], m[ROW])
        for _ in range(m[LAST_ROW] - m[ROW]):
            for _ in range(m[LAST_COLUMN] - m[COLUMN] + 1):
                self.text.character(BLANK)
            self.text.character(END_OF_LINE)
        self.text.colour(WHITE)
        left, right = m[COLUMN] * 8, m[LAST_COLUMN] * 8 + 7
        top, bottom = m[ROW] * 8 - 24, m[LAST_ROW] * 8 - 24
        for _ in range(2):
            gfx.move_to(m, bottom, left)
            for y, x in ((top, left), (top, right), (bottom, right), (bottom, left)):
                gfx.line_to(ega, m, y, x)
            left, right, top, bottom = left + 1, right - 1, top + 1, bottom - 1
        if m[TITLE] == MAIN_TITLE:
            gfx.draw_emblem(ega, self.page)
        self.text.run(m[TITLE])

    def draw_items(self):
        """0B475: the selection moves on over the items that are not available, then each item is printed in its colour (white if selected)."""
        m = self.m
        selected = m[SELECTED]
        while m.data[m[ATTRIBUTES] + selected] == UNAVAILABLE:
            selected += 1
        m[SELECTED] = selected
        for item in range(m[COUNT]):
            self.text.colour(WHITE if item == selected else m.data[m[ATTRIBUTES] + item])
            self.text.run(m[m[STRINGS] + 2 * item])

    def key(self, code, shift=False):
        """0B4CB for one key press: Escape cancels (the selection becomes FFFFh), Enter chooses; Space, Down and Tab (without shift) move down, Backspace, Up
        and Tab with shift move up, over the items that are not available and round the ends. Return 'cancel', 'choose' or None; the items are drawn again."""
        m = self.m
        if code == ESCAPE:
            m[SELECTED] = CANCELLED
            return "cancel"
        if code == ENTER:
            return "choose"
        if code in (SPACE, DOWN, TAB) and not (code == TAB and shift):
            step = 1
        elif code in (BACKSPACE, UP) or code == TAB and shift:
            step = -1
        else:
            return None
        item, count = m[SELECTED], m[COUNT]
        while True:
            item = (item + step) % count
            if m.data[m[ATTRIBUTES] + item] != UNAVAILABLE:
                break
        m[SELECTED] = item
        self.draw_items()
        return None
