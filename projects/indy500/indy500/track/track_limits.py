"""Rebuilt logic: lateral track limit (wall) check, original 0000:2EAE-2F35.

Status: verified against the original (evidence and gaps in docs/README.md).
All values are raw 16-bit words, as stored by the game; arithmetic wraps like the original.
Names are interpretations (see docs/README.md).
"""
from dataclasses import dataclass
from indy500.core.fixed_math import MAX_SIGNED, SIGN, WORD

LAP_LENGTH = 39600     # 39600; `along` runs from 0 to LAP_LENGTH - 1
SEAM_HIGH = 39400      # LAP_LENGTH - 200
SEAM_LOW = 200
QUARTER_TURN = 0x4000   # a full turn is 0x10000
INNER, OUTER = 0xFFFF, 0x0000   # sign mask the original keeps in DX


@dataclass
class State:
    track_angle: int    # 95CA, direction of the track at the car
    along: int          # 9592, distance along the lap
    lateral: int        # 9594
    prev_along: int     # 95D0
    prev_lateral: int   # 95D2
    inner_limit: int    # 95D4
    outer_limit: int    # 95D6


@dataclass
class Hit:
    depth: int          # 95D8, distance past the limit plus 2
    angle: int          # 95DC, direction normal to the wall
    along_shift: int    # 95DA
    side: int           # INNER or OUTER


def signed(value):
    value &= WORD
    return value - 0x10000 if value & SIGN else value


def lap_delta(previous, current):
    """previous - current along the lap, allowing for the wrap at the start line."""
    if current >= SEAM_HIGH:
        if previous < SEAM_LOW:
            current -= LAP_LENGTH
    elif previous >= SEAM_HIGH and current < SEAM_LOW:
        previous -= LAP_LENGTH
    return (previous - current) & WORD


def check_limits(s):
    """2EAE-2F35: return a Hit, or None when the car is between the two limits.

    Raises ZeroDivisionError or OverflowError where the original would get a divide fault.
    """
    if signed(s.lateral) < signed(s.inner_limit):
        side, excess = INNER, (s.inner_limit - s.lateral) & WORD
        angle = (s.track_angle - QUARTER_TURN) & WORD
    elif signed(s.lateral) > signed(s.outer_limit):
        side, excess = OUTER, (s.lateral - s.outer_limit) & WORD
        angle = (s.track_angle + QUARTER_TURN) & WORD
    else:
        return None
    depth = (excess + 2) & WORD

    # Scale the movement along the lap by depth / lateral movement.
    moved = abs(signed(s.prev_lateral - s.lateral)) & WORD
    divisor = moved if signed(moved) >= signed(depth) else depth >> 1
    product = signed(depth << 1) * signed(lap_delta(s.prev_along, s.along))
    divisor = signed(divisor)
    quotient = abs(product) // abs(divisor)             # idiv truncates toward zero
    if (product < 0) != (divisor < 0):
        quotient = -quotient
    if not -SIGN <= quotient <= MAX_SIGNED:
        raise OverflowError("divide fault: quotient does not fit in 16 bits")
    along_shift = ((quotient ^ side) - side) & WORD   # negated on the inner side
    return Hit(depth, angle, along_shift, side)
