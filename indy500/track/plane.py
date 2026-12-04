"""Rebuilt logic: from a position on the track to a position in the plane (original
0000:9414-9588).

The cars are placed by distance round the lap and lateral position; this gives the plane
coordinates (the inverse of the position routine 2D01 in track.py), the height and the
direction of the road. It is used to place the cars at the start of a session. The results
are left in the game variables 9996 (x), 9998 (y), 999A (height) and 999C (direction).
Names are interpretations (see docs/indy500/notes.md).
"""
from indy500.field.behaviour import stack_word
from indy500.core.fixed_math import signed

X, Y, HEIGHT, DIRECTION = 0x9996, 0x9998, 0x999A, 0x999C
LAP_LENGTH = 0x9AB0


def _s(value):
    return signed(value & 0xFFFF)


def _bend(m, along, lateral):
    """9520: a point on a banked quarter circle; return (AX, BX) and set the height."""
    saved = along
    if _s(along) > 0xCE4:
        index = (0xF78 - along) & 0xFFFF
        factor = None
    elif _s(along) >= 0x294:
        index = None
        factor = 0x28D7
    else:
        index = along
        factor = None
    if index is not None:
        factor = stack_word(0x3B64, (index >> 3) & 0xFFFE)
    height = 0xF
    gap = (lateral - 0xFC) & 0xFFFF
    if _s(gap) > 0:
        height = (height + ((gap * factor) >> 16)) & 0xFFFF
    lateral = (lateral + 0x1286) & 0xFFFF
    index = (saved << 1) & 0xFFFF
    high = (stack_word(0x1BC2, index) * lateral) & 0xFFFFFFFF
    high = ((high << 1) & 0xFFFFFFFF) >> 16
    first = high
    index = (-index) & 0xFFFF
    high = (stack_word(0x3AB2, index) * lateral) & 0xFFFFFFFF
    second = ((high << 1) & 0xFFFFFFFF) >> 16
    m[HEIGHT] = height
    m[DIRECTION] = (m[DIRECTION] + (((saved + 0x88) & 0xFFFF) << 2)) & 0xFFFF
    return second, first


def track_to_plane(m, along, lateral):
    """9414: set the plane position (x, y), the height and the direction of the road."""
    lateral = _s(lateral) >> 4 & 0xFFFF
    ax = (0x1B12 - along) & 0xFFFF
    if ax & 0x8000:
        ax = (ax + LAP_LENGTH) & 0xFFFF
    m[HEIGHT] = 0xF
    if ax < 0x4D58:
        ax = (ax - 0x26AC) & 0xFFFF
        if _s(ax) <= 0:
            m[X] = ((ax << 1) + 0x26AC) & 0xFFFF
            m[Y] = (lateral + 0x1A42) & 0xFFFF
            m[DIRECTION] = 0
            return
        ax = (ax - 0xF78) & 0xFFFF
        if _s(ax) < 0:
            m[DIRECTION] = 0
            ax, bx = _bend(m, (ax + 0xF78) & 0xFFFF, lateral)
            m[X] = (ax + 0x26AC) & 0xFFFF
            m[Y] = (bx + 0x7BC) & 0xFFFF
            return
        ax = (ax - 0x7BC) & 0xFFFF
        if _s(ax) > 0:
            m[DIRECTION] = 0x4000
            ax, bx = _bend(m, ax, lateral)
            m[X] = (bx + 0x26AC) & 0xFFFF
            m[Y] = (-(ax + 0x7BC)) & 0xFFFF
            return
        m[Y] = (0xF844 - (ax << 1)) & 0xFFFF
        m[X] = (lateral + 0x3932) & 0xFFFF
        m[DIRECTION] = 0x4000
        return
    below = ax <= 0x7404
    ax = (ax - 0x7404) & 0xFFFF
    if below:
        m[X] = (0xD954 - (ax << 1)) & 0xFFFF
        m[Y] = (-lateral - 0x1A42) & 0xFFFF
        m[DIRECTION] = 0x8000
        return
    ax = (ax - 0xF78) & 0xFFFF
    if _s(ax) < 0:
        m[DIRECTION] = 0x8000
        ax, bx = _bend(m, (ax + 0xF78) & 0xFFFF, lateral)
        m[X] = (-(ax + 0x26AC)) & 0xFFFF
        m[Y] = (-(bx + 0x7BC)) & 0xFFFF
        return
    ax = (ax - 0x7BC) & 0xFFFF
    if _s(ax) > 0:
        m[DIRECTION] = 0xC000
        ax, bx = _bend(m, ax, lateral)
        m[X] = (-(bx + 0x26AC)) & 0xFFFF
        m[Y] = (ax + 0x7BC) & 0xFFFF
        return
    m[Y] = ((ax << 1) + 0x7BC) & 0xFFFF
    m[X] = (-lateral - 0x3932) & 0xFFFF
    m[DIRECTION] = 0xC000
