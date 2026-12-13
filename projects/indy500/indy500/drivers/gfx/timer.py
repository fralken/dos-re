from indy500.core.fixed_math import SIGN, WORD

# variables of the data segment used here
COLOUR_PHASE = 0x0226                 # the step of the cycle of the colours 1-3 (3, 2, 1)
TEXTURE_COUNTDOWN = 0x022E            # steps until the textures of the crowd move (6)
TEXTURE_SHIFT = 0x0230                # the shift of the textures of the crowd (fill.py adds it to the base of a style)
INITIALISED = 0x0264                  # byte: 0Dh (the video mode) once the driver has set its variables
WHEEL_COUNTER = 0x13E8                # the speed of the wheels counted down to the next step of the colours (180h)
SPEED = 0x9602
FOURTH_WHEEL_STATE = 0x96FE
MENU_STATE = 0x986D
"""The timer of the driver: the variables of the view, the counters and the cycle of the colours 1-3 (C16, 34h, the timer handler 110F)."""


VIEW_VARIABLES = {0x18: 0x7C, 0x1A: 0x3E, 0x1C: 0x7B, 0x1E: 0x140, 0x20: 0xA0, 0x22: 0x13F,
                  0x28: 0x2C, 0x2A: 0x124, 0x12: 0xA200, 0x14: 0xA000, 0x16: 0xA200,
                  0x230: 0, 0x232: 0, 0x234: 0x168, 0x236: 0x2D0}


TEXTURE_STEP, TEXTURE_PERIOD = 13, 0x3F
WHEEL_PERIOD = 384                    # the speed of the wheels counted down to a step of the colours


COUNTERS = {COLOUR_PHASE: 3, TEXTURE_COUNTDOWN: 6, WHEEL_COUNTER: WHEEL_PERIOD}      # the counters of the colour cycle (C16 and the timer handler 110F)


CYCLES = {2: (1, 2, 3), 1: (3, 1, 2), 3: (2, 3, 1)}   # [226] after a step: the colours of the registers 1, 2, 3 (0C29-0C52)


def initialise_memory(m):
    """The variables that the driver sets in the data segment at start-up (0189-01E9): the size of the
    view (320 columns, 124 rows, the centre and the factors of the projection), the edge tables and
    the offsets of the textures; and the video mode 0Dh. A second call leaves the counters alone."""
    first = m.data[INITIALISED] != 0x0D
    for address, value in VIEW_VARIABLES.items():
        if first or address not in (TEXTURE_SHIFT, TEXTURE_SHIFT + 2):
            m[address] = value
    if first:
        for address, value in COUNTERS.items():
            m[address] = value
    m.data[INITIALISED] = 0x0D


def colour_cycle_step(m):
    """Entry 34h (C16): the colours 1-3 (the tread of the tyres and the stands) turn one step through the three
    permutations; every sixth step the textures of the crowd move by 13 bytes, modulo 64."""
    m[COLOUR_PHASE] = (m[COLOUR_PHASE] - 1) & WORD
    if m[COLOUR_PHASE] == 0:
        m[COLOUR_PHASE] = 3
    else:
        m[COLOUR_PHASE] = 1 if m[COLOUR_PHASE] == 1 else 2
        # 0C1D: a second decrement; zero gives state 2 (226 = 1), otherwise state 1 (226 = 2)
    m[TEXTURE_COUNTDOWN] = (m[TEXTURE_COUNTDOWN] - 1) & WORD
    if not 0 < m[TEXTURE_COUNTDOWN] < SIGN:
        m[TEXTURE_COUNTDOWN] = 6
        m[TEXTURE_SHIFT] = (m[TEXTURE_SHIFT] + TEXTURE_STEP) & TEXTURE_PERIOD


def timer_tick(m):
    """One tick of the timer handler (110F-114A) for the wheels: the speed of the wheel (96FEh, at most the
    speed of the car unless it is going backwards, bit 2 of 986Dh) is taken from a counter and when it runs out
    (384 units) the colours turn a step, two for a wheel that turns the other way."""
    wheel = m[FOURTH_WHEEL_STATE]
    negative = bool(wheel & SIGN)
    speed = (-wheel & WORD) if negative else wheel
    if not m.data[MENU_STATE] & 2 and speed > m[SPEED]:
        speed = m[SPEED]
    counter = (m[WHEEL_COUNTER] - 0x10000 if m[WHEEL_COUNTER] & SIGN else m[WHEEL_COUNTER]) - speed
    if counter > 0:
        m[WHEEL_COUNTER] = counter & WORD
        return 0
    counter += WHEEL_PERIOD
    m[WHEEL_COUNTER] = WHEEL_PERIOD if counter < 0 else counter
    calls = 2 if negative else 1
    for _ in range(calls):
        colour_cycle_step(m)
    return calls


def cycle_colours(m):
    """The colours of the registers 1-3 after the steps so far (the state is [226])."""
    return CYCLES.get(m[COLOUR_PHASE], (1, 2, 3))
