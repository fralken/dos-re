"""The status bar of the cockpit view (the 24 rows at the top of the screen): 4E4C, which prints the title of the
session (PRACTICE, QUALIFY, RACE) and, for the view of the car, the routine of the game that prints the lap
information (511D: three branches by the session, `9560`).

The original paints it only when something changes (5A8E and the flag 95C5) and copies the rows from one page to
the other; this paints all of it every time, which gives the same picture.
"""
from indy500.drivers.text import Text
from indy500.core import messages as e
from indy500.render3d import gauges
from indy500.core.fixed_math import WORD
from indy500.field.cars import FLAGS, LAP_GAP, LAPS_LEFT, LINE_CLOCK, LINE_TIME

# variables of the data segment used here
FLAG_SHOWN = 0x15DE                   # byte: the state of the flags last shown
FLASH_PHASES, FLASH_FRAMES = 0x18EA, 0x18EC   # the flashing of the flag: phases left (9), frames left in the phase (5)
GAP_POSITION = 0x18C6                 # a text that only moves to where the gap is printed
GAP_LAPS_TEXT, GAP_TIME_TEXT = 0x18A4, 0x18AD    # " -0:00.0" after a gap in laps, "-0:00.0" alone; minutes_text writes the digits
GAP_LAPS_SIGN, GAP_LAPS_DIGITS = GAP_LAPS_TEXT + 1, GAP_LAPS_TEXT + 2
GAP_TIME_SIGN, GAP_TIME_DIGITS = GAP_TIME_TEXT, GAP_TIME_TEXT + 1
LAPS_DOWN_TEXT, LEAD_LAP_TEXT, FLAGGED_TEXT = 0x18DA, 0x18CA, 0x1AD8     # "    DOWN", "LEAD LAP", "FLAGGED"
FLAG_STATE = 0x985A
GAP_AHEAD = 0x9A48
GAP_BEHIND = 0x9A4A
GAP_AHEAD_LAPS = 0x9A4C
GAP_BEHIND_LAPS = 0x9A4D
RACE_PLACE = 0x9A52

SESSION, VIEW = 0x9560, 0x9578
PLAYER = 0x9A5A
TITLES = 0x1682                       # the three lists of the title, a word each
PRACTICE_LAP_INFO, QUALIFYING_LAP_INFO, RACE_LAP_INFO, RACE_FLAGGED = 0x18EE, 0x1972, 0x19F8, 0x1A64
TIME_MASK, SPEED_MASK, COUNT_MASK = 0x1760, 0x1760, 0x1776
PLACE_MASK, AVERAGE_MASK = 0x1748, 0x1767           # the masks of text.number are read backwards: "*#" and "**#.##"
LAPS_MINUS_ONE, LAPS_MINUS_TWO, LAPS_PLUS_ONE, LAPS_PLUS_TWO, LAPS_THREE = 0x179E, 0x17A2, 0x17A6, 0x17AA, 0x17AE   # "-#", "-##", "+#", "+##", "###"
LONGEST_GAP = 1799                    # tenths of a second: 2:59.9
SPEED_NUMERATOR = 9000000             # the average speed is this over the tenths of a second of a lap
CURRENT, BEST, LAST, AVERAGE = 0x95B0, 0x95B5, 0x95BA, 0x95BF
LAST_SPEED, BEST_SPEED, AVERAGE_SPEED, LAPS = 0x95A0, 0x95A2, 0x95A4, 0x959C
CARS = 0xA518
FLAGGED_TIME, MILES_PER_HOUR_TEXT = 0x1AD0, 0x1B26


def clear(ega, page=0):
    """The 24 rows of the bar are black before the text."""
    for plane in ega.planes:
        plane[page:page + 24 * 40] = bytes(24 * 40)


def draw_title(ega, m, code, page=0):
    """The first part of 4E4C: PRACTICE, QUALIFY or RACE."""
    Text(ega, m, code, page).run(m[TITLES + 2 * m[SESSION]])


def draw(ega, m, code, page=0):
    text = Text(ega, m, code, page)
    session = m[SESSION]
    draw_title(ega, m, code, page)
    if m[VIEW] != 0:
        return
    if session == 0:
        practice(text, m)
    elif session == 1:
        qualifying(text, m)
    else:
        race(text, m)
    update(text, m, session)


def update(text, m, session):
    """5A8E, the part that is printed at every frame: the time of the lap in practice and qualifying, the position
    in the race (unless the car is flagged)."""
    text.colour(0xF)
    if session != 2:
        text.time(0x14, 2, CURRENT)
    elif not m.data[PLAYER + FLAGS] & 1:
        text.number(0x26, 2, PLACE_MASK, m[RACE_PLACE])


def practice(text, m):
    """511D: the lap information of practice: the last and the best lap (time and speed) and the laps."""
    text.run(PRACTICE_LAP_INFO)
    text.colour(0xF)
    text.time(0x14, 1, LAST)
    text.time(0x14, 0, BEST)
    text.number(0x1E, 1, SPEED_MASK, m[LAST_SPEED])
    text.number(0x1E, 0, SPEED_MASK, m[BEST_SPEED])
    text.number(0x24, 2, COUNT_MASK, m[LAPS])


def qualifying(text, m):
    """517A: the lap information of qualifying: the average and the last lap (time and speed) and the laps."""
    text.run(QUALIFYING_LAP_INFO)
    text.colour(0xF)
    text.time(0x14, 0, AVERAGE)
    text.number(0x1E, 0, SPEED_MASK, m[AVERAGE_SPEED])
    text.time(0x14, 1, LAST)
    text.number(0x1E, 1, SPEED_MASK, m[LAST_SPEED])
    text.number(0x24, 2, COUNT_MASK, m[LAPS])


def laps_mask(laps, plus):
    """The mask of a gap in laps: the sign and one or two digits, or three digits and no sign."""
    if laps > 99:
        return LAPS_THREE
    if plus:
        return LAPS_PLUS_TWO if laps > 9 else LAPS_PLUS_ONE
    return LAPS_MINUS_TWO if laps > 9 else LAPS_MINUS_ONE


def minutes_text(m, value, address):
    """5588: the time in tenths of a second (at most 1799) as m:ss.t at `address` + 0, 2, 3, 5."""
    value = min(value, LONGEST_GAP)
    m.data[address + 5] = ord("0") + value % 10
    value //= 10
    m.data[address + 3] = ord("0") + value % 10
    value //= 10
    m.data[address + 2] = ord("0") + value % 6
    value //= 6
    m.data[address] = (value + ord("0")) & 0xFF


def average(text, m, column, row, car=PLAYER):
    """5550: the average speed of a car (the player's, or the leader in the standings) from its time at the line (`[car + 1Ch]`, 32 bits) and its laps."""
    low, high = m[car + LINE_TIME], m[car + LINE_CLOCK]
    remaining = (m.data[CARS] - m.data[car + LAPS_LEFT] - 1) & 0xFF
    value = 0
    if 0 < remaining < 0x100 and remaining > high:
        quotient = ((high << 16 | low) // remaining) & WORD
        if quotient:
            value = (SPEED_NUMERATOR // quotient) & WORD
    text.number(column, row, AVERAGE_MASK, value)
    text.run(MILES_PER_HOUR_TEXT)


def gap(text, m):
    """5326-53D6: the gap to the car ahead or behind (`9A48`-`9A4D`)."""
    behind = m.data[GAP_BEHIND_LAPS]
    if behind or m[GAP_BEHIND]:
        count = behind
        if count:
            text.number(0x13, 2, laps_mask(count, plus=True), count)
            minutes_text(m, m[GAP_BEHIND], GAP_LAPS_DIGITS)
            m.data[GAP_LAPS_SIGN] = ord("+")                    # behind: shown with a plus, then the minus again
            text.run(GAP_LAPS_TEXT)
            m.data[GAP_LAPS_SIGN] = ord("-")
        else:
            minutes_text(m, m[GAP_BEHIND], GAP_TIME_DIGITS)
            m.data[GAP_TIME_SIGN] = ord("+")
            text.run(GAP_TIME_TEXT)
            m.data[GAP_TIME_SIGN] = ord("-")
        return
    ahead = m.data[GAP_AHEAD_LAPS]
    if ahead:
        text.number(0x13, 2, laps_mask(ahead, plus=False), ahead)
        minutes_text(m, m[GAP_AHEAD], GAP_LAPS_DIGITS)
        text.run(GAP_LAPS_TEXT)
    else:
        minutes_text(m, m[GAP_AHEAD], GAP_TIME_DIGITS)
        text.run(GAP_TIME_TEXT)


def lead(text, m):
    """530A: the gap to the car ahead, after its label."""
    text.run(GAP_POSITION)
    gap(text, m)


def race(text, m):
    """51D7-5301: the race information: once flagged, the place and the time of the race (minutes, seconds, tenths) with the average speed,
    otherwise the last lap; then the cars, the laps done, the laps behind the leader and the gap."""
    if m.data[PLAYER + FLAGS] & 1:
        text.run(RACE_FLAGGED)
        text.number(0x26, 2, PLACE_MASK, m[RACE_PLACE])
        text.move(0x14, 1)
        text.colour(0xF)
        if m.data[PLAYER + LAPS_LEFT] == 0 and m[PLAYER + LINE_CLOCK] < 10:
            seconds = ((m[PLAYER + LINE_CLOCK] << 16) | m[PLAYER + LINE_TIME]) // 10
            digits = FLAGGED_TIME
            m.data[digits + 6] = ord("0") + seconds % 10
            seconds //= 10
            m.data[digits + 5] = ord("0") + seconds % 6
            seconds //= 6
            m.data[digits + 3] = ord("0") + seconds % 10
            seconds //= 10
            m.data[digits + 2] = ord("0") + seconds % 6
            seconds //= 6
            m.data[digits] = ord("0") + seconds % 10
            text.run(digits)
            average(text, m, 0x1D, 1)
        else:
            text.run(FLAGGED_TEXT)
        text.colour(0xF)
    else:
        text.run(RACE_LAP_INFO)
        text.colour(0xF)
        text.time(0x14, 1, LAST)
        text.number(0x1E, 1, SPEED_MASK, m[LAST_SPEED])
    text.number(0x19, 0, COUNT_MASK, (m.data[CARS] - 1) & WORD)
    text.number(0x12, 0, COUNT_MASK, (m.data[CARS] - m.data[PLAYER + LAPS_LEFT]) & WORD)
    if m.data[PLAYER + LAP_GAP]:
        text.run(LAPS_DOWN_TEXT)
        text.number(0x20, 0, COUNT_MASK, m.data[PLAYER + LAP_GAP])
    else:
        text.run(LEAD_LAP_TEXT)
    lead(text, m)


BLANK_FLAG = 0x21E3                      # the list that blanks the three cells of the flag
FLAG_COUNTERS = (FLAG_SHOWN, FLASH_PHASES, FLASH_FRAMES)


def flag_state(m, shown):
    """4E8B-4F1A: what the flag of the bar shows now, from the flags of the lap (`985Ah`): the state 0-5 of its picture, or
    'blank' for the dark phase of the flashing that bit 4 starts (nine phases of five frames); `shown` if nothing changes."""
    state = m.data[FLAG_STATE]
    m.data[FLAG_STATE] &= 0xEF
    if m[FLASH_PHASES] == 0 and state == m.data[FLAG_SHOWN]:
        return shown
    m.data[FLAG_SHOWN] = state
    if state & 0x10:
        m[FLASH_FRAMES], m[FLASH_PHASES] = 5, 9
    if state & 2:
        picture = 5 if state & 8 else 4 if state & 4 else 1
    else:
        picture = 3 if state & 8 else 2 if state & 4 else 0
    if m[FLASH_PHASES] != 0:
        m[FLASH_FRAMES] = m[FLASH_FRAMES] - 1
        if m[FLASH_FRAMES] != 0:
            return shown
        m[FLASH_PHASES] = m[FLASH_PHASES] - 1
        m[FLASH_FRAMES] = 5
        if m[FLASH_PHASES] & 1:
            return "blank"
    return picture


def draw_flag(ega, m, code, shown, page=0):
    if shown == "blank":
        Text(ega, m, code, page).run(BLANK_FLAG)
    elif shown is not None:
        gauges.draw_flag(ega, shown, page)


def messages(ega, m, code, page=0):
    """4F84-5049, at the end of a frame (A046) and in the key loop of the menus (B4CB): the message of an event over the status bar."""
    address = message_text(m)
    if address is not None:
        Text(ega, m, code, page).run(address)


def message_text(m):
    """4F84-5049 without the printing: the text to print now, or None. The timer of the message shown is counted down by the ticks since the last
    call; the urgent messages (04h-14h) come first, then PAUSED while the game is paused (`986D` bit 0; it blinks: blank when bit 5 of the ticks
    is clear), then the others (18h-28h), which stay until their time is over. When a message is over, or the pause, the blank text is printed twice
    (once for each page)."""
    current = m[e.CURRENT]
    if current:
        elapsed = abs((m[e.TICKS] - m[e.LAST_TICKS] + 0x8000 & WORD) - 0x8000)      # cwd, xor, sub: the absolute value of the difference
        timer = (m[e.TABLE + current] - elapsed) & WORD
        m[e.TABLE + current] = timer
        if timer & 0x8000:
            m[e.TABLE + current] = m[e.CURRENT] = 0
            m[e.BLANKS] = 2
    for event in range(e.URGENT_FIRST, e.URGENT_END, 4):
        if m[e.TABLE + event]:
            return _shown(m, event)
    state = m.data[e.MENU_STATE]
    if state & (e.PAUSED | e.PAUSE_ENDED):
        if not state & e.PAUSE_ENDED:
            m[e.CURRENT], m[e.BLANKS] = 0, 0
            return _shown(m, None)
        m[e.CURRENT], m[e.BLANKS] = 0, 2
        m.data[e.MENU_STATE] = state & ~e.PAUSE_ENDED & 0xFF
    if m[e.CURRENT]:
        return _shown(m, None)
    for event in range(e.URGENT_END, e.OTHERS_END, 4):
        if m[e.TABLE + event]:
            return _shown(m, event)
    if m[e.BLANKS]:
        m[e.BLANKS] -= 1
        return e.BLANK_TEXT
    return None


def _shown(m, event):
    """500B-5037: the event becomes the one shown (None: the one in `167C` stays) and its text is the one to print; PAUSED is blank half of the time."""
    if event is not None:
        m[e.CURRENT], m[e.BLANKS] = event, 0
    address = m[e.TABLE + m[e.CURRENT] + e.TEXT]
    if address == e.PAUSED_TEXT and not m[e.TICKS] & 0x20:
        address = e.BLANK_TEXT
    m[e.LAST_TICKS] = m[e.TICKS]
    return address
