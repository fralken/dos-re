"""The status bar of the cockpit view (the 24 rows at the top of the screen): 4E4C, which prints the title of the
session (PRACTICE, QUALIFY, RACE) and, for the view of the car, the routine of the game that prints the lap
information (511D: three branches by the session, `9560`).

The original paints it only when something changes (5A8E and the flag 95C5) and copies the rows from one page to
the other; this paints all of it every time, which gives the same picture.
"""
from indy500.drivers.text import Text
from indy500.render3d import gauges
from indy500.core.fixed_math import WORD

# variables of the data segment used here (the names that start with VAR_ are variables whose role is not studied)
VAR_15DE = 0x15DE
VAR_18A5 = 0x18A5
VAR_18AD = 0x18AD
VAR_18EA = 0x18EA
VAR_18EC = 0x18EC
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
    elif not m.data[PLAYER + 0x18] & 1:
        text.number(0x26, 2, 0x1748, m[RACE_PLACE])


def practice(text, m):
    """511D."""
    text.run(PRACTICE_LAP_INFO)
    text.colour(0xF)
    text.time(0x14, 1, LAST)
    text.time(0x14, 0, BEST)
    text.number(0x1E, 1, SPEED_MASK, m[LAST_SPEED])
    text.number(0x1E, 0, SPEED_MASK, m[BEST_SPEED])
    text.number(0x24, 2, COUNT_MASK, m[LAPS])


def qualifying(text, m):
    """517A."""
    text.run(QUALIFYING_LAP_INFO)
    text.colour(0xF)
    text.time(0x14, 0, AVERAGE)
    text.number(0x1E, 0, SPEED_MASK, m[AVERAGE_SPEED])
    text.time(0x14, 1, LAST)
    text.number(0x1E, 1, SPEED_MASK, m[LAST_SPEED])
    text.number(0x24, 2, COUNT_MASK, m[LAPS])


def minutes_text(m, value, address):
    """5588: the time in tenths of a second (at most 1799) as m:ss.t at `address` + 0, 2, 3, 5."""
    value = min(value, 0x707)
    m.data[address + 5] = 0x30 + value % 10
    value //= 10
    m.data[address + 3] = 0x30 + value % 10
    value //= 10
    m.data[address + 2] = 0x30 + value % 6
    value //= 6
    m.data[address] = (value + 0x30) & 0xFF


def average(text, m, column, row, car=PLAYER):
    """5550: the average speed of a car (the player's, or the leader in the standings) from its time (`[car + 1Ch]`) and its laps."""
    low, high = m[car + 0x1C], m[car + 0x1E]
    remaining = (m.data[CARS] - m.data[car + 4] - 1) & 0xFF
    value = 0
    if 0 < remaining < 0x100 and remaining > high:
        quotient = ((high << 16 | low) // remaining) & WORD
        if quotient:
            value = ((0x89 << 16 | 0x5440) // quotient) & WORD
    text.number(column, row, 0x1767, value)
    text.run(MILES_PER_HOUR_TEXT)


def gap(text, m):
    """5326-53D6: the gap to the car ahead or behind (`9A48`-`9A4D`)."""
    behind = m.data[GAP_BEHIND_LAPS]
    if behind or m[GAP_BEHIND]:
        count = behind
        if count:
            mask = 0x17AE if count > 0x63 else 0x17AA if count > 9 else 0x17A6
            text.number(0x13, 2, mask, count)
            minutes_text(m, m[GAP_BEHIND], 0x18A6)
            m.data[VAR_18A5] = 0x2B
            text.run(0x18A4)
            m.data[VAR_18A5] = 0x2D
        else:
            minutes_text(m, m[GAP_BEHIND], 0x18AE)
            m.data[VAR_18AD] = 0x2B
            text.run(0x18AD)
            m.data[VAR_18AD] = 0x2D
        return
    ahead = m.data[GAP_AHEAD_LAPS]
    if ahead:
        mask = 0x17AE if ahead > 0x63 else 0x17A2 if ahead > 9 else 0x179E
        text.number(0x13, 2, mask, ahead)
        minutes_text(m, m[GAP_AHEAD], 0x18A6)
        text.run(0x18A4)
    else:
        minutes_text(m, m[GAP_AHEAD], 0x18AE)
        text.run(0x18AD)


def lead(text, m):
    """530A."""
    text.run(0x18C6)
    gap(text, m)


def race(text, m):
    """51D7-5301."""
    if m.data[PLAYER + 0x18] & 1:
        text.run(RACE_FLAGGED)
        text.number(0x26, 2, 0x1748, m[RACE_PLACE])
        text.move(0x14, 1)
        text.colour(0xF)
        if m.data[PLAYER + 4] == 0 and m[PLAYER + 0x1E] < 10:
            seconds = ((m[PLAYER + 0x1E] << 16) | m[PLAYER + 0x1C]) // 10
            digits = FLAGGED_TIME
            m.data[digits + 6] = 0x30 + seconds % 10
            seconds //= 10
            m.data[digits + 5] = 0x30 + seconds % 6
            seconds //= 6
            m.data[digits + 3] = 0x30 + seconds % 10
            seconds //= 10
            m.data[digits + 2] = 0x30 + seconds % 6
            seconds //= 6
            m.data[digits] = 0x30 + seconds % 10
            text.run(digits)
            average(text, m, 0x1D, 1)
        else:
            text.run(0x1AD8)
        text.colour(0xF)
    else:
        text.run(RACE_LAP_INFO)
        text.colour(0xF)
        text.time(0x14, 1, LAST)
        text.number(0x1E, 1, SPEED_MASK, m[LAST_SPEED])
    text.number(0x19, 0, COUNT_MASK, (m.data[CARS] - 1) & WORD)
    text.number(0x12, 0, COUNT_MASK, (m.data[CARS] - m.data[PLAYER + 4]) & WORD)
    if m.data[PLAYER + 0x42]:
        text.run(0x18DA)
        text.number(0x20, 0, COUNT_MASK, m.data[PLAYER + 0x42])
    else:
        text.run(0x18CA)
    lead(text, m)


BLANK_FLAG = 0x21E3                      # the list that blanks the three cells of the flag
FLAG_COUNTERS = (0x15DE, 0x18EA, 0x18EC)


def flag_state(m, shown):
    """4E8B-4F1A: what the flag of the bar shows now, from the flags of the lap (`985Ah`): the state 0-5 of its picture, or
    'blank' for the dark phase of the flashing that bit 4 starts (nine phases of five frames); `shown` if nothing changes."""
    state = m.data[FLAG_STATE]
    m.data[FLAG_STATE] &= 0xEF
    if m[VAR_18EA] == 0 and state == m.data[VAR_15DE]:
        return shown
    m.data[VAR_15DE] = state
    if state & 0x10:
        m[VAR_18EC], m[VAR_18EA] = 5, 9
    if state & 2:
        picture = 5 if state & 8 else 4 if state & 4 else 1
    else:
        picture = 3 if state & 8 else 2 if state & 4 else 0
    if m[VAR_18EA] != 0:
        m[VAR_18EC] = (m[VAR_18EC] - 1) & WORD
        if m[VAR_18EC] != 0:
            return shown
        m[VAR_18EA] = (m[VAR_18EA] - 1) & WORD
        m[VAR_18EC] = 5
        if m[VAR_18EA] & 1:
            return "blank"
    return picture


def draw_flag(ega, m, code, shown, page=0):
    if shown == "blank":
        Text(ega, m, code, page).run(BLANK_FLAG)
    elif shown is not None:
        gauges.draw_flag(ega, shown, page)
