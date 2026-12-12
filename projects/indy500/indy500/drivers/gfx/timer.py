from indy500.core.fixed_math import SIGN, WORD

# variables of the data segment used here (the names that start with VAR_ are variables whose role is not studied)
VAR_0226 = 0x0226
VAR_022E = 0x022E
VAR_0230 = 0x0230
VAR_0264 = 0x0264
VAR_13E8 = 0x13E8
SPEED = 0x9602
FOURTH_WHEEL_STATE = 0x96FE
MENU_STATE = 0x986D
"""The timer of the driver: the variables of the view, the counters and the cycle of the colours 1-3 (C16, 34h, the timer handler 110F)."""


VIEW_VARIABLES = {0x18: 0x7C, 0x1A: 0x3E, 0x1C: 0x7B, 0x1E: 0x140, 0x20: 0xA0, 0x22: 0x13F,
                  0x28: 0x2C, 0x2A: 0x124, 0x12: 0xA200, 0x14: 0xA000, 0x16: 0xA200,
                  0x230: 0, 0x232: 0, 0x234: 0x168, 0x236: 0x2D0}


TEXTURE_STEP, TEXTURE_PERIOD = 13, 0x3F


COUNTERS = {0x226: 3, 0x22E: 6, 0x13E8: 0x180}      # the counters of the colour cycle (C16 and the timer handler 110F)


CYCLES = {2: (1, 2, 3), 1: (3, 1, 2), 3: (2, 3, 1)}   # [226] after a step: the colours of the registers 1, 2, 3 (0C29-0C52)


def initialise_memory(m):
    """The variables that the driver sets in the data segment at start-up (0189-01E9): the size of the
    view (320 columns, 124 rows, the centre and the factors of the projection), the edge tables and
    the offsets of the textures; and the video mode 0Dh. A second call leaves the counters alone."""
    first = m.data[VAR_0264] != 0x0D
    for address, value in VIEW_VARIABLES.items():
        if first or address not in (0x230, 0x232):
            m[address] = value
    if first:
        for address, value in COUNTERS.items():
            m[address] = value
    m.data[VAR_0264] = 0x0D


def colour_cycle_step(m):
    """Entry 34h (C16): the colours 1-3 (the tread of the tyres and the stands) turn one step through the three
    permutations; every sixth step the textures of the crowd move by 13 bytes, modulo 64."""
    m[VAR_0226] = (m[VAR_0226] - 1) & WORD
    if m[VAR_0226] == 0:
        m[VAR_0226] = 3
    else:
        m[VAR_0226] = 1 if m[VAR_0226] == 1 else 2
        # 0C1D: a second decrement; zero gives state 2 (226 = 1), otherwise state 1 (226 = 2)
    m[VAR_022E] = (m[VAR_022E] - 1) & WORD
    if not 0 < m[VAR_022E] < SIGN:
        m[VAR_022E] = 6
        m[VAR_0230] = (m[VAR_0230] + TEXTURE_STEP) & TEXTURE_PERIOD


def timer_tick(m):
    """One tick of the timer handler (110F-114A) for the wheels: the speed of the wheel (96FEh, at most the
    speed of the car unless it is going backwards, bit 2 of 986Dh) is taken from a counter and when it runs out
    (384 units) the colours turn a step, two for a wheel that turns the other way."""
    wheel = m[FOURTH_WHEEL_STATE]
    negative = bool(wheel & SIGN)
    speed = (-wheel & WORD) if negative else wheel
    if not m.data[MENU_STATE] & 2 and speed > m[SPEED]:
        speed = m[SPEED]
    counter = (m[VAR_13E8] - 0x10000 if m[VAR_13E8] & SIGN else m[VAR_13E8]) - speed
    if counter > 0:
        m[VAR_13E8] = counter & WORD
        return 0
    counter += 0x180
    m[VAR_13E8] = 0x180 if counter < 0 else counter
    calls = 2 if negative else 1
    for _ in range(calls):
        colour_cycle_step(m)
    return calls


def cycle_colours(m):
    """The colours of the registers 1-3 after the steps so far (the state is [226])."""
    return CYCLES.get(m[VAR_0226], (1, 2, 3))
