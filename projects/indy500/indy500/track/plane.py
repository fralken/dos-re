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


def _s(value):
    return signed(value & WORD)


def _bend(m, along, lateral):
    """9520: a point on a banked quarter circle; return (AX, BX) and set the height."""
    saved = along
    if _s(along) > 3300:
        index = (3960 - along) & WORD
        factor = None
    elif _s(along) >= 660:
        index = None
        factor = 10455
    else:
        index = along
        factor = None
    if index is not None:
        factor = stack_word(BANK_FACTORS, (index >> 3) & 0xFFFE)
    height = 15
    gap = (lateral - 252) & WORD
    if _s(gap) > 0:
        height = (height + ((gap * factor) >> 16)) & WORD
    lateral = (lateral + 4742) & WORD
    index = (saved << 1) & WORD
    high = (stack_word(SINE_TABLE, index) * lateral) & DWORD
    high = ((high << 1) & DWORD) >> 16
    first = high
    index = (-index) & WORD
    high = (stack_word(COSINE_TABLE, index) * lateral) & DWORD
    second = ((high << 1) & DWORD) >> 16
    m[HEIGHT] = height
    m[DIRECTION] = (m[DIRECTION] + (((saved + 136) & WORD) << 2)) & WORD
    return second, first


def track_to_plane(m, along, lateral):
    """9414: set the plane position (x, y), the height and the direction of the road."""
    lateral = _s(lateral) >> 4 & WORD
    ax = (6930 - along) & WORD
    if ax & SIGN:
        ax = (ax + LAP_LENGTH) & WORD
    m[HEIGHT] = 15
    if ax < 19800:
        ax = (ax - 9900) & WORD
        if _s(ax) <= 0:
            m[X] = ((ax << 1) + 9900) & WORD
            m[Y] = (lateral + 6722) & WORD
            m[DIRECTION] = 0
            return
        ax = (ax - 3960) & WORD
        if _s(ax) < 0:
            m[DIRECTION] = 0
            ax, bx = _bend(m, (ax + 3960) & WORD, lateral)
            m[X] = (ax + 9900) & WORD
            m[Y] = (bx + 1980) & WORD
            return
        ax = (ax - 1980) & WORD
        if _s(ax) > 0:
            m[DIRECTION] = 0x4000
            ax, bx = _bend(m, ax, lateral)
            m[X] = (bx + 9900) & WORD
            m[Y] = (-(ax + 1980)) & WORD
            return
        m[Y] = (0xF844 - (ax << 1)) & WORD
        m[X] = (lateral + 14642) & WORD
        m[DIRECTION] = 0x4000
        return
    below = ax <= 29700
    ax = (ax - 29700) & WORD
    if below:
        m[X] = (0xD954 - (ax << 1)) & WORD
        m[Y] = (-lateral - 6722) & WORD
        m[DIRECTION] = SIGN
        return
    ax = (ax - 3960) & WORD
    if _s(ax) < 0:
        m[DIRECTION] = SIGN
        ax, bx = _bend(m, (ax + 3960) & WORD, lateral)
        m[X] = (-(ax + 9900)) & WORD
        m[Y] = (-(bx + 1980)) & WORD
        return
    ax = (ax - 1980) & WORD
    if _s(ax) > 0:
        m[DIRECTION] = 0xC000
        ax, bx = _bend(m, ax, lateral)
        m[X] = (-(bx + 9900)) & WORD
        m[Y] = (ax + 1980) & WORD
        return
    m[Y] = ((ax << 1) + 1980) & WORD
    m[X] = (-lateral - 14642) & WORD
    m[DIRECTION] = 0xC000
