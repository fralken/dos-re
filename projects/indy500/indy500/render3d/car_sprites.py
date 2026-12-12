"""The cars in the scene: which are near the player (7F8B), where they are on the screen (64F3) and which sprite of the near, the far and the mirror sets draws each one."""
from indy500.field.behaviour import distance
from indy500.track import plane
from indy500.render3d.common import signed
from indy500.core.fixed_math import DWORD, SIGN, WORD

# variables of the data segment used here (the names that start with VAR_ are variables whose role is not studied)
CAMERA_PITCH = 0x954A
CAMERA_LATERAL = 0x9550
SCENE_FLAGS = 0x957B
EYE_PITCH = 0x9922
EYE_X = 0x9924
EYE_Y = 0x9926
EYE_Z = 0x9928
VAR_A31E = 0xA31E
VAR_A51E = 0xA51E


# --- the other cars (7F8B builds the list, 83B3 and 8440 draw one car) -----------------------------------------
CARS_PREVIOUS, CARS_NEXT, PLAYER = 0x02, 0x00, 0x9A5A


CAR_ALONG, CAR_LATERAL, CAR_ANGLE, CAR_COLOURS = 0x06, 0x08, 0x0A, 0x19


CAMERA_HEADING, CAMERA_REFERENCE = 0x9548, 0x9552


DEPTH_THRESHOLDS, HEADING_THRESHOLDS, SCALE_POINTERS, COLUMN_ANGLES = 0x2527, 0x2553, 0x2513, 0x2865


RANGE = 0x7D0


def visible_cars(m):
    """7F8B: the cars ahead (by the list of the previous ones) and behind, as (distance, car, along,
    lateral, angle), the farthest first in each group, as the game keeps them at A31E."""
    ahead_limit, behind_limit = (8, 4) if signed(m[CAMERA_HEADING] - m[CAMERA_REFERENCE] + 0x4000) >= 0 else (7, 7)
    ahead, behind = [], []
    car = PLAYER
    while len(ahead) < ahead_limit:
        car = m[car + CARS_PREVIOUS]
        if car == PLAYER:
            break
        d = distance(m, PLAYER, car)
        if d >= RANGE:
            break
        ahead.append((d, car))
    car = PLAYER
    while len(behind) < behind_limit:
        car = m[car + CARS_NEXT]
        if car == PLAYER:
            break
        d = (distance(m, PLAYER, car) - 1) & WORD
        if d < 0xF830:
            break
        behind.append((d, car))
    entries = []
    for d, car in reversed(ahead):
        entries.append((d, car, m[car + CAR_ALONG], m[car + CAR_LATERAL], m[car + CAR_ANGLE]))
    for d, car in reversed(behind):
        entries.append((d, car, m[car + CAR_ALONG], m[car + CAR_LATERAL], m[car + CAR_ANGLE]))
    return entries


def listed_cars(m):
    """The cars as a list at A31E that something else made (the replay's AFBF): (distance, car, along, lateral, angle), the farthest first."""
    count, address, entries = m[VAR_A31E], 0xA320, []
    for _ in range(count):
        entries.append(tuple(m[address + 2 * k] for k in range(5)))
        address += 10
    return entries


class CarPoint:
    """The record of 64F3: depth, and the offsets of the sprite from the centre of the view."""
    def __init__(self, depth, column, row):
        self.depth, self.column, self.row = depth, column, row


def divide_toward_zero(number, divisor):
    quotient = abs(number) // abs(divisor)
    return -quotient if (number < 0) != (divisor < 0) else quotient


def _camera_numbers(m, x, y, z):
    """The side, the height and the depth of a point of the plane in the camera (64F3-658E)."""
    cx, di, si = signed(x - m[EYE_X]), signed(y - m[EYE_Y]), signed(z - m[EYE_Z])

    def combine(addresses, shift):
        total = sum(signed(m[a]) * v for a, v in zip(addresses, (cx, di, si)))
        return signed(total >> shift)

    return (combine((0x993E, 0x9944, 0x994A), 14), combine((0x994E, 0x9950, 0x9952), 13),
            combine((0x993C, 0x9942, 0x9948), 14))


def car_point(m, x, y, z):
    """64F3: a point of the plane seen from the camera, with the matrix of 994E-9952 for the height;
    None if it is behind or too far to the side (the car is not in view)."""
    side, up, depth = _camera_numbers(m, x, y, z)
    if depth <= 0 or signed(depth << 1) <= abs(side) or signed(depth + 0x3E) <= abs(side):
        return None
    column = divide_toward_zero(side * 0xA0, depth)
    row = -divide_toward_zero(up * 0x3E, depth)
    if m[EYE_PITCH] & 1:
        depth = signed(depth << 1)
    return CarPoint(depth, column, row)


def mirror_point(m, x, y, z):
    """65DD-661F: a point behind the camera as the mirror sees it: the same test with half the side, the column
    scaled by 36 instead of 160, the row 0. None if the point is not behind or not in the mirror."""
    side, _, depth = _camera_numbers(m, x, y, z)
    if depth >= 0:
        return None
    depth = -depth
    side >>= 1
    if depth == 0 or signed(depth << 1) <= abs(side) or signed(depth + 0x3E) <= abs(side):
        return None
    column = divide_toward_zero(side * 0x24, depth)
    if m[EYE_PITCH] & 1:
        depth = signed(depth << 1)
    return CarPoint(depth, column, 0)


class MirrorSprite(tuple):
    """What to draw in a mirror: (groups, colours, column, mirror, scales)."""


MIRROR_DEPTHS, MIRROR_COLUMN_ANGLES, MIRROR_LIMIT = 0x25CF, 0x2B75, 0x320


def mirror_sprite(m, directory, car, angle, point):
    """8498-8552: the sprite of a car behind the camera for the mirrors, or None."""
    if not m.data[SCENE_FLAGS] & 1 or m.data[VAR_A51E] & 1:
        return None
    depth = point.depth
    if depth >= MIRROR_LIMIT:
        return None
    cx, address = 0, MIRROR_DEPTHS
    while True:
        value = signed(m[address])
        address += 2
        if value <= depth:
            break
        cx += 4
    if value == 0:                               # the end of the table
        cx, value, depth = 0x24, 0x33, 0x33
        address -= 2
    address -= 4
    upper = (m[address] - value) & WORD
    fraction = ((0x10 * ((depth - value) & WORD)) // upper if upper else 0) & 0xFE
    scales = m[SCALE_POINTERS + fraction]
    correction = signed(m[(MIRROR_COLUMN_ANGLES + 2 * point.column) & WORD])
    heading = ((((-(angle - m[CAMERA_HEADING])) + SIGN) & WORD) >> 6) - correction & 0x3FF
    mirror = 0
    if heading >= 0x200:
        heading = 0x400 - heading
        mirror = WORD
    step, address = 0x3C, HEADING_THRESHOLDS
    while True:
        threshold = signed(m[address])
        address += 2
        if threshold <= heading:
            break
        step -= 4
    index = (0x10 * cx + step) // 4
    return MirrorSprite((directory[index], m[car + CAR_COLOURS], point.column, mirror, scales))


def car_sprite(m, directory, entry, mirrors=False):
    """83B3 and 8440-8497: what to draw for one car, as (groups, colours, column, row, mirror, scales),
    or None when the car is not in view. With `mirrors`, a car behind the camera gives a `MirrorSprite`."""
    _, car, along, lateral, angle = entry
    if signed(lateral) <= signed(0xDCD8):
        return None
    colours = m[car + CAR_COLOURS]
    plane.track_to_plane(m, along, lateral)
    angle = (angle + m[plane.DIRECTION]) & WORD
    point = car_point(m, m[plane.X], m[plane.Y], m[plane.HEIGHT])
    if point is None and mirrors:
        behind = mirror_point(m, m[plane.X], m[plane.Y], m[plane.HEIGHT])
        return mirror_sprite(m, directory, car, angle, behind) if behind else None
    if point is None or point.depth >= 0xFA0:
        return None
    depth = point.depth
    cx, address = 0, DEPTH_THRESHOLDS
    while True:                                  # the first threshold not above the depth
        threshold = signed(m[address])
        address += 2
        if threshold <= depth:
            break
        cx += 4
    if cx > 0x50:
        cx, threshold, depth = 0x50, 0x41, 0x41
        address -= 2
    address -= 4
    upper = (m[address] - threshold) & WORD
    fraction = ((0x10 * ((depth - threshold) & WORD)) // upper if upper else 0) & 0xFE
    scales = m[SCALE_POINTERS + fraction]
    correction = signed(m[(COLUMN_ANGLES + 2 * point.column) & WORD])
    heading = (((angle - m[CAMERA_HEADING]) & WORD) >> 6) - correction & 0x3FF
    mirror = 0
    if heading >= 0x200:
        heading = 0x400 - heading
        mirror = WORD
    step, address = 0x3C, HEADING_THRESHOLDS
    while True:
        threshold = signed(m[address])
        address += 2
        if threshold <= heading:
            break
        step -= 4
    index = (0x10 * cx + step) // 4
    return directory[index], colours, point.column, point.row, mirror, scales


FAR_DEPTHS, FAR_HEADINGS_TABLE = 0x2575, 0x258D


def far_sprite(m, directory, entry):
    """8553: what to draw for one car when the camera is high (the far set of sprites): (groups, colours, column, row, mirror, scales), or None.
    Like `car_sprite` but with 11 sizes of 32 headings, and the heading is corrected for the camera looking down (85DC-85FC)."""
    _, car, along, lateral, angle = entry
    if signed(lateral) <= signed(0xDCD8):
        return None
    colours = m[car + CAR_COLOURS]
    plane.track_to_plane(m, along, lateral)
    angle = (angle + m[plane.DIRECTION]) & WORD
    point = car_point(m, m[plane.X], m[plane.Y], m[plane.HEIGHT])
    if point is None or point.depth >= 0xFA0:
        return None
    depth, cx, address = point.depth, 0, FAR_DEPTHS
    while True:
        threshold = signed(m[address])
        address += 2
        if threshold <= depth:
            break
        cx += 4
    if cx > 0x28:
        cx, threshold, depth = 0x28, 0x19F, 0x19F
        address -= 2
    address -= 4
    upper = (m[address] - threshold) & WORD
    fraction = ((0x10 * ((depth - threshold) & WORD)) // upper if upper else 0) & 0xFE
    scales = m[SCALE_POINTERS + fraction]
    correction = signed(m[(COLUMN_ANGLES + 2 * point.column) & WORD])
    looking_down = 0 if signed(m[CAMERA_PITCH]) > 0 else min((-m[CAMERA_PITCH]) & WORD, 0x3FFF)
    scaled = (((0x3FFF - looking_down) * correction) << 2 & DWORD) >> 16
    heading = (((angle - m[CAMERA_HEADING]) & WORD) >> 6) - scaled & 0x3FF
    mirror = 0
    if heading >= 0x200:
        heading = 0x400 - heading
        mirror = WORD
    step, address = 0x7C, FAR_HEADINGS_TABLE
    while True:
        threshold = signed(m[address])
        address += 2
        if threshold <= heading:
            break
        step -= 4
    return directory[cx * 8 + step // 4], colours, point.column, point.row, mirror, scales


START_ZONE, SECOND_ZONE, FIRST_LATERAL = 0x100E, 0x9074, 0x12C0


FAR_LATERAL, PIT_ALONG = 0x91AA, 0x2008


NEAR_DISTANCE = 0xC8


def car_zone(entry):
    return entry[2], signed(entry[3])


def always(entry):
    return True


def predicate(name):
    """The conditions 81D6-82C7 that choose which cars to draw at a step of the order."""
    def lateral_low(entry):
        return car_zone(entry)[1] < FIRST_LATERAL
    table = {
        "81D6": lambda e: lateral_low(e) and e[2] < START_ZONE,
        "81EE": lateral_low,
        "8202": lambda e: lateral_low(e) and START_ZONE <= e[2] < SECOND_ZONE,
        "8223": lateral_low,
        "8255": lambda e: lateral_low(e) and SECOND_ZONE < e[2],
        "826E": lambda e: not lateral_low(e),
        "82A0": lambda e: e[2] < START_ZONE,
        "82AF": lambda e: START_ZONE <= e[2] < SECOND_ZONE,
        "82C7": lambda e: SECOND_ZONE < e[2],
        "81CB": always,
    }
    return table[name]


def sort_cars(m, entries):
    """801F-80E9: the cars farther than C8h (ahead or behind) in one group, the near ones in the other,
    the near ones with the farthest first by the distance plus half the lateral difference."""
    far, near = [], []
    for entry in entries:
        d = signed(entry[0])
        (far if d > NEAR_DISTANCE or d < -NEAR_DISTANCE else near).append(entry)
    def key(entry):
        lateral = (signed(entry[3]) >> 4) - signed(m[CAMERA_LATERAL])
        return abs(signed(entry[0])) + (abs(lateral) >> 1)
    near.sort(key=key, reverse=True)
    return far, near
