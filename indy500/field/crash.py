"""Rebuilt logic: contacts between the cars of the field and the start of a crash
(original 0000:981A-9848, 9A6A-9C67 and 9C68-9CBE).

Two cars that touch exchange speed along and across the track; a hard hit also sends one of
them into the crash behaviour (9614). The graphical effect of a hit (C8D1) is not rebuilt: the
routines return the arguments it is called with. Names are interpretations (see
docs/indy500/notes.md).

The player's record is a car like the others here; what the game does to the player's own car
after a contact (985E and 9949) is not part of this module.
"""
from indy500.field.behaviour import abs16, distance
from indy500.track.tables import stack_word
from indy500.field.cars import ANGLE, ANGLE_RATE, ALONG, DRAG, LATERAL, LATERAL_ACCELERATION, LATERAL_SPEED, NEXT, PREVIOUS, SPEED, TARGET, _BANKED, _BANK_PULL, _ROLL_DRAG
from indy500.core.fixed_math import polar, signed
from indy500.race.laps import PLAYER
from indy500.field.special import CRASH, ON_ROUTE, REASON, leave_queue

PAIR_COUNT, PAIRS, PAIR_LIMIT = 0x99AE, 0x99B0, 0x20
CLOSING_SPEED = 0x99AA          # of the two cars, from their relative speeds
DIRECTION_SIDE, DIRECTION_ALONG = 0x99A4, 0x99A2
SHARE_ALONG, SHARE_ACROSS = 0x99A6, 0x99A8
CRASHED = 0x99AC                # head of the list of crashed cars
CRASHED_NEXT = 0x32
CAMERA_QUEUE, CAMERA_TIME = 0x2F42, 0x12C
CRASH_FLAG, PIT_OPEN = 0xA51D, 0xA51C
FRONT_WEIGHT, REAR_WEIGHT = 0x19, 0x1A      # bytes read for the effect
HARD_HIT = 0xA0
SIDE_LIMIT = 0x270
CRASH_REASON = 0x18
SEARCH = 0x28


def s16(value):
    return signed(value & 0xFFFF)


def pair_known(m, first, second):
    """9A6A: whether two cars have already been dealt with this step; if not, note them."""
    low, high = (first, second) if first < second else (second, first)
    count = m[PAIR_COUNT]
    entry = PAIRS
    for _ in range(count):
        if m[entry] == low and m[entry + 2] == high:
            return True
        entry += 4
    if count == PAIR_LIMIT:
        return True
    m[PAIR_COUNT] = count + 1
    m[entry], m[entry + 2] = low, high
    return False


def crash_start(m, other, car):
    """9C68: a car goes into the crash behaviour; return the call of 9F68's queue entry."""
    if m[car + 0x26] == CRASH or car == PLAYER:
        return
    queue = m[CAMERA_QUEUE]
    m[queue], m[queue + 2] = CAMERA_TIME, car
    m[CAMERA_QUEUE] = queue + 4
    if not m.data[CRASH_FLAG] and not m.data[PIT_OPEN] & 1:
        m.data[CRASH_FLAG] = 0x4B
    m.data[car + REASON] = CRASH_REASON
    m[car + 0x26] = CRASH
    m[car + CRASHED_NEXT] = m[CRASHED]
    m[CRASHED] = car
    if not m.data[car + ON_ROUTE]:
        m.data[car + ON_ROUTE] = 0xFF
        if m.data[PIT_OPEN]:
            leave_queue(m, car)


def _times(first, second):
    """imul: the 32-bit product of two signed words as (high, low) words."""
    product = s16(first) * s16(second) & 0xFFFFFFFF
    return product >> 16, product & 0xFFFF


def _divide(high, divisor):
    """idiv of high:0 by a word."""
    dividend = s16(high) << 16
    divisor = s16(divisor)
    quotient = abs(dividend) // abs(divisor)
    if (dividend < 0) != (divisor < 0):
        quotient = -quotient
    if not -0x8000 <= quotient <= 0x7FFF:
        raise ZeroDivisionError("divide fault")
    return quotient & 0xFFFF


def collide(m, car, other, distance_value):
    """9AA0: the contact test of two cars close along the track.

    Return (touching, effects): the effect calls are the argument lists given to C8D1.
    """
    total = (distance_value + m.data[other + 0xD] - m.data[car + 0xD]) & 0xFFFF
    sign = 0xFFFF if total & 0x8000 else 0
    if (total ^ distance_value) & 0x8000:
        distance_value = (((sign << 1) & 0xFFFF) + 1) & 0xFFFF
    return collide_near(m, car, other, distance_value)


def collide_near(m, car, other, distance_value):
    """9AB8: the same, with the distance already given."""
    effects = []
    side = (m[other + LATERAL] - m[car + LATERAL]) & 0xFFFF
    total = (side + m[other + LATERAL_SPEED] - m[car + LATERAL_SPEED]) & 0xFFFF
    if (total ^ side) & 0x8000:
        side = 1 if not total & 0x8000 else 0xFFFF
    if abs16(side) >= SIDE_LIMIT:
        return False, effects
    m[DIRECTION_SIDE], m[DIRECTION_ALONG] = side, distance_value
    lateral_difference = (m[other + LATERAL_SPEED] - m[car + LATERAL_SPEED]) & 0xFFFF
    slower = ((s16(m[other + SPEED]) >> 1) - (s16(m[car + SPEED]) >> 1)) & 0xFFFF
    along_difference = s16(slower) >> 2 & 0xFFFF
    closing = (abs16(along_difference) + abs16(lateral_difference)) & 0xFFFF
    m[CLOSING_SPEED] = closing
    if closing < HARD_HIT:
        _soft(m, car, other)
        return True, effects
    effects.append((m[other + ALONG], m[other + LATERAL],
                    ((along_difference << 2) + m[car + SPEED]) & 0xFFFF,
                    ((s16(lateral_difference) >> 1) + m[car + LATERAL_SPEED]) & 0xFFFF,
                    m.data[car + REAR_WEIGHT] | m.data[other + FRONT_WEIGHT] << 8, closing))
    speed_part = s16(along_difference) >> 3
    side_part = s16(lateral_difference) >> 3
    low = (s16(m[DIRECTION_ALONG]) * side_part) & 0xFFFF
    high = (s16(m[DIRECTION_SIDE]) >> 5) * speed_part & 0xFFFF
    twist = (low + high) & 0xFFFF
    m.add(car + ANGLE_RATE, twist)
    m.add(other + ANGLE_RATE, twist)
    m[SHARE_ALONG] = _divide(s16(m[DIRECTION_ALONG]) >> 1, 0x29)
    m[SHARE_ACROSS] = _divide(s16(-s16(m[DIRECTION_SIDE])) >> 1, 0x271)
    along_weight = (0x7FFF - abs16(m[SHARE_ALONG])) & 0xFFFF
    across_gap = (m[other + LATERAL_SPEED] - m[car + LATERAL_SPEED]) & 0xFFFF
    high, _ = _times(along_weight, across_gap)
    cx = high
    speed_gap = ((s16(m[other + SPEED]) >> 1) - (s16(m[car + SPEED]) >> 1)) & 0xFFFF
    bx = speed_gap
    high, _ = _times(abs16(s16(speed_gap) >> 2 & 0xFFFF), m[SHARE_ACROSS])
    cx = (cx + high) & 0xFFFF
    m.add(car + LATERAL_SPEED, cx)
    m.add(other + LATERAL_SPEED, -cx)
    scaled = abs16((s16(across_gap) << 3) & 0xFFFF)
    high, _ = _times(scaled, m[SHARE_ALONG])
    cx = high
    weight = (0x7FFF - abs16(m[SHARE_ACROSS])) & 0xFFFF
    high, _ = _times(weight, bx)
    cx = (cx + ((high << 1) & 0xFFFF)) & 0xFFFF
    m.add(car + SPEED, cx)
    if m[car + SPEED] & 0x8000 and car != PLAYER:
        m[car + SPEED] = 0
    m.add(other + SPEED, -cx)
    if m[other + SPEED] & 0x8000 and other != PLAYER:
        m[other + SPEED] = 0
    crash_start(m, car, other)
    return True, effects


def _soft(m, car, other):
    """9C0B-9C65: a light touch: the cars swap or share their speeds."""
    if (m[other + LATERAL_SPEED] - m[car + LATERAL_SPEED]) & 0x8000 != \
            m[DIRECTION_SIDE] & 0x8000:
        m[car + LATERAL_SPEED], m[other + LATERAL_SPEED] = (m[other + LATERAL_SPEED],
                                                             m[car + LATERAL_SPEED])
    difference = (m[other + SPEED] - m[car + SPEED]) & 0xFFFF
    if (difference ^ m[DIRECTION_ALONG]) & 0x8000:
        m.add(car + SPEED, difference)
        if m[car + SPEED] & 0x8000 and car != PLAYER:
            m[car + SPEED] = 0
        m.add(other + SPEED, -difference)
        if m[other + SPEED] & 0x8000 and other != PLAYER:
            m[other + SPEED] = 0
    for each in (car, other):
        value = s16(m[each + ANGLE_RATE]) >> 1 & 0xFFFF
        if value:
            value = (value + 1) & 0xFFFF
        m[each + ANGLE_RATE] = value


def crashed_contacts(m, car):
    """981A-985D: the contacts of a crashed car with the cars just ahead and behind."""
    effects = []
    other = car
    while True:
        other = m[other + NEXT]
        if other == car:
            break
        value = (-distance(m, car, other)) & 0xFFFF
        if value & 0x8000 or s16(value) >= SEARCH:
            break
        if pair_known(m, car, other):
            continue
        effects += collide(m, car, other, value)[1]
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
        if pair_known(m, car, other):
            continue
        effects += collide(m, car, other, value)[1]
    return effects


GRIP_CURVE = 0x0962             # in the data segment
INNER_TABLE, OUTER_TABLE = 0x1402, 0x17E2     # in the stack segment
EFFECT_WORD = 0x19


def wall_limits(m, along, lateral):
    """9589: the lateral positions (times 16) between which a car can be at this distance."""
    if along >= 0x77E2:
        if along < 0x8F16:
            before = along
            along = (along - 0x7F9E) & 0xFFFF
            if before < 0x7F9E:
                return 0x140, 0x2800
            along = (-along + 0xF78) & 0xFFFF
            return _table_limits(m, along)
        if along < 0x91BE:
            return 0x140, 0x2440
        return _end_of_lap(lateral)
    if along >= 0x3246:
        before = along
        along = (along - 0x41BE) & 0xFFFF
        if before < 0x41BE:
            return _table_limits(m, (-along) & 0xFFFF)
        before = along
        along = (along - 0x26AC) & 0xFFFF
        if before < 0x26AC:
            return 0x140, 0x2440
        return _table_limits(m, along)
    before = along
    along = (along - 0x1B12) & 0xFFFF
    if before >= 0x1B12:
        if along < 0xF78:
            return _table_limits(m, along)
        return 0x140, 0x2800
    along = (along + 0xAF0) & 0xFFFF
    if along & 0x8000:
        return _end_of_lap(lateral)
    along = (-along + 0xAF0) & 0xFFFF
    return (0x140 + ((along * 0xC12E) >> 16)) & 0xFFFF, 0x2440


def _table_limits(m, along):
    """95D2-95EA."""
    index = ((along >> 3) << 1) & 0xFFFF
    return (stack_word(INNER_TABLE, index) << 4) & 0xFFFF, (stack_word(OUTER_TABLE, index) << 4) & 0xFFFF


def _end_of_lap(lateral):
    """9598-95AB."""
    if lateral < 0x12C0:
        return 0x140, 0x1180
    return 0x1400, 0x2440


def _mul_high(first, second):
    """mul: high word of the unsigned product."""
    return (first * second) >> 16


def crashed_wall(m, car):
    """96D5-9819: keep a crashed car between the walls and out of the pit wall.

    Return the argument lists of the effect routine C8D1 (the sparks of a hit).
    """
    effects = []
    previous = (m[car + LATERAL] - m[car + LATERAL_SPEED]) & 0xFFFF
    bp = m.data[car + ALONG + 1]
    if _BANKED[bp] & 1:
        bp = m.data[car + SPEED + 1]
        pull = _BANK_PULL[bp] if bp < len(_BANK_PULL) else 0
        m.add(car + LATERAL_SPEED, (((pull << 2) & 0xFFFF) >> 8))
        bp = m[car + SPEED]
    inner, outer = wall_limits(m, m[car + ALONG], previous)
    lateral = m[car + LATERAL]
    if s16(inner) - s16(lateral) > 0:                   # past the inner limit
        inside = (inner - lateral) & 0xFFFF
        m.add(car + LATERAL, inside)
        m.add(car + LATERAL_SPEED, inside)
        scaled = (inside << 2) & 0xFFFF
        if s16(m[car + SPEED]) - s16(scaled) < 0:
            m[car + SPEED] = 0
        else:
            m.add(car + SPEED, -scaled)
        sign = -1 if (m[car + ANGLE] << 1) & 0x8000 else 0
        m.add(car + ANGLE_RATE, -(((scaled ^ sign) - sign) & 0xFFFF))
        m[car + LATERAL_ACCELERATION] = 0
        effects.append(_effect(m, car, scaled))
    elif s16(outer) - s16(lateral) < 0:                 # past the outer limit
        beyond = (outer - lateral) & 0xFFFF
        m.add(car + LATERAL, beyond)
        m.add(car + LATERAL_SPEED, beyond)
        scaled = (beyond << 2) & 0xFFFF
        if s16(m[car + SPEED]) + s16(scaled) < 0:
            m[car + SPEED] = 0
        else:
            m.add(car + SPEED, scaled)
        sign = -1 if (m[car + ANGLE] << 1) & 0x8000 else 0
        m.add(car + ANGLE_RATE, ((scaled ^ sign) - sign) & 0xFFFF)
        m[car + LATERAL_ACCELERATION] = 0
        effects.append(_effect(m, car, (-scaled) & 0xFFFF))
    effects += _pit_wall(m, car, bp)
    return effects


def _effect(m, car, size):
    """9770-978F: the arguments of the sparks of a hit on the wall."""
    magnitude = ((size >> 2) + (size >> 3)) & 0xFFFF
    return (m[car + ALONG], m[car + LATERAL], m[car + SPEED], m[car + LATERAL_SPEED],
            m[car + EFFECT_WORD], magnitude)


def _pit_wall(m, car, bp):
    """9791-9819: a car on the pit wall is put back on the track side of it."""
    along = m[car + ALONG]
    if 0x9024 <= along < 0x9088:
        if (along + bp) & 0xFFFF < 0x9074 or signed(m[car + LATERAL]) > 0x988:
            return []
        m[car + ALONG] = 0x9088
    elif 0x9556 <= along < 0x95BA:
        if (along + bp) & 0xFFFF < 0x95A6:
            return []
        lateral = signed(m[car + LATERAL])
        if lateral < 0xD08 or lateral > 0x1180:
            return []
        m[car + ALONG] = 0x95BA
    else:
        return []
    effects = []
    if m[car + SPEED]:
        total = (abs16(m[car + LATERAL_SPEED]) + (s16(m[car + SPEED]) >> 3)) & 0xFFFF
        effects.append((m[car + ALONG], m[car + LATERAL], 0, 0, m[car + EFFECT_WORD], total))
    for field in (SPEED, LATERAL_SPEED, LATERAL_ACCELERATION):
        m[car + field] = 0
    m[car + TARGET] = m[car + LATERAL]
    return effects


def crash_motion(m, car):
    """9614-96D4: a crashed car slides, slows down and loses its lean.

    The routine drops its return address: the steering of the caller is skipped.
    """
    angle = m[car + ANGLE]
    mask = 0xFFFF if angle & 0x8000 else 0
    value = abs16(angle)
    if value > 0x4000:
        value = (0x4000 - value) & 0xFFFF
    grip = m[GRIP_CURVE + 2 * (value >> 8)]
    speed_byte = m.data[car + SPEED + 1]
    push = (((0x32 - speed_byte) & 0xFFFF) << 2) & 0xFFFF
    if not m[car + ANGLE_RATE] & 0x8000:
        push = (-push) & 0xFFFF
    m.add(car + ANGLE_RATE, push)
    pull = max(_BANK_PULL[speed_byte], 0x5DC)
    along, across = polar(_mul_high(grip, pull), m[car + ANGLE])
    drag = abs16(across)
    drag = ((_mul_high(_ROLL_DRAG[speed_byte], m[car + DRAG]) + drag) & 0xFFFF)
    if drag < 0x320:
        drag = 0x320
    drag >>= 1
    borrow = m[car + SPEED] < drag
    m.add(car + SPEED, -drag)
    if borrow:
        for field in (SPEED, ANGLE_RATE, LATERAL_SPEED, LATERAL_ACCELERATION):
            m[car + field] = 0
        m[car + TARGET] = m[car + LATERAL]
        return
    lateral = (((-along) & 0xFFFF) << 2) & 0xFFFF
    value = lateral >> 8 | (0xFF00 if lateral & 0x8000 else 0)
    value = ((value & 0xFFFF) ^ mask) - mask & 0xFFFF
    limit = m[car + SPEED] >> 6
    kept = value
    if abs16(value) >= limit:
        kept = ((limit ^ (0xFFFF if value & 0x8000 else 0))
                - (0xFFFF if value & 0x8000 else 0)) & 0xFFFF
    m[car + LATERAL_ACCELERATION] = kept
    m[car + TARGET] = m[car + LATERAL]
