"""Rebuilt logic: what a contact with another car does to the player's own car
(original 0000:985E-9948 and 9949-9A69).

The contact tests work on the car records, the player's included (crash.py). After one, the
speeds of the player's record become the velocity of the real car, the steering and the yaw
get a random jolt, and a hard hit may damage the car. Names are interpretations (see
docs/README.md).
"""
from indy500.field.behaviour import distance, random
from indy500.field.crash import cars_near, SPEED_HIGH, CLOSING_SPEED, DIRECTION_ALONG, DIRECTION_SIDE, SEARCH, collide, collide_near, pair_known
from indy500.core.fixed_math import SIGN, WORD, angle_of, length, polar, signed
from indy500.race.laps import PLAYER
from indy500.core.car_state import TRACK_ANGLE
from indy500.core.car_state import DAMAGE_FLAGS, HEADING, OPTIONS, SPEED, STEERING, VELOCITY_ANGLE, VELOCITY_X, VELOCITY_Y, YAW_RATE
from indy500.field.cars import AHEAD, ANGLE_RATE, LATERAL_SPEED, NEXT, PREVIOUS, SPEED as RECORD_SPEED
from indy500.field.cars import ALONG, BEHIND, FIRST_CAR, FLAGS, LAPS_LEFT, LATERAL, LEADER, RACE_PLACE, _swap
from indy500.field.special import LAPS_DONE

RECORD_SPEED_ALONG = 0x99A0     # the speed of the record, set with the record (92DB)
DAMAGE_ENABLED = 2
PREVIOUS_YAW_RATE = 0x960A
CAMERA_SHAKE = (0x9590, 0x958E)
DAMAGE_TABLES = (0x152E, 0x1536)        # by the side of the hit, in the data segment
LIGHT_HIT, HARD_HIT = 250, 600
EVENTS = (("event", 0x20), ("event", 0x24))
STEERING_LIMIT = 3200


def jolt(m, limit, size, scale):
    """99CF-9A0E: a random signed amount, at most the word at limit shifted left by scale."""
    value = ((random(m) & size) - (size + 1) // 2) & WORD
    sign = WORD if value & SIGN else 0
    value = ((value ^ sign) - sign) & WORD
    bound = (m[limit] << scale) & WORD
    if value >= bound:
        value = bound
    return ((value ^ sign) - sign) & WORD


def response(m, car):
    """9949-9A69: the real car takes the speeds of its record after a contact.

    Return the calls of 4F52.
    """
    calls = []
    sideways = (m[car + LATERAL_SPEED] << 3) & WORD
    speed = length(m[car + RECORD_SPEED], sideways)
    m[SPEED] = speed
    angle = (angle_of(m[car + RECORD_SPEED], sideways) + m[TRACK_ANGLE]) & WORD
    m[VELOCITY_ANGLE] = angle
    x, y = polar(speed, angle)
    m[VELOCITY_X], m[VELOCITY_Y] = x, (-y) & WORD
    if m.data[OPTIONS] & DAMAGE_ENABLED:
        side = angle_of((-m[DIRECTION_ALONG]) & WORD, signed(m[DIRECTION_SIDE]) >> 4)
        side = (side + m[TRACK_ANGLE] - m[HEADING]) & WORD
        octant = (((side >> 8) + 15) & 0xFF) >> 5
        closing = m[CLOSING_SPEED]
        if closing >= LIGHT_HIT:
            table = DAMAGE_TABLES[1] if closing >= HARD_HIT else DAMAGE_TABLES[0]
            bits = m.data[table + octant]
            m.data[DAMAGE_FLAGS] |= bits
            if bits & 0x10:
                calls.append(EVENTS[0])
            calls.append(EVENTS[1])
    for target in CAMERA_SHAKE:
        m[target] = jolt(m, CLOSING_SPEED, 1023, 1)
    m.add(STEERING, jolt(m, CLOSING_SPEED, 4095, 3))
    if signed(m[STEERING]) > STEERING_LIMIT:
        m[STEERING] = STEERING_LIMIT
    if signed(m[STEERING]) < signed(0xF380):
        m[STEERING] = 0xF380
    m.add(YAW_RATE, m[car + ANGLE_RATE] << 1)
    m[PREVIOUS_YAW_RATE] = m[YAW_RATE]
    m[car + ANGLE_RATE] = 0
    return calls


def _bias(m, car, other, value):
    """98D2-98E8 and 9917-992B: the distance corrected by the speeds of the two records; (True, 1 or -1) if the correction changes its sign."""
    after = (value + m.data[other + SPEED_HIGH] - m.data[car + SPEED_HIGH] + 256) & WORD
    if (after ^ value) & SIGN:
        return True, WORD if after & SIGN else 1
    return False, value


NEAR = 80                                   # how far the moving record looks for cars


def contacts(m):
    """985E-9948: the contacts of the player's record with the cars around it.

    Return (calls of 4F52, argument lists of the effect routine C8D1).
    """
    car = PLAYER
    calls, effects = [], []

    def touch(test, other, value):
        if pair_known(m, car, other):
            return
        touching, found = test(m, car, other, value)
        effects.extend(found)
        if touching:
            calls.extend(response(m, car))

    if signed(m[RECORD_SPEED_ALONG]) >= 0:          # the plain test of the field
        for link in (NEXT, PREVIOUS):
            for other, value in cars_near(m, car, link, SEARCH):
                touch(collide, other, value)
        return calls, effects
    m[car + RECORD_SPEED] = m[RECORD_SPEED_ALONG]   # otherwise the distances are corrected by the speeds of the records
    for link in (NEXT, PREVIOUS):
        for other, value in cars_near(m, car, link, NEAR):
            changed, value = _bias(m, car, other, value)
            if not changed and (signed(value) >= SEARCH if link == NEXT else signed(value) <= -SEARCH):
                break
            touch(collide_near, other, value)
    m[car + RECORD_SPEED] = 0
    return calls, effects


LAP_FLAG, CROSSING = 0x95C6, 0x959E
REPLAY_FLAG = 0x0272            # byte: 1 while the cars are driven from their records
TRACK_ALONG, TRACK_LATERAL = 0x9592, 0x9594
RECORD_TARGET, RECORD_LEAN = 0x24, 0x0A
ORIGIN, LAP_LENGTH = 6930, 39600


def sync_record(m):
    """92DB-93F3: the player's record takes the position and speeds of the real car."""
    if m.data[REPLAY_FLAG] == 1:
        return
    _follow_across(m, PLAYER)
    along = _follow_along(m, PLAYER)
    if m.data[LAP_FLAG] & 1:
        _cross_line(m, PLAYER, along)


def _follow_across(m, car):
    """The lateral speed of the record is the gap to the real car; it aims at eight gaps on (or stays where it is if the gap is over 2000)."""
    gap = (m[TRACK_LATERAL] << 4) - m[car + LATERAL]
    m[car + LATERAL_SPEED] = gap
    if abs(signed(gap)) > 2000:
        m[car + RECORD_TARGET] = m[car + LATERAL]
    else:
        m[car + RECORD_TARGET] = (gap << 3) + m[car + LATERAL]
    m[car + RECORD_LEAN] = m[HEADING] - m[TRACK_ANGLE]


def _follow_along(m, car):
    """The speed of the record along the lap is the step to the real car's place (the low byte of the gap, times 256); a record that would go
    backwards is put at the place and stands. Return the place of the real car (counted backwards from ORIGIN, as the records count)."""
    along = (ORIGIN - m[TRACK_ALONG]) & WORD
    if along & SIGN:
        along = (along + LAP_LENGTH) & WORD
    difference = (m[car + ALONG] - along) & WORD
    speed = (difference & 0xFF) << 8
    m[RECORD_SPEED_ALONG] = speed
    if difference & SIGN:
        m[car + ALONG] = along
        speed = 0
    m[car + RECORD_SPEED] = speed
    return along


def _cross_line(m, car, along):
    """The real car crossed the line in this step: the speed is the movement across it; if it went forward, the record counts the lap and moves
    up the race order past the cars it has caught."""
    speed = -m[CROSSING] & WORD
    low = (speed & 0xFF) << 8
    m[RECORD_SPEED_ALONG] = low
    if not speed & SIGN:
        m[car + RECORD_SPEED] = low
        return
    m[car + RECORD_SPEED] = 0
    m.data[car + LAPS_LEFT] = (m.data[car + LAPS_LEFT] + 1) & 0xFF or 0xFF
    m.data[car + LAPS_DONE] = (m.data[car + LAPS_DONE] - 1) & 0xFF
    m[car + ALONG] = along
    if car == m[FIRST_CAR]:
        m[FIRST_CAR] = m[car + PREVIOUS]
        return
    for _ in range(100000):
        other = m[car + NEXT]
        _swap(m, car, other)
        if (m[car + BEHIND] == other and m.data[car + LAPS_LEFT] >= m.data[other + LAPS_LEFT]
                and not m.data[other + FLAGS] & 1):
            _pass(m, car, other)
        if other == m[FIRST_CAR]:
            return
    raise RuntimeError("the car lists do not close")


def _pass(m, car, other):
    """The car takes the place of the one ahead of it in the race order (the list BEHIND/AHEAD) and the player's place goes up by one."""
    m.add(RACE_PLACE, -1)
    behind = m[other + BEHIND]
    if behind:
        m[behind + AHEAD] = car
    m[car + BEHIND] = behind
    ahead = m[car + AHEAD]
    m[other + AHEAD] = ahead
    m[other + BEHIND] = car
    m[car + AHEAD] = other
    if ahead:
        m[ahead + BEHIND] = other
    else:
        m[LEADER] = other
