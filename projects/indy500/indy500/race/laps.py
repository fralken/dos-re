"""Rebuilt logic: lap clock, lap counting, pit box and qualifying result
(original 0000:312F-3352, 3761-379D and 7AC4-7B24).

Every step the clock advances and the car is checked for crossing the finish line and for
standing in its pit box. A qualifying attempt is the average of four laps, which places the
player among the 32 other cars. The routines work on game variables in the data segment, so
they are rebuilt as functions on a 64 KB data image. Names are interpretations (see
docs/README.md).

Times are in hundredths of a second, speeds in hundredths of a mile per hour.
"""
from indy500.physics.controls import PIT_BOARD, PIT_FLAGS, REDRAW_MARK
from indy500.core.fixed_math import DWORD, SIGN, WORD, signed
from indy500.race.settings import QUALIFYING, SELECTED, SESSION
from indy500.core.car_state import ALONG_LAP, LATERAL
from indy500.physics.tyres import idiv
from indy500.core.car_state import SPEED

PREVIOUS_ALONG = 0x95D0
FINISH_LINE = 6931
EARLIEST = 1000                # both positions must be past this to count a crossing
LAPS = 0x959C                   # laps counted
CROSSING = 0x959E               # movement across the line, negative going forward
LAP_TIME = 0x95A6               # of the current lap
LONGEST = 17999                # 2:59.99
LAST_SPEED, BEST_SPEED, AVERAGE_SPEED = 0x95A0, 0x95A2, 0x95A4
SPEED_SUM = 0x95A8              # 32 bits: the qualifying lap times so far
SESSION_TIME = 0x95AC           # 32 bits, in tenths of a second
CLOCK_PHASE = 0x95C4            # byte
LAP_STARTED, LAP_FLAG = 0x95C5, 0x95C6                  # bytes
# Texts shown, as digits: minutes, tens, seconds, tenths, hundredths
CURRENT_TEXT, BEST_TEXT, LAST_TEXT, AVERAGE_TEXT = 0x95B0, 0x95B5, 0x95BA, 0x95BF
FLAG_STATE = 0x985A             # byte
PREVIOUS_PIT_FLAGS = 0x9856     # byte
PIT_LATERAL, PIT_START, PIT_END = 75, 6930, 7080
PIT_BOARD_ITEM = 0x17
LAP_INFO, STANDINGS = ("panel", 0x3B), ("panel", 0x3C)
QUALIFYING_LAPS = 4
# Car records: the player, then 32 others
PLAYER, OTHERS, RECORD_SIZE, OTHER_COUNT = 0x9A5A, 0x9A9E, 0x44, 32
SLOWER, FASTER, QUALIFYING_SPEED = 0x3A, 0x3C, 0x3E
FASTEST, PLAYER_PLACE = 0x9A4E, 0x9A54
SLOWEST_SPEED, SPEED_STEP = 19532, 104
SPEED_NUMERATOR = 90000000    # speed = numerator / time


def format_time(m, text, time):
    """3761: write a time as five digits and return the average speed of a lap that long."""
    value = time
    for position, base in ((4, 10), (3, 10), (2, 10), (1, 6)):
        value, digit = value // base, value % base
        m.data[text + position] = digit + ord("0")
    m.data[text] = (value + ord("0")) & 0xFF
    if time <= SPEED_NUMERATOR >> 16:
        raise ZeroDivisionError("divide fault")
    return SPEED_NUMERATOR // time


def clock(m):
    """312F-31B4: advance the lap and session times; 10 hundredths in two steps of three."""
    if m[LAP_TIME] != LONGEST:                  # the last digit only decorates
        digit = (m.data[CURRENT_TEXT + 4] + 7) & 0xFF
        m.data[CURRENT_TEXT + 4] = digit - 10 if digit >= ord(":") else digit
    phase = (m.data[CLOCK_PHASE] - 10) & 0xFF
    m.data[CLOCK_PHASE] = phase
    if not phase & 0x80:
        return
    m.data[CLOCK_PHASE] = (phase + 15) & 0xFF
    m.add(LAP_TIME, 10)
    total = (m[SESSION_TIME] | m[SESSION_TIME + 2] << 16) + 1
    m[SESSION_TIME], m[SESSION_TIME + 2] = total, total >> 16
    for position, end in ((3, ord(":")), (2, ord(":")), (1, ord("6")), (0, ord("3"))):
        m.data[CURRENT_TEXT + position] = (m.data[CURRENT_TEXT + position] + 1) & 0xFF
        if m.data[CURRENT_TEXT + position] != end:
            return
        m.data[CURRENT_TEXT + position] = ord("0")
    m.data[CURRENT_TEXT:CURRENT_TEXT + 5] = b"25999"
    m[LAP_TIME] = LONGEST


def new_current_lap(m):
    m.data[LAP_FLAG] = 0xFF
    m.data[CURRENT_TEXT:CURRENT_TEXT + 4] = b"0000"


def qualifying_result(m, speed):
    """7AC4: sort the player's speed among the fixed speeds of the other cars."""
    previous = 0
    for number in range(OTHER_COUNT):
        car = OTHERS + RECORD_SIZE * number
        m[car + SLOWER] = previous
        m[car + QUALIFYING_SPEED] = SLOWEST_SPEED + SPEED_STEP * number
        if previous:
            m[previous + FASTER] = car
        previous = car
    m[previous + FASTER] = 0
    m[FASTEST] = previous
    m[PLAYER + QUALIFYING_SPEED] = speed
    place, slower, car = OTHER_COUNT + 1, 0, OTHERS
    while car and speed >= m[car + QUALIFYING_SPEED]:
        place, slower, car = place - 1, car, m[car + FASTER]
    if car:
        m[car + SLOWER] = PLAYER
    else:
        m[FASTEST] = PLAYER
    m[PLAYER + SLOWER], m[PLAYER + FASTER] = slower, car
    if slower:
        m[slower + FASTER] = PLAYER
    m[PLAYER_PLACE] = place


def keep_qualifying(old, new):
    """What the game keeps of a qualifying result from one session to the next (its data segment is not made again, and the
    start of a session (7CED) leaves these words): the grid place, the fastest car and the list of the qualifying speeds
    (from the fastest down by SLOWER, which the grid of a race follows)."""
    new[FASTEST], new[PLAYER_PLACE] = old[FASTEST], old[PLAYER_PLACE]
    for car in (PLAYER, *(OTHERS + RECORD_SIZE * number for number in range(OTHER_COUNT))):
        for field in (SLOWER, FASTER, QUALIFYING_SPEED):
            new[car + field] = old[car + field]


def crossed_line(m):
    """31BA-31DD: whether this step moved the car across the finish line, either way."""
    before, now = m[PREVIOUS_ALONG], m[ALONG_LAP]
    if before < EARLIEST or now < EARLIEST:
        return False
    return bool((before - FINISH_LINE ^ now - FINISH_LINE) & SIGN)


def count_lap(m):
    """31B5-32CB: time the lap when the car crosses the line going forward twice in a row.

    Return the calls of 3B89 that open a panel.
    """
    m.data[LAP_FLAG] = 0
    if not crossed_line(m):
        return []
    forward = m[PREVIOUS_ALONG] < m[ALONG_LAP]
    movement = (m[PREVIOUS_ALONG] - m[ALONG_LAP]) & WORD
    earlier, m[CROSSING] = m[CROSSING], movement
    if not (forward and earlier & SIGN):      # the lap does not count: start timing
        m[LAP_TIME] = 0
        new_current_lap(m)
        return []
    m.data[LAP_STARTED] = 0xFF
    beyond = signed(-(m[ALONG_LAP] - FINISH_LINE))
    fraction = idiv(7 * beyond, m[CROSSING])    # time past the line
    if m[LAP_TIME] != LONGEST:
        m[LAP_TIME] = max(m[LAP_TIME] - fraction, 0)
    time, m[LAP_TIME] = m[LAP_TIME], fraction
    m.add(LAPS, 1)
    calls = []
    if m[SESSION] == QUALIFYING and (m[LAPS] - 1) & WORD:
        total = ((m[SPEED_SUM] | m[SPEED_SUM + 2] << 16) + time) & DWORD
        m[SPEED_SUM], m[SPEED_SUM + 2] = total, total >> 16
        count = (m[LAPS] - 1) & WORD
        if total >> 16 >= count:
            raise ZeroDivisionError("divide fault")
        average = format_time(m, AVERAGE_TEXT, total // count)
        m[AVERAGE_SPEED] = average
        if m[LAPS] == 2:
            m.data[FLAG_STATE] = 1
        if m[LAPS] == QUALIFYING_LAPS:
            m.data[FLAG_STATE] = 0x15
        panel = LAP_INFO
        if m[LAPS] >= QUALIFYING_LAPS + 1:
            qualifying_result(m, average)
            m.data[FLAG_STATE] = 0x19
            panel = STANDINGS
            m[SPEED_SUM] = m[SPEED_SUM + 2] = 0
            m[LAPS] = 1
        calls.append(panel)
        m.data[REDRAW_MARK] = 0xFF
    speed = format_time(m, LAST_TEXT, time)
    m[LAST_SPEED] = speed
    if speed >= m[BEST_SPEED]:
        m[BEST_SPEED] = speed
        m.data[BEST_TEXT:BEST_TEXT + 5] = m.data[LAST_TEXT:LAST_TEXT + 5]
    new_current_lap(m)
    return calls


def pit_box(m):
    """32CC-3320: a car standing in its box starts counting laps again."""
    m.data[PIT_FLAGS] = 0
    if not (m[LATERAL] < PIT_LATERAL and PIT_START < m[ALONG_LAP] < PIT_END
            and not m[SPEED]):
        return
    m.data[PIT_FLAGS] = 0xFF
    m[LAPS] = 0
    if m[SESSION] == QUALIFYING:                # the attempt is lost
        m.data[AVERAGE_TEXT:AVERAGE_TEXT + 5] = b"00000"
        m[AVERAGE_SPEED] = m[SPEED_SUM] = m[SPEED_SUM + 2] = 0
        m.data[FLAG_STATE] = 1


def pit_board(m):
    """3321-3352: open the pit board on arriving in the box, close it on leaving."""
    if m.data[PIT_FLAGS] == m.data[PREVIOUS_PIT_FLAGS]:
        return []
    m.data[PREVIOUS_PIT_FLAGS] = m.data[PIT_FLAGS]
    if m.data[PIT_FLAGS] & 1:
        panel = PIT_BOARD
    elif m.data[SELECTED] >= PIT_BOARD_ITEM:
        panel = LAP_INFO
    else:
        return []
    m.data[REDRAW_MARK] = 0xFF
    return [panel]


def laps_and_pit(m):
    """312F-3352 in the order of the original; return the calls of 3B89."""
    clock(m)
    calls = count_lap(m)
    pit_box(m)
    return calls + pit_board(m)
