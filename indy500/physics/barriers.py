"""Rebuilt logic: barriers and collisions of the car (original 0000:2EAE-2FAF and 4647-4778).

After the position on the track is known, the car is tested against the two lateral limits
and then, on the main straight only, against a few shapes made of segments. A contact is
handed to the wall response, which moves the car, and everything starts again from the
position until there is no contact. The shapes are read from the data segment image; no game
data is stored here. Names are interpretations (see docs/indy500/notes.md).
"""
from indy500.core.fixed_math import angle_of, length, polar, signed
from indy500.core.car_state import ALONG_LAP, LATERAL, TRACK_ANGLE
from indy500.track.track import LIMIT_INNER, LIMIT_OUTER, track_position
from indy500.track.track_limits import State, check_limits
from indy500.physics.wall_response import ALONG_SHIFT, DEPTH, WALL_NORMAL, respond_to_wall
from indy500.core.car_state import MOVE_X, MOVE_Y, VELOCITY_ANGLE, X, Y

PREVIOUS_ALONG, PREVIOUS_LATERAL = 0x95D0, 0x95D2
SEGMENT_X, SEGMENT_Y = 0x95EA, 0x95EC       # start of the barrier segment being tested
SEGMENT_DX, SEGMENT_DY = 0x95EE, 0x95F0     # from its start to its end
CONTACT_X, CONTACT_Y = 0x95F2, 0x95F4

# Shapes in the data segment: count, then per line the number of segments and the points.
PIT_WALL, PIT_ENTRY, BOX_SIDE, PIT_END, LAST_SHAPE = 0x08D0, 0x08EC, 0x0912, 0x0936, 0x094A
OUTER_SIDE = 0x12C                          # lateral from which only the pit wall is tested
TOLERANCE = 2


def shape_near(along, lateral):
    """2F36-2F76: the shape to test for the previous position, or None."""
    if along >= 0x99E8:                     # just before the start of the lap
        return None if lateral >= OUTER_SIDE else PIT_ENTRY
    if along >= 0x25E4:
        return None
    if lateral >= OUTER_SIDE:
        return PIT_WALL
    for end, shape in ((0x1F40, PIT_ENTRY), (0x20D0, BOX_SIDE), (0x24B8, PIT_END)):
        if along < end:
            return shape
    return LAST_SHAPE


def segments(m, shape):
    """The segments of a shape as pairs of points."""
    address = shape + 2
    for _ in range(m[shape]):
        count = m[address]
        address += 2
        for _ in range(count):
            yield (m[address], m[address + 2]), (m[address + 4], m[address + 6])
            address += 4
        address += 4


def dword(value):
    return value & 0xFFFFFFFF


def crossing_parameter(determinant, numerator):
    """4647-46C7: numerator / determinant as a fraction of FFFFh, or None outside 0..1."""
    if numerator and (numerator ^ determinant) & 0x80000000:
        return None
    if determinant & 0x80000000:
        determinant, numerator = dword(-determinant), dword(-numerator)
    if numerator > determinant:
        return None
    if numerator == determinant:
        return 0xFFFF
    while True:                             # shift both until the divisor fills 16 bits
        overflow = (determinant >> 31 ^ determinant >> 30) & 1
        determinant, numerator = dword(determinant << 1), dword(numerator << 1)
        if overflow:
            break
    high, divisor = numerator >> 16, determinant >> 16
    if high == divisor:
        return 0xFFFF
    if high > divisor:
        raise ZeroDivisionError("divide fault")
    return numerator // divisor


def within_movement(difference, movement, margin):
    """Whether a point `difference` away lies on the movement, with a small tolerance.

    The tolerance at the far end is -2..2 for y but 0..4 for x, as in the original.
    """
    if (difference + TOLERANCE) & 0xFFFF <= 2 * TOLERANCE:
        return True
    rest = (movement - difference) & 0xFFFF
    if (rest + margin) & 0xFFFF <= 2 * TOLERANCE:
        return True
    return not ((rest + margin - TOLERANCE) ^ difference) & 0x8000


def intersect(m):
    """4647: test the movement of this step against the segment; True on a contact.

    A contact fills CONTACT_X/Y and the three words the wall response reads. Only movement
    toward one side of the segment counts.
    """
    movement_x, movement_y = signed(m[MOVE_X]), signed(m[MOVE_Y])
    segment_x, segment_y = signed(m[SEGMENT_DX]), signed(m[SEGMENT_DY])
    determinant = dword(movement_x * segment_y - movement_y * segment_x)
    if not determinant:
        return False
    numerator = dword(signed(m[Y] - m[SEGMENT_Y]) * movement_x
                      + signed(m[SEGMENT_X] - m[X]) * movement_y)
    parameter = crossing_parameter(determinant, numerator)
    if parameter is None:
        return False
    parameter = signed(parameter >> 1)
    for contact, direction, start in ((CONTACT_X, segment_x, SEGMENT_X),
                                      (CONTACT_Y, segment_y, SEGMENT_Y)):
        m[contact] = (dword(parameter * direction << 1) >> 16) + m[start]
    for contact, position, movement, margin in ((CONTACT_Y, Y, MOVE_Y, TOLERANCE),
                                                (CONTACT_X, X, MOVE_X, 0)):
        if not within_movement((m[contact] - m[position]) & 0xFFFF, m[movement], margin):
            return False
    direction = angle_of(m[SEGMENT_DX], m[SEGMENT_DY])
    angle = (m[VELOCITY_ANGLE] - direction) & 0xFFFF
    if angle & 0x8000:
        return False
    m[WALL_NORMAL] = direction - 0x4000
    distance = length((m[CONTACT_X] - m[X]) & 0xFFFF, (m[CONTACT_Y] - m[Y]) & 0xFFFF)
    m[ALONG_SHIFT], across = polar(distance, angle)
    m[DEPTH] = across + TOLERANCE
    return True


def barrier_contact(m):
    """2F36-2FAF: test the shape near the car; True at the first contact."""
    shape = shape_near(m[PREVIOUS_ALONG], m[PREVIOUS_LATERAL])
    if shape is None:
        return False
    for (x, y), (end_x, end_y) in segments(m, shape):
        m[SEGMENT_X], m[SEGMENT_Y] = x, y
        m[SEGMENT_DX], m[SEGMENT_DY] = end_x - x, end_y - y
        if intersect(m):
            return True
    return False


def limit_contact(m):
    """2EAE-2F2F: test the lateral limits; True past one of them."""
    hit = check_limits(State(m[TRACK_ANGLE], m[ALONG_LAP], m[LATERAL], m[PREVIOUS_ALONG],
                             m[PREVIOUS_LATERAL], m[LIMIT_INNER], m[LIMIT_OUTER]))
    if hit is None:
        return False
    m[DEPTH], m[WALL_NORMAL], m[ALONG_SHIFT] = hit.depth, hit.angle, hit.along_shift
    return True


def collisions(m, most=100):
    """2D01-2FAF: place the car on the track and push it out of walls and barriers.

    Return the event codes of the contacts. The original repeats without a bound; `most`
    only stops a rebuild that would never end.
    """
    events = []
    for _ in range(most):
        track_position(m)
        if not (limit_contact(m) or barrier_contact(m)):
            return events
        events += respond_to_wall(m)
    raise RuntimeError("the car cannot be pushed out of the walls")
