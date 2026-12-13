"""The cars in the scene: which are near the player (7F8B), where they are on the screen (64F3) and which sprite of the near, the far and the mirror sets draws each one."""
from indy500.field.behaviour import distance
from indy500.field.special import PITS_END, PITS_START
from indy500.track import plane
from indy500.core.fixed_math import DWORD, SIGN, WORD, signed
from indy500.render3d.camera import SPRITE_UP
from indy500.render3d.common import MATRIX

# variables of the data segment used here
CAMERA_PITCH = 0x954A
CAMERA_LATERAL = 0x9550
SCENE_FLAGS = 0x957B
EYE_PITCH = 0x9922
EYE_X = 0x9924
EYE_Y = 0x9926
EYE_Z = 0x9928
VISIBLE_CARS = 0xA31E                   # the list of the cars to draw, right after the 33 records (replay/cars.LIST)
PIT_STRETCH = 0xA51E                    # byte: FFh while a car on the stretch of the pits is drawn at the steps 8223 and 826E: not in the mirrors


# --- the other cars (7F8B builds the list, 83B3 and 8440 draw one car) -----------------------------------------
CARS_PREVIOUS, CARS_NEXT, PLAYER = 0x02, 0x00, 0x9A5A


CAR_ALONG, CAR_LATERAL, CAR_ANGLE, CAR_COLOURS = 0x06, 0x08, 0x0A, 0x19
TAKEN_AWAY = -9000                            # a car with a lateral below this is not on the track (gameplay/rules.GONE is -10000)


CAMERA_HEADING, CAMERA_REFERENCE = 0x9548, 0x9552


DEPTH_THRESHOLDS, HEADING_THRESHOLDS, SCALE_POINTERS, COLUMN_ANGLES = 0x2527, 0x2553, 0x2513, 0x2865


RANGE = 2000                                  # the cars farther ahead or behind are not drawn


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
        if d < -RANGE & WORD:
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
    count, address, entries = m[VISIBLE_CARS], VISIBLE_CARS + 2, []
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
    offset = (signed(x - m[EYE_X]), signed(y - m[EYE_Y]), signed(z - m[EYE_Z]))

    def combine(addresses, shift):
        return signed(sum(signed(m[a]) * v for a, v in zip(addresses, offset)) >> shift)

    return combine(MATRIX["side"], 14), combine(SPRITE_UP, 13), combine(MATRIX["depth"], 14)


def car_point(m, x, y, z):
    """64F3: a point of the plane seen from the camera, with the matrix of 994E-9952 for the height;
    None if it is behind or too far to the side (the car is not in view)."""
    side, up, depth = _camera_numbers(m, x, y, z)
    if depth <= 0 or signed(depth << 1) <= abs(side) or signed(depth + 62) <= abs(side):
        return None
    column = divide_toward_zero(side * 160, depth)
    row = -divide_toward_zero(up * 62, depth)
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
    if depth == 0 or signed(depth << 1) <= abs(side) or signed(depth + 62) <= abs(side):
        return None
    column = divide_toward_zero(side * 36, depth)
    if m[EYE_PITCH] & 1:
        depth = signed(depth << 1)
    return CarPoint(depth, column, 0)


class MirrorSprite(tuple):
    """What to draw in a mirror: (groups, colours, column, mirror, scales)."""


MIRROR_DEPTHS, MIRROR_COLUMN_ANGLES, MIRROR_LIMIT = 0x25CF, 0x2B75, 800


def _size(m, table, depth, at_end, last, floor):
    """The size class of a car at `depth` (in fours): the first depth of the table (they decrease) that is not above it; past the end of the
    table (`at_end`) the class `last` at the depth `floor`. Return (the class, the scale tables at the fraction of the way to the depth before)."""
    size, address = 0, table
    while True:
        threshold = signed(m[address])
        address += 2
        if threshold <= depth:
            break
        size += 4
    if at_end(size, threshold):
        size, threshold, depth = last, floor, floor
        address -= 2
    address -= 4
    upper = (m[address] - threshold) & WORD
    fraction = ((16 * ((depth - threshold) & WORD)) // upper if upper else 0) & 0xFE
    return size, m[SCALE_POINTERS + fraction]


def _heading(m, heading, table, step):
    """The heading class (in fours, down from `step`) of a heading of 10 bits: the first angle of the table not above it; past half a turn the
    heading is the mirror image. Return (the class, the mirror flag)."""
    mirror = 0
    if heading >= 0x200:
        heading = 0x400 - heading
        mirror = WORD
    address = table
    while True:
        threshold = signed(m[address])
        address += 2
        if threshold <= heading:
            break
        step -= 4
    return step, mirror


def mirror_sprite(m, directory, car, angle, point):
    """8498-8552: the sprite of a car behind the camera for the mirrors, or None."""
    if not m.data[SCENE_FLAGS] & 1 or m.data[PIT_STRETCH] & 1:
        return None
    depth = point.depth
    if depth >= MIRROR_LIMIT:
        return None
    size, scales = _size(m, MIRROR_DEPTHS, depth, lambda size, threshold: threshold == 0, 36, 51)
    correction = signed(m[(MIRROR_COLUMN_ANGLES + 2 * point.column) & WORD])
    heading = ((((-(angle - m[CAMERA_HEADING])) + SIGN) & WORD) >> 6) - correction & 0x3FF
    step, mirror = _heading(m, heading, HEADING_THRESHOLDS, 60)
    index = (16 * size + step) // 4
    return MirrorSprite((directory[index], m[car + CAR_COLOURS], point.column, mirror, scales))


def car_sprite(m, directory, entry, mirrors=False):
    """83B3 and 8440-8497: what to draw for one car, as (groups, colours, column, row, mirror, scales),
    or None when the car is not in view. With `mirrors`, a car behind the camera gives a `MirrorSprite`."""
    _, car, along, lateral, angle = entry
    if signed(lateral) <= TAKEN_AWAY:
        return None
    colours = m[car + CAR_COLOURS]
    plane.track_to_plane(m, along, lateral)
    angle = (angle + m[plane.DIRECTION]) & WORD
    point = car_point(m, m[plane.X], m[plane.Y], m[plane.HEIGHT])
    if point is None and mirrors:
        behind = mirror_point(m, m[plane.X], m[plane.Y], m[plane.HEIGHT])
        return mirror_sprite(m, directory, car, angle, behind) if behind else None
    if point is None or point.depth >= 4000:
        return None
    size, scales = _size(m, DEPTH_THRESHOLDS, point.depth, lambda size, threshold: size > 80, 80, 65)
    correction = signed(m[(COLUMN_ANGLES + 2 * point.column) & WORD])
    heading = (((angle - m[CAMERA_HEADING]) & WORD) >> 6) - correction & 0x3FF
    step, mirror = _heading(m, heading, HEADING_THRESHOLDS, 60)
    index = (16 * size + step) // 4
    return directory[index], colours, point.column, point.row, mirror, scales


FAR_DEPTHS, FAR_HEADINGS_TABLE = 0x2575, 0x258D


def far_sprite(m, directory, entry):
    """8553: what to draw for one car when the camera is high (the far set of sprites): (groups, colours, column, row, mirror, scales), or None.
    Like `car_sprite` but with 11 sizes of 32 headings, and the heading is corrected for the camera looking down (85DC-85FC)."""
    _, car, along, lateral, angle = entry
    if signed(lateral) <= TAKEN_AWAY:
        return None
    colours = m[car + CAR_COLOURS]
    plane.track_to_plane(m, along, lateral)
    angle = (angle + m[plane.DIRECTION]) & WORD
    point = car_point(m, m[plane.X], m[plane.Y], m[plane.HEIGHT])
    if point is None or point.depth >= 4000:
        return None
    size, scales = _size(m, FAR_DEPTHS, point.depth, lambda size, threshold: size > 40, 40, 415)
    correction = signed(m[(COLUMN_ANGLES + 2 * point.column) & WORD])
    looking_down = 0 if signed(m[CAMERA_PITCH]) > 0 else min((-m[CAMERA_PITCH]) & WORD, 0x3FFF)
    scaled = (((0x3FFF - looking_down) * correction) << 2 & DWORD) >> 16
    heading = (((angle - m[CAMERA_HEADING]) & WORD) >> 6) - scaled & 0x3FF
    step, mirror = _heading(m, heading, FAR_HEADINGS_TABLE, 124)
    return directory[size * 8 + step // 4], colours, point.column, point.row, mirror, scales


START_ZONE, SECOND_ZONE, FIRST_LATERAL = 4110, 36980, 4800              # places on the lap and a lateral


PIT_ALONG = 8200                              # a camera before this place draws the third slot once more (8132, 818B, 81A8)


NEAR_DISTANCE = 200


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


MARKS_PITS = ("8223", "826E")                 # the two conditions that mark the cars on the stretch of the pits


def select(m, name, groups):
    """82D7-8328: the cars of the far and then of the near group that the condition `name` takes, each taken out of its group
    before it is drawn. The conditions 8223 and 826E clear PIT_STRETCH for each car they look at and set it to FFh for a car
    they take on the stretch of the pits; it is cleared when the step is over."""
    condition, marks = predicate(name), name in MARKS_PITS
    for group in groups:
        for entry in list(group):
            if marks:
                m.data[PIT_STRETCH] = 0
            if condition(entry):
                if marks and not PITS_START <= entry[2] < PITS_END:
                    m.data[PIT_STRETCH] = 0xFF
                group.remove(entry)
                yield entry
    m.data[PIT_STRETCH] = 0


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
