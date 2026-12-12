"""Rebuilt logic: from a position on the track to a position in the plane (original
0000:9414-9588).

The cars are placed by distance round the lap and lateral position; this gives the plane
coordinates (the inverse of the position routine 2D01 in track.py), the height and the
direction of the road. It is used to place the cars at the start of a session. The results
are left in the game variables 9996 (x), 9998 (y), 999A (height) and 999C (direction).
Names are interpretations (see docs/README.md).
"""
from indy500.track.tables import stack_word
from indy500.core.fixed_math import DWORD, SIGN, WORD, signed

X, Y, HEIGHT, DIRECTION = 0x9996, 0x9998, 0x999A, 0x999C
LAP_LENGTH = 39600
BANK_FACTORS, SINE_TABLE, COSINE_TABLE = 0x3B64, 0x1BC2, 0x3AB2   # in the stack segment (sine and cosine: hypothesized from the use)


STRAIGHT, CORNER, CHUTE = 9900, 3960, 1980          # lengths along the lap: a long straight, a quarter circle, a short chute
HALF_LAP, ORIGIN = 19800, 6930                      # the second half of the lap is the first turned round; `along` counts back from ORIGIN
STRAIGHT_SIDE, CHUTE_SIDE = 6722, 14642             # where lateral 0 of a straight and of a chute lies, from the centre of the plane
CORNER_RADIUS, BANK_START = 4742, 252               # the radius of lateral 0 in a corner; the lateral where the banking begins
FLAT_BANK = 10455                                   # the slope of the banking in the middle of a corner (the ends ramp up and down from the table)
QUARTER_TURN = 0x4000


def _scaled(table_value, radius):
    """A value of a sine table (1 = 4000h) times a radius."""
    return ((table_value * radius * 2) & DWORD) >> 16


def _bend(m, along, lateral):
    """9520: a point on a banked quarter circle, `along` 0 to CORNER into it; return (x, y) from the centre of the circle and set the height and the direction."""
    if along > CORNER - 660:                        # the last part: the banking ramps down
        bank = stack_word(BANK_FACTORS, ((CORNER - along) >> 3) & 0xFFFE)
    elif along >= 660:
        bank = FLAT_BANK
    else:                                           # the first part: the banking ramps up
        bank = stack_word(BANK_FACTORS, (along >> 3) & 0xFFFE)
    height = 15
    gap = signed(lateral - BANK_START)
    if gap > 0:
        height += (gap * bank) >> 16
    radius = (lateral + CORNER_RADIUS) & WORD
    index = (along << 1) & WORD
    y = _scaled(stack_word(SINE_TABLE, index), radius)
    x = _scaled(stack_word(COSINE_TABLE, -index & WORD), radius)
    m[HEIGHT] = height
    m.add(DIRECTION, (along + 136) << 2)
    return x, y


def _half_lap(m, distance, lateral, turn):
    """The first half of the lap (turn 0) or, turned round by half a turn, the second: return (x, y) before the turn and set the direction."""
    distance -= STRAIGHT
    if distance <= 0:                               # the straight
        m[DIRECTION] = turn
        return 2 * distance + STRAIGHT, lateral + STRAIGHT_SIDE
    distance -= CORNER
    if distance < 0:                                # the first corner
        m[DIRECTION] = turn
        x, y = _bend(m, distance + CORNER, lateral)
        return x + STRAIGHT, y + CHUTE
    distance -= CHUTE
    m[DIRECTION] = turn + QUARTER_TURN
    if distance > 0:                                # the second corner
        x, y = _bend(m, distance, lateral)
        return y + STRAIGHT, -(x + CHUTE)
    return lateral + CHUTE_SIDE, -CHUTE - 2 * distance     # the chute


def track_to_plane(m, along, lateral):
    """9414: set the plane position (x, y), the height and the direction of the road."""
    lateral = signed(lateral) >> 4 & WORD
    distance = (ORIGIN - along) & WORD
    if distance & SIGN:
        distance = (distance + LAP_LENGTH) & WORD
    m[HEIGHT] = 15
    if distance < HALF_LAP:
        x, y = _half_lap(m, distance, lateral, 0)
    else:
        x, y = _half_lap(m, distance - HALF_LAP, lateral, SIGN)
        x, y = -x, -y
    m[X], m[Y] = x, y
