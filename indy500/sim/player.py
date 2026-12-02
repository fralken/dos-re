"""Rebuilt logic: what a contact with another car does to the player's own car
(original 0000:985E-9948 and 9949-9A69).

The contact tests work on the car records, the player's included (crash.py). After one, the
speeds of the player's record become the velocity of the real car, the steering and the yaw
get a random jolt, and a hard hit may damage the car. Names are interpretations (see
docs/indy500/notes.md).
"""
from indy500.sim.behaviour import abs16, distance, random
from indy500.sim.controls import REDRAW_MARK
from indy500.sim.crash import (CLOSING_SPEED, DIRECTION_ALONG, DIRECTION_SIDE, SEARCH, collide,
                   collide_near, pair_known)
from indy500.sim.fixed_math import angle_of, length, polar, signed
from indy500.sim.laps import PLAYER
from indy500.sim.suspension import TRACK_ANGLE
from indy500.sim.wall_response import (DAMAGE_FLAGS, HEADING, OPTIONS, SPEED, STEERING, VELOCITY_ANGLE,
                           VELOCITY_X, VELOCITY_Y, YAW_RATE)
from indy500.sim.cars import AHEAD, ANGLE_RATE, LATERAL_SPEED, NEXT, PREVIOUS, SPEED as RECORD_SPEED

RECORD_SPEED_ALONG = 0x99A0     # the speed of the record, set with the record (92DB)
DAMAGE_ENABLED = 2
PREVIOUS_YAW_RATE = 0x960A
CAMERA_SHAKE = (0x9590, 0x958E)
DAMAGE_TABLES = (0x152E, 0x1536)        # by the side of the hit, in the data segment
LIGHT_HIT, HARD_HIT = 0xFA, 0x258
EVENTS = (("event", 0x20), ("event", 0x24))
STEERING_LIMIT = 0xC80


def s16(value):
    return signed(value & 0xFFFF)


def jolt(m, limit, size, scale):
    """99CF-9A0E: a random signed amount, at most the word at limit shifted left by scale."""
    value = ((random(m) & size) - (size + 1) // 2) & 0xFFFF
    sign = 0xFFFF if value & 0x8000 else 0
    value = ((value ^ sign) - sign) & 0xFFFF
    bound = (m[limit] << scale) & 0xFFFF
    if value >= bound:
        value = bound
    return ((value ^ sign) - sign) & 0xFFFF


def response(m, car):
    """9949-9A69: the real car takes the speeds of its record after a contact.

    Return the calls of 4F52.
    """
    calls = []
    sideways = (m[car + LATERAL_SPEED] << 3) & 0xFFFF
    speed = length(m[car + RECORD_SPEED], sideways)
    m[SPEED] = speed
    angle = (angle_of(m[car + RECORD_SPEED], sideways) + m[TRACK_ANGLE]) & 0xFFFF
    m[VELOCITY_ANGLE] = angle
    x, y = polar(speed, angle)
    m[VELOCITY_X], m[VELOCITY_Y] = x, (-y) & 0xFFFF
    if m.data[OPTIONS] & DAMAGE_ENABLED:
        side = angle_of((-m[DIRECTION_ALONG]) & 0xFFFF, s16(m[DIRECTION_SIDE]) >> 4)
        side = (side + m[TRACK_ANGLE] - m[HEADING]) & 0xFFFF
        octant = (((side >> 8) + 0xF) & 0xFF) >> 5
        closing = m[CLOSING_SPEED]
        if closing >= LIGHT_HIT:
            table = DAMAGE_TABLES[1] if closing >= HARD_HIT else DAMAGE_TABLES[0]
            bits = m.data[table + octant]
            m.data[DAMAGE_FLAGS] |= bits
            if bits & 0x10:
                calls.append(EVENTS[0])
            calls.append(EVENTS[1])
    for target in CAMERA_SHAKE:
        m[target] = jolt(m, CLOSING_SPEED, 0x3FF, 1)
    m.add(STEERING, jolt(m, CLOSING_SPEED, 0xFFF, 3))
    if s16(m[STEERING]) > STEERING_LIMIT:
        m[STEERING] = STEERING_LIMIT
    if s16(m[STEERING]) < s16(0xF380):
        m[STEERING] = 0xF380
    m.add(YAW_RATE, (m[car + ANGLE_RATE] << 1) & 0xFFFF)
    m[PREVIOUS_YAW_RATE] = m[YAW_RATE]
    m[car + ANGLE_RATE] = 0
    return calls


def _bias(m, car, other, value):
    """98D2-98E8 and 9917-992B: the distance corrected by the speeds of the two records."""
    total = (value + m.data[other + 0xD] - m.data[car + 0xD] + 0x100) & 0xFFFF
    if (total ^ value) & 0x8000:
        return True, ((0xFFFF if total & 0x8000 else 0) << 1 & 0xFFFF) + 1 & 0xFFFF
    return False, value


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

    if s16(m[RECORD_SPEED_ALONG]) >= 0:
        other = car
        while True:
            other = m[other + NEXT]
            if other == car:
                break
            value = (-distance(m, car, other)) & 0xFFFF
            if value & 0x8000 or s16(value) >= SEARCH:
                break
            touch(collide, other, value)
        other = car
        while True:
            other = m[other + PREVIOUS]
            if other == car:
                break
            ahead = distance(m, car, other)
            if ahead & 0x8000:
                break
            value = (-ahead) & 0xFFFF
            if s16(value) <= -SEARCH:
                break
            touch(collide, other, value)
        return calls, effects
    m[car + RECORD_SPEED] = m[RECORD_SPEED_ALONG]
    other = car
    while True:
        other = m[other + NEXT]
        if other == car:
            break
        value = (-distance(m, car, other)) & 0xFFFF
        if value & 0x8000 or s16(value) >= 0x50:
            break
        changed, value = _bias(m, car, other, value)
        if not changed and s16(value) >= SEARCH:
            break
        touch(collide_near, other, value)
    other = car
    while True:
        other = m[other + PREVIOUS]
        if other == car:
            break
        ahead = distance(m, car, other)
        if ahead & 0x8000:
            break
        value = (-ahead) & 0xFFFF
        if s16(value) <= -0x50:
            break
        changed, value = _bias(m, car, other, value)
        if not changed and s16(value) <= -SEARCH:
            break
        touch(collide_near, other, value)
    m[car + RECORD_SPEED] = 0
    return calls, effects


LAP_FLAG, CROSSING = 0x95C6, 0x959E
REPLAY_FLAG = 0x0272            # byte: 1 while the cars are driven from their records
TRACK_ALONG, TRACK_LATERAL = 0x9592, 0x9594
RECORD_TARGET, RECORD_LEAN = 0x24, 0x0A
ORIGIN = 0x1B12


def sync_record(m):
    """92DB-93F3: the player's record takes the position and speeds of the real car."""
    from indy500.sim.cars import (ALONG, BEHIND, FIRST_CAR, FLAGS, LAPS_LEFT, LATERAL, LEADER, RACE_PLACE,
                      _swap)
    from indy500.sim.special import LAPS_DONE
    if m.data[REPLAY_FLAG] == 1:
        return
    car = PLAYER
    side = (m[TRACK_LATERAL] << 4) & 0xFFFF
    gap = (side - m[car + LATERAL]) & 0xFFFF
    m[car + LATERAL_SPEED] = gap
    if s16(gap) > 0x7D0 or s16(gap) < s16(0xF830):
        wanted = m[car + LATERAL]
    else:
        wanted = ((gap << 3) + m[car + LATERAL]) & 0xFFFF
    m[car + RECORD_TARGET] = wanted
    m[car + RECORD_LEAN] = (m[HEADING] - m[TRACK_ANGLE]) & 0xFFFF
    along = m[car + ALONG]
    new = (ORIGIN - m[TRACK_ALONG]) & 0xFFFF
    if new & 0x8000:
        new = (new + 0x9AB0) & 0xFFFF
    difference = (along - new) & 0xFFFF
    speed = (difference & 0xFF) << 8
    m[RECORD_SPEED_ALONG] = speed
    if difference & 0x8000:
        m[car + ALONG] = new
        speed = 0
    m[car + RECORD_SPEED] = speed
    if not m.data[LAP_FLAG] & 1:
        return
    speed = (-m[CROSSING]) & 0xFFFF
    low = (speed & 0xFF) << 8
    m[RECORD_SPEED_ALONG] = low
    if not speed & 0x8000:
        m[car + RECORD_SPEED] = low
        return
    m[car + RECORD_SPEED] = 0
    m.data[car + LAPS_LEFT] = (m.data[car + LAPS_LEFT] + 1) & 0xFF or 0xFF
    m.data[car + LAPS_DONE] = (m.data[car + LAPS_DONE] - 1) & 0xFF
    m[car + ALONG] = new
    if car == m[FIRST_CAR]:
        m[FIRST_CAR] = m[car + PREVIOUS]
        return
    counter = 0
    while True:
        counter += 1
        if counter > 100000:
            raise RuntimeError("the car lists do not close")
        other = m[car + NEXT]
        _swap(m, car, other)
        if (m[car + BEHIND] == other and m.data[car + LAPS_LEFT] >= m.data[other + LAPS_LEFT]
                and not m.data[other + FLAGS] & 1):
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
        if other == m[FIRST_CAR]:
            return
