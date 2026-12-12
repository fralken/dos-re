"""The opening of the game: the title picture and the credits (0A39 and the routine that sets them up, 09DB-0A38).

The picture is four bands of INDY.1 painted with palette 0; then a small script shows the credit screens: the words at
`SCRIPT` of the data segment are the addresses of records of text, one every `DELAY` timer ticks (60 a second). Status: `hypothesized`
until compared (see `tests/test_opening.py`)."""
from indy500.core import archive
from indy500.drivers import gfx
from indy500.drivers.text import Text
from indy500.core.fixed_math import WORD

DELAY, DEADLINE, POINTER, FLAG = 0x38C, 0x38E, 0x390, 0x392     # data segment: ticks a screen stays, when the next is due, the script, set when it is over
SCRIPT, END, LAST_RECORD, TICKS = 0x393, 0x3A9, 0x3A7, 0x9865        # the first word, the pointer when the script is over, the last word, the tick counter
CAPTION = 0x3AF                                                # the cursor (row 20, column 5) and the colour (14) set before a record


def start(m, ega, indy1):
    """09DB-0A38: paint the four bands of the title picture (the items 6 to 9 of INDY.1, `indy1` the file's bytes) on the page at 0, and set the
    deadline of the first screen to the present time. The palette (entry 85h with AX = 0) is chosen by the caller (`palette_registers`)."""
    gfx.initialise(ega)                         # the state that the driver's start-up left in the graphics controller
    for number, item in enumerate(gfx.ITEMS):
        gfx.draw_picture(ega, archive.item(indy1, item)[:gfx.ITEM_SIZE], number)
    m[DEADLINE] = m[TICKS]
    m[POINTER] = SCRIPT
    m[DELAY] = 240
    m.data[FLAG] = 0


def show(m, ega, code, record):
    """0B56 in the EGA modes: the commands of the caption, then those of the record, both through 5FDE. (For the CGA modes, 8 and 6, the same
    with entry 67h and another caption: not rebuilt.)"""
    text = Text(ega, m, code)
    text.run(CAPTION)
    text.run(record)


def step(m, ega, code, key_pressed=False):
    """0A39: one call from the loop. A key makes the script end with its last record; when the tick counter has reached the deadline the next record
    is shown and the deadline moves `DELAY` ticks on. Return True when the script is over (the pointer is at `END`)."""
    if m.data[FLAG] & 1:
        return True
    if key_pressed:
        m[DEADLINE], m[POINTER] = 0, LAST_RECORD
        m.data[FLAG] = 1
    if m[TICKS] >= m[DEADLINE]:
        record = m[m[POINTER]]
        if record:
            m[POINTER] += 2
            show(m, ega, code, record)
            m[DEADLINE] = (m[TICKS] + m[DELAY]) & WORD
    return m[POINTER] == END
