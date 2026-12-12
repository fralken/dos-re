"""Rebuilt logic: geometry of the oval track (original 0000:2D01-2EAD and 4779-487D).

track_position turns the position of the car on the plane into distance along the lap,
lateral position and the two lateral limits. track_direction gives, for a distance and a
lateral position, the direction of the track, the angles of the road and its height. The
tables are read from the user's own copy of the unpacked executable; no game data is stored
here. Names are interpretations (see docs/README.md).

The lap is made of two long straights, two short straights ("chutes") and four quarter
circles. The distance along the lap starts on one long straight.
"""
from indy500.core.fixed_math import ARCTANGENT, STACK_SEGMENT, _table, length, signed
from indy500.core.car_state import ALONG_LAP, LATERAL, TRACK_ANGLE
from indy500.track.track_limits import LAP_LENGTH
from indy500.core.car_state import X, Y

LIMIT_INNER, LIMIT_OUTER = 0x95D4, 0x95D6
ACROSS_SLOPE, ALONG_SLOPE, ROAD_HEIGHT = 0x95CE, 0x95CC, 0x95C8

# Plane coordinates of the centres of the four quarter circles are (+-HALF_X, +-HALF_Y).
HALF_X, HALF_Y = 9900, 1980
CORNER_RADIUS = 0x1286              # distance from the centre where lateral is 0
CORNER_LENGTH = 0x0F78
CORNER_SCALE = 0x3DE0               # turns an angle (0..4000h) into 0..CORNER_LENGTH
STRAIGHT_OFFSET, CHUTE_OFFSET = 0xE5BE, 0xC6CE      # added to the coordinate across
STRAIGHT_LIMITS, CHUTE_LIMITS = (20, 580), (20, 640)
HALF_LAP, SECOND_HALF_STRAIGHT = 0x4D58, 0x7404
CHUTE_LENGTH = 0x07BC

# Tables in the stack segment
_INNER = _table(STACK_SEGMENT, 0x1402, 0x1F0, "H")          # limits through a corner
_OUTER = _table(STACK_SEGMENT, 0x17E2, 0x1F0, "H")
_ALONG_SLOPES = _table(STACK_SEGMENT, 0x3AB4, 0x58, "H")
_BANK_FACTORS = _table(STACK_SEGMENT, 0x3B64, 0x80, "H")


def entry(table, offset):
    """Word of a table at a byte offset; outside it the original reads other memory."""
    index = (offset & 0xFFFF) >> 1
    if offset & 1 or index >= len(table):
        raise OverflowError("outside a track table")
    return table[index]


def corner_angle(a, b):
    """2E29-2E6F: angle in 0..4000h of the point (b, a) seen from the corner centre."""
    swapped = signed(a) > signed(b)
    numerator, denominator = (b, a) if swapped else (a, b)
    numerator &= 0xFFFF
    denominator &= 0xFFFF
    if not denominator or (numerator << 11) // denominator > 0xFFFF:
        raise ZeroDivisionError("divide fault")
    value = entry(ARCTANGENT, (numerator << 11) // denominator * 2)
    return (0x4000 - value) & 0xFFFF if swapped else value


def corner(m, a, b, start):
    """Part of 2D01-2EAD: position in a quarter circle; a and b are measured from its centre."""
    m[ALONG_LAP] = start
    m[LATERAL] = length(a, b) - CORNER_RADIUS
    travelled = corner_angle(a, b) * CORNER_SCALE >> 16
    m.add(ALONG_LAP, travelled)
    if m[ALONG_LAP] == LAP_LENGTH:
        m[ALONG_LAP] = LAP_LENGTH - 1
    if (m[X] ^ m[Y]) & 0x8000:                  # two of the corners run the other way
        travelled = (CORNER_LENGTH - travelled) & 0xFFFF
    offset = ((signed(travelled) >> 3) << 1) & 0xFFFF
    m[LIMIT_INNER] = entry(_INNER, offset)
    m[LIMIT_OUTER] = entry(_OUTER, offset)


def straight(m, along, lateral, limits):
    m[ALONG_LAP], m[LATERAL] = along, lateral
    m[LIMIT_INNER], m[LIMIT_OUTER] = limits


def track_position(m):
    """2D01-2EAD: plane position to distance along the lap, lateral position and limits."""
    x, y = signed(m[X]), signed(m[Y])
    if -HALF_X <= x <= HALF_X:                  # long straights
        if y >= 0:
            straight(m, 0x1356 + (x >> 1), STRAIGHT_OFFSET + y, STRAIGHT_LIMITS)
        else:
            straight(m, 0x60AE - (x >> 1), STRAIGHT_OFFSET - y, STRAIGHT_LIMITS)
    elif x > HALF_X:
        a = x - HALF_X
        if y > HALF_Y:
            corner(m, a, y - HALF_Y, 0x26AC)
        elif y < -HALF_Y:
            corner(m, signed(-y - HALF_Y), a, 0x3DE0)
        else:
            straight(m, 0x3A02 - (y >> 1), CHUTE_OFFSET + x, CHUTE_LIMITS)
    else:
        a = signed(-x - HALF_X)
        if y < -HALF_Y:
            corner(m, a, signed(-y - HALF_Y), 0x7404)
        elif y > HALF_Y:
            corner(m, y - HALF_Y, a, 0x8B38)
        else:
            straight(m, 0x875A + (y >> 1), CHUTE_OFFSET - x, CHUTE_LIMITS)


def track_direction(m, along, lateral):
    """4779: direction of the track, angles of the road and its height at a point."""
    along &= 0xFFFF
    m[ALONG_SLOPE] = m[ACROSS_SLOPE] = 0
    m[ROAD_HEIGHT] = 0x0F
    # Each half of the lap: straight, corner, chute, corner, straight.
    if along < HALF_LAP:
        into = (along - 0x26AC) & 0xFFFF
        limit = signed(along) <= 0x26AC
        angles = (0x0000, 0x4000)
    else:
        into = (along - SECOND_HALF_STRAIGHT) & 0xFFFF
        limit = along <= SECOND_HALF_STRAIGHT
        angles = (0x8000, 0xC000)
    if limit:
        m[TRACK_ANGLE] = angles[0]
        return
    if signed(into) < CORNER_LENGTH:
        base = angles[0]
    else:
        into = (into - CORNER_LENGTH) & 0xFFFF
        if signed(into) <= CHUTE_LENGTH:
            m[TRACK_ANGLE] = angles[1]
            return
        into = (into - CHUTE_LENGTH) & 0xFFFF
        base = angles[1]
    m[TRACK_ANGLE] = base + (((into + 0x88) << 2) & 0xFFFF)
    banking(m, into, lateral)


def banking(m, into, lateral):
    """47FD-487D: angles and height of the banked road, `into` units into a corner."""
    beyond = (lateral - 0xD0) & 0xFFFF
    if beyond & 0x8000:
        return
    from_middle = signed(into - CHUTE_LENGTH)
    distance = abs(from_middle) & 0xFFFF
    if signed(distance) <= 0x528:               # middle of the corner: full banking
        factor = 0x28D7
        m[ACROSS_SLOPE] = 0x680
    else:                                       # the banking fades toward both ends
        offset = ((0x294 - (distance - 0x528) & 0xFFFF) >> 3) & 0xFFFE
        factor = entry(_BANK_FACTORS, offset)
        across = (beyond - 0x2C) & 0xFFFF
        if not across & 0x8000:
            step = signed((across << 2) & 0xFFFF) >> 8
            slope = entry(_ALONG_SLOPES, (((offset & 0xFFF8) + step) << 1) & 0xFFFF)
            m[ALONG_SLOPE] = -slope if from_middle < 0 else slope
        m[ACROSS_SLOPE] = 0x28BE * factor >> 16
    if signed(beyond) <= 0x40:                  # the banking begins gradually
        m[ACROSS_SLOPE] = (m[ACROSS_SLOPE] * beyond << 2) >> 8
    rise = (beyond - 0x2C) & 0xFFFF
    if not rise & 0x8000:
        m.add(ROAD_HEIGHT, rise * factor >> 16)
