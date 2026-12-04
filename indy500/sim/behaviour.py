"""Rebuilt logic: how a car in the field chooses where to drive (original 0000:8A66-8C33,
910E-91FF, 9200-9299, 93F4-9413 and 6056-607B).

Every car has three lanes and a target lateral position taken from the lane it follows. The
routine looks at the cars around it, notes which lanes are blocked and how hard it is pressed
from behind, and returns the lateral position to steer toward (cars.steer). Names are
interpretations (see docs/indy500/notes.md).

Left out: what follows an incident (the original jumps to 9614 through 9C68).
"""
from indy500.sim.cars import (ACCELERATION, ALONG, CHANGING, COUNTDOWN, LATERAL, NEXT, PREVIOUS,
                  SPEED, TARGET, _BANKED)
from indy500.core.fixed_math import STACK_SEGMENT, _table, signed

LANE, WANTED_LANE = 0x21, 0x20          # bytes: 0, 2 or 4
CHANCE_COUNTER = 0x35                   # byte, counts steps between two chances of an incident
ANGLE_RATE = 0x10
RANDOM_BASE, RANDOM_FIRST, RANDOM_SECOND = 0x98A0, 0x98A0 + 0x6E, 0x98A0 + 0x70
LIMIT_LOW, LIMIT_HIGH = 0x9A42, 0x9A44      # lateral range left free by the other cars
PRESSURE = 0x9A3A                       # three words, by lane 4, 2, 0 (lane 0 first)
BLOCKED, COUNT = 0xA519, 0xA51A         # scratch: lanes still free (bits), cars left to look at
LANE_SIZE = 0x340                       # lateral distance within which a car blocks a lane
LANE_TABLES = (0x53B0, 0x561C, 0x5888)  # in the stack segment: lateral of each lane
INNER, OUTER = 0x5AF4, 0x5D60           # in the stack segment: lateral limits of the track
LANE_MASKS, LANE_FREE, LANE_SOURCE = 0x2C0B, 0x2C11, 0x2C05      # in the data segment
NEAR, FAR, CLOSE = 0xB4, 0x3E8, 0x5A
PRESSURE_LIMIT = 0x708
INCIDENT_BASE = 0x9C                    # -100, added to a random number below 512

_STACK_WORDS = _table(STACK_SEGMENT, 0, 0x5C00, "H")      # the part held by the file


class Incident(Exception):
    """The car has had an incident: the original goes on with 9C68 and 9614."""


def stack_word(base, index):
    """A word of the stack segment at base + index (both even)."""
    address = ((base + index) & 0xFFFF) >> 1
    if address >= len(_STACK_WORDS):
        raise OverflowError("outside the tables")
    return _STACK_WORDS[address]


def random(m):
    """6056: a lagged additive generator over 54 words; return the new number."""
    first, second = m[RANDOM_FIRST], m[RANDOM_SECOND]
    value = (m[RANDOM_BASE + first] + m[RANDOM_BASE + second]) & 0xFFFF
    m[RANDOM_BASE + second] = value
    for address in (RANDOM_FIRST, RANDOM_SECOND):
        m[address] = (m[address] - 2) & 0xFFFF
        if m[address] & 0x8000:
            m[address] = 0x6C
    return value


def distance(m, car, other):
    """93F4: signed distance between two cars along the lap, as ALONG * 2 and wrapped."""
    return distance_between(m[car + ALONG], m[other + ALONG])


def distance_between(first, second):
    """93FA: the same for two values of ALONG."""
    value = ((first >> 1) - (second >> 1)) & 0xFFFF
    mask = 0xFFFF if value & 0x8000 else 0
    value = ((value ^ mask) - mask) & 0xFFFF
    if signed(value) >= 0x26AC:
        value = (value - 0x4D58) & 0xFFFF
    value = ((value ^ mask) - mask) & 0xFFFF
    return (value << 1) & 0xFFFF


def abs16(value):
    """cwd / xor / sub."""
    mask = 0xFFFF if value & 0x8000 else 0
    return ((value ^ mask) - mask) & 0xFFFF


def _next(m):
    """dec byte [A51A]: count one car looked at; False when the three are done."""
    m.data[COUNT] = (m.data[COUNT] - 1) & 0xFF
    return bool(m.data[COUNT])


def blocked_lanes(m, car, index):
    """910E: set the free range of lateral positions and return the lanes still free.

    The result is what the original leaves in BX: the free lanes (bits 0 to 2, lane 4 being
    bit 0) combined with the low byte of the mask of the lane the car is in.
    """
    m[LIMIT_LOW] = stack_word(INNER, index)
    m[LIMIT_HIGH] = stack_word(OUTER, index)
    free = 7
    other = m[car + PREVIOUS]
    m.data[COUNT] = 3
    while other != car:                         # the cars behind
        ahead = distance(m, car, other)
        if ahead >= NEAR:
            break
        counted = True
        if ahead >= CLOSE:
            slower = (m[car + SPEED] - m[other + SPEED]) & 0xFFFF
            counted = not (slower & 0x8000 or (slower >> 4) < ahead)
        if counted and m[other + 0x26] != 0x9614:    # a crashed car does not count
            where = m[other + TARGET]
            if m[other + LATERAL] < m[car + LATERAL]:
                where = (where + LANE_SIZE) & 0xFFFF
                if where >= m[LIMIT_LOW]:
                    m[LIMIT_LOW] = where
            else:
                where = (where - LANE_SIZE) & 0xFFFF
                if where < m[LIMIT_HIGH]:
                    m[LIMIT_HIGH] = where
        other = m[other + PREVIOUS]
        if not _next(m):
            break
    other = m[car + NEXT]
    m.data[COUNT] = 3
    while other != car:                         # the cars ahead
        ahead = (distance(m, car, other) - 1) & 0xFFFF
        if ahead < 0xFF4C:
            break
        counted = True
        if ahead < 0xFFA6:
            faster = (m[car + SPEED] - m[other + SPEED]) & 0xFFFF
            counted = bool(faster & 0x8000) and ((signed(faster) >> 4) & 0xFFFF) < ahead
        if counted:
            where = m[other + TARGET]
            for base, keep in zip(LANE_TABLES, (3, 5, 6)):
                if abs16((stack_word(base, index) - where) & 0xFFFF) < LANE_SIZE:
                    free &= keep
        other = m[other + NEXT]
        if not _next(m):
            break
    m[BLOCKED] = free
    return free | m[LANE_MASKS + m.data[car + LANE]] & 0xFF


def pressure_from_behind(m, car, index):
    """9200: for each lane, how hard the cars close behind press on it."""
    for lane in range(3):
        m[PRESSURE + 2 * lane] = 0
    other = m[car + PREVIOUS]
    m.data[COUNT] = 3
    while other != car:
        ahead = distance(m, car, other)
        if ahead >= FAR:
            return
        speed = (m[car + SPEED] - m[other + SPEED]) & 0xFFFF
        urge = (((NEAR - ahead) & 0xFFFF) << 2) & 0xFFFF
        if signed(urge) + signed(speed) > 0:
            force = min((urge + speed) & 0xFFFF, PRESSURE_LIMIT)
            where = m[other + TARGET]
            for base, word in zip(LANE_TABLES, (PRESSURE, PRESSURE + 2, PRESSURE + 4)):
                if abs16((stack_word(base, index) - where) & 0xFFFF) < LANE_SIZE \
                        and force >= m[word]:
                    m[word] = force
        other = m[other + PREVIOUS]
        if not _next(m):
            return


def lane_taken(m, lane, wanted):
    """Whether the lane's mask holds any of the wanted bits."""
    return bool(m[LANE_MASKS + lane] & wanted)


def drive(m, car):
    """8A66-8C33: return the lateral position to steer to; ACCELERATION is set too.

    Raises Incident after the part of 8A66 that precedes the call of 9C68.
    """
    m.data[car + CHANCE_COUNTER] = (m.data[car + CHANCE_COUNTER] - 1) & 0xFF
    if not m.data[car + CHANCE_COUNTER]:
        m.data[car + CHANCE_COUNTER] = 0x10
        banking = (-_BANKED[m.data[car + ALONG + 1]]) & 0xFF
        chance = ((banking - 0x100 if banking & 0x80 else banking) << 4) + 2 & 0xFFFF
        if random(m) <= chance:
            change = ((random(m) & 0x1FF) + 0xFF9C) & 0xFFFF
            m.add(car + ANGLE_RATE, change)
            raise Incident
    return follow_lanes(m, car)


def follow_lanes(m, car):
    """8AA7-8C33: the part of the behaviour that follows the lanes."""
    along = m[car + ALONG] - (m[car + SPEED] >> 4)
    if along < 0:
        along += 0x9AB0
    index = (along >> 7) << 1
    m[car + ACCELERATION] = (m[car + CHANGING] - m.data[car + COUNTDOWN]) & 0xFFFF
    mask = blocked_lanes(m, car, index)
    pressure_from_behind(m, car, index)
    lane = m.data[car + LANE]
    free = mask & m[LANE_FREE + lane]
    weight = m[PRESSURE + lane]
    taken = m[LANE_MASKS + lane]
    for word, choice, bit in ((PRESSURE + 4, 4, 1), (PRESSURE + 2, 2, 2), (PRESSURE, 0, 4)):
        carry, free = free & 1, free >> 1
        if carry and not weight < m[word]:
            if weight != m[word]:
                taken = 0
            weight, lane, taken = m[word], choice, taken | bit
    lane = _choose_lane(m, car, taken)
    m.data[car + LANE] = lane
    m[car + ACCELERATION] = (m[car + ACCELERATION] - m[PRESSURE + lane]) & 0xFFFF
    target = stack_word(m[LANE_SOURCE + lane], index)
    if m[LIMIT_LOW] <= target < m[LIMIT_HIGH]:
        return target
    m[car + ACCELERATION] = (m[car + ACCELERATION] + m[PRESSURE + lane]) & 0xFFFF
    if target < m[LIMIT_LOW]:
        edge = m[LIMIT_LOW]
        if edge >= m[LIMIT_HIGH]:
            edge = _squeezed(m)
    else:
        edge = m[LIMIT_HIGH]
        if edge < m[LIMIT_LOW]:
            edge = _squeezed(m)
    return _nearest_lane(m, car, index, edge)


def _choose_lane(m, car, taken):
    """8B2C-8B7C: the wanted lane if it fits, else the middle one, else a random order."""
    wanted = m.data[car + WANTED_LANE]
    if m[LANE_MASKS + wanted] & taken:
        return wanted
    if m[LANE_MASKS + 2] & taken:
        return 2
    for lane in ((0, 4) if random(m) & 1 else (4, 0)):
        if m[LANE_MASKS + lane] & taken:
            return lane
    return m.data[car + LANE]


def _squeezed(m):
    """8C02-8C33: no room at all: every lane takes the greatest pressure, doubled."""
    value = max(m[PRESSURE], m[PRESSURE + 2], m[PRESSURE + 4])
    value = min((value << 1) & 0xFFFF, PRESSURE_LIMIT) if ((value << 1) & 0xFFFF) < \
        PRESSURE_LIMIT else PRESSURE_LIMIT
    for word in (PRESSURE, PRESSURE + 2, PRESSURE + 4):
        m[word] = value
    return ((m[LIMIT_LOW] + m[LIMIT_HIGH]) & 0xFFFF) >> 1


def _nearest_lane(m, car, index, wanted):
    """8BBB-8C01: the lane whose lateral position is nearest to the one wanted."""
    best, lane = None, 0
    for number, base in zip((0, 2, 4), LANE_TABLES):
        gap = abs16((stack_word(base, index) - wanted) & 0xFFFF)
        if best is None or gap < best:
            best, lane = gap, number
    m[car + ACCELERATION] = (m[car + ACCELERATION] - m[PRESSURE + lane]) & 0xFFFF
    m.data[car + LANE] = lane
    return wanted
