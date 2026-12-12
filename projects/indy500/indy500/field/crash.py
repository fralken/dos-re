"""Rebuilt logic: contacts between the cars of the field and the start of a crash
(original 0000:981A-9848, 9A6A-9C67 and 9C68-9CBE).

Two cars that touch exchange speed along and across the track; a hard hit also sends one of
them into the crash behaviour (9614). The graphical effect of a hit (C8D1) is not rebuilt: the
routines return the arguments it is called with. Names are interpretations (see
docs/README.md).

The player's record is a car like the others here; what the game does to the player's own car
after a contact (985E and 9949) is not part of this module.
"""
from indy500.field.behaviour import distance
from indy500.track.tables import stack_word
from indy500.field.cars import ANGLE, BEHAVIOUR, ANGLE_RATE, ALONG, DRAG, LATERAL, LATERAL_ACCELERATION, LATERAL_SPEED, NEXT, PREVIOUS, SPEED, TARGET, _BANKED, _BANK_PULL, _ROLL_DRAG
from indy500.core.fixed_math import DWORD, MAX_SIGNED, SIGN, WORD, abs16, polar, signed
from indy500.race.laps import PLAYER
from indy500.field.special import CRASH, ON_ROUTE, REASON, leave_queue

PAIR_COUNT, PAIRS, PAIR_LIMIT = 0x99AE, 0x99B0, 0x20
CLOSING_SPEED = 0x99AA          # of the two cars, from their relative speeds
DIRECTION_SIDE, DIRECTION_ALONG = 0x99A4, 0x99A2
SHARE_ALONG, SHARE_ACROSS = 0x99A6, 0x99A8
CRASHED = 0x99AC                # head of the list of crashed cars
CRASHED_NEXT = 0x32
SPEED_HIGH = SPEED + 1            # the high byte of the speed word
CAMERA_QUEUE, CAMERA_TIME = 0x2F42, 0x12C
CRASH_FLAG, PIT_OPEN = 0xA51D, 0xA51C
FIRST_COLOUR, SECOND_COLOUR = 0x19, 0x1A    # the two colours of the livery (cars.COLOURS), one of each car goes to the effect
HARD_HIT = 160
SIDE_LIMIT = 624
CRASH_REASON = 0x18
SEARCH = 40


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
    if m[car + BEHAVIOUR] == CRASH or car == PLAYER:
        return
    queue = m[CAMERA_QUEUE]
    m[queue], m[queue + 2] = CAMERA_TIME, car
    m[CAMERA_QUEUE] = queue + 4
    if not m.data[CRASH_FLAG] and not m.data[PIT_OPEN] & 1:
        m.data[CRASH_FLAG] = 75
    m.data[car + REASON] = CRASH_REASON
    m[car + BEHAVIOUR] = CRASH
    m[car + CRASHED_NEXT] = m[CRASHED]
    m[CRASHED] = car
    if not m.data[car + ON_ROUTE]:
        m.data[car + ON_ROUTE] = 0xFF
        if m.data[PIT_OPEN]:
            leave_queue(m, car)


def _times(first, second):
    """imul: the 32-bit product of two signed words as (high, low) words."""
    product = signed(first) * signed(second) & DWORD
    return product >> 16, product & WORD


def _divide(high, divisor):
    """idiv of high:0 by a word."""
    dividend = signed(high) << 16
    divisor = signed(divisor)
    quotient = abs(dividend) // abs(divisor)
    if (dividend < 0) != (divisor < 0):
        quotient = -quotient
    if not -SIGN <= quotient <= MAX_SIGNED:
        raise ZeroDivisionError("divide fault")
    return quotient & WORD


def _crossing(gap, change):
    """A gap between two cars after a step of `change`: if it changes sign, the cars pass each other and only the side of the crossing counts (1 or -1)."""
    after = (gap + change) & WORD
    if (after ^ gap) & SIGN:
        return WORD if after & SIGN else 1
    return gap


def _high(first, second):
    """The high word of the signed product (the multiplications by a share of 8000h)."""
    return _times(first, second)[0]


def _add_speed(m, car, change):
    """A change of speed along the track; a car of the field does not go backwards (the player's car may)."""
    m.add(car + SPEED, change)
    if m[car + SPEED] & SIGN and car != PLAYER:
        m[car + SPEED] = 0


def collide(m, car, other, distance_value):
    """9AA0: the contact test of two cars close along the track.

    Return (touching, effects): the effect calls are the argument lists given to C8D1.
    """
    distance_value = _crossing(distance_value, m.data[other + SPEED_HIGH] - m.data[car + SPEED_HIGH])
    return collide_near(m, car, other, distance_value)


def collide_near(m, car, other, distance_value):
    """9AB8: the same, with the distance already given."""
    side = _crossing((m[other + LATERAL] - m[car + LATERAL]) & WORD, m[other + LATERAL_SPEED] - m[car + LATERAL_SPEED])
    if abs16(side) >= SIDE_LIMIT:
        return False, []
    m[DIRECTION_SIDE], m[DIRECTION_ALONG] = side, distance_value
    across = signed(m[other + LATERAL_SPEED] - m[car + LATERAL_SPEED])     # the gaps of the speeds
    half_speed_gap = (signed(m[other + SPEED]) >> 1) - (signed(m[car + SPEED]) >> 1)
    along = half_speed_gap >> 2
    closing = (abs16(along) + abs16(across)) & WORD
    m[CLOSING_SPEED] = closing
    if closing < HARD_HIT:
        _soft(m, car, other)
        return True, []
    effects = [(m[other + ALONG], m[other + LATERAL], (m[car + SPEED] + (along << 2)) & WORD,
                (m[car + LATERAL_SPEED] + (across >> 1)) & WORD,
                m.data[car + SECOND_COLOUR] | m.data[other + FIRST_COLOUR] << 8, closing)]
    # the hit turns both cars the same way, by the distance times the gap across plus the side times the gap along
    twist = signed(m[DIRECTION_ALONG]) * (across >> 3) + (signed(side) >> 5) * (along >> 3)
    m.add(car + ANGLE_RATE, twist)
    m.add(other + ANGLE_RATE, twist)
    # how the push is shared between the two directions: by where the other car is (its distance along and its side)
    share_along = _divide(signed(m[DIRECTION_ALONG]) >> 1, 41)
    share_across = _divide(signed(-signed(side)) >> 1, 625)
    m[SHARE_ALONG], m[SHARE_ACROSS] = share_along, share_across
    push_across = _high(MAX_SIGNED - abs16(share_along), across) + _high(abs16(along), share_across)
    m.add(car + LATERAL_SPEED, push_across)
    m.add(other + LATERAL_SPEED, -push_across)
    push_along = _high(abs16(across << 3), share_along) + (_high(MAX_SIGNED - abs16(share_across), half_speed_gap) << 1)
    _add_speed(m, car, push_along)
    _add_speed(m, other, -push_along)
    crash_start(m, car, other)
    return True, effects


def _soft(m, car, other):
    """9C0B-9C65: a light touch: the cars swap their speeds across if they move towards each other, and their speeds along if the one behind is faster."""
    if (m[other + LATERAL_SPEED] - m[car + LATERAL_SPEED]) & SIGN != m[DIRECTION_SIDE] & SIGN:
        m[car + LATERAL_SPEED], m[other + LATERAL_SPEED] = m[other + LATERAL_SPEED], m[car + LATERAL_SPEED]
    difference = (m[other + SPEED] - m[car + SPEED]) & WORD
    if (difference ^ m[DIRECTION_ALONG]) & SIGN:
        _add_speed(m, car, difference)
        _add_speed(m, other, -difference)
    for each in (car, other):                     # the spin is halved (rounded away from 0 by one)
        value = signed(m[each + ANGLE_RATE]) >> 1
        m[each + ANGLE_RATE] = value + 1 if value & WORD else value


def cars_near(m, car, link, limit):
    """The cars next to this one in the list (link NEXT: those behind, PREVIOUS: those ahead: ALONG counts down to the line), with their distance (negative ahead, as the contact
    routines take it), while they are nearer than `limit`."""
    other = car
    while True:
        other = m[other + link]
        if other == car:
            return
        gap = distance(m, car, other)
        if link == PREVIOUS and gap & SIGN:
            return
        value = -gap & WORD
        if (link == NEXT and (value & SIGN or signed(value) >= limit)) or (link == PREVIOUS and signed(value) <= -limit):
            return
        yield other, value


def crashed_contacts(m, car):
    """981A-985D: the contacts of a crashed car with the cars just ahead and behind."""
    effects = []
    for link in (NEXT, PREVIOUS):
        for other, value in cars_near(m, car, link, SEARCH):
            if not pair_known(m, car, other):
                effects += collide(m, car, other, value)[1]
    return effects


GRIP_CURVE = 0x0962             # in the data segment
INNER_TABLE, OUTER_TABLE = 0x1402, 0x17E2     # in the stack segment
EFFECT_WORD = 0x19


def wall_limits(m, along, lateral):
    """9589: the lateral positions (times 16) between which a car can be at this distance."""
    if along >= 30690:
        if along < 36630:
            before = along
            along = (along - 32670) & WORD
            if before < 32670:
                return 320, 10240
            along = (-along + 3960) & WORD
            return _table_limits(m, along)
        if along < 37310:
            return 320, 9280
        return _end_of_lap(lateral)
    if along >= 12870:
        before = along
        along = (along - 16830) & WORD
        if before < 16830:
            return _table_limits(m, (-along) & WORD)
        before = along
        along = (along - 9900) & WORD
        if before < 9900:
            return 320, 9280
        return _table_limits(m, along)
    before = along
    along = (along - 6930) & WORD
    if before >= 6930:
        if along < 3960:
            return _table_limits(m, along)
        return 320, 10240
    along = (along + 2800) & WORD
    if along & SIGN:
        return _end_of_lap(lateral)
    along = (-along + 2800) & WORD
    return (320 + ((along * 49454) >> 16)) & WORD, 9280


def _table_limits(m, along):
    """95D2-95EA: the inner and the outer limit of the walls at this place on the lap (the tables of the stack segment, times 16)."""
    index = ((along >> 3) << 1) & WORD
    return (stack_word(INNER_TABLE, index) << 4) & WORD, (stack_word(OUTER_TABLE, index) << 4) & WORD


def _end_of_lap(lateral):
    """9598-95AB: the limits at the end of the lap, by the side of the pit wall the car is on (the pit lane, or the track)."""
    if lateral < 4800:
        return 320, 4480
    return 5120, 9280


def _mul_high(first, second):
    """mul: high word of the unsigned product."""
    return (first * second) >> 16


def crashed_wall(m, car):
    """96D5-9819: keep a crashed car between the walls and out of the pit wall.

    Return the argument lists of the effect routine C8D1 (the sparks of a hit).
    """
    effects = []
    previous = (m[car + LATERAL] - m[car + LATERAL_SPEED]) & WORD
    # how far ahead the pit wall is looked for: in a banked part the speed, elsewhere what is left in BP, the high byte of the place on the lap
    reach = m.data[car + ALONG + 1]
    if _BANKED[reach] & 1:                                     # the bank pulls the car down
        speed_byte = m.data[car + SPEED_HIGH]
        pull = _BANK_PULL[speed_byte] if speed_byte < len(_BANK_PULL) else 0
        m.add(car + LATERAL_SPEED, ((pull << 2) & WORD) >> 8)
        reach = m[car + SPEED]
    inner, outer = wall_limits(m, m[car + ALONG], previous)
    lateral = m[car + LATERAL]
    if signed(inner) > signed(lateral):
        limit, direction = inner, 1
    elif signed(outer) < signed(lateral):
        limit, direction = outer, -1
    else:
        limit = None
    if limit is not None:                                      # put back at the wall: the speed drops by four times the push, the car spins
        push = (limit - lateral) & WORD
        m.add(car + LATERAL, push)
        m.add(car + LATERAL_SPEED, push)
        loss = signed((push << 2) & WORD) * direction
        if signed(m[car + SPEED]) - loss < 0:
            m[car + SPEED] = 0
        else:
            m.add(car + SPEED, -loss)
        m.add(car + ANGLE_RATE, -_with_sign(loss, (m[car + ANGLE] << 1) & SIGN))   # the way of the spin: by the quarter the car points to
        m[car + LATERAL_ACCELERATION] = 0
        effects.append(_effect(m, car, loss & WORD))
    effects += _pit_wall(m, car, reach)
    return effects


def _effect(m, car, size):
    """9770-978F: the arguments of the sparks of a hit on the wall."""
    magnitude = ((size >> 2) + (size >> 3)) & WORD
    return (m[car + ALONG], m[car + LATERAL], m[car + SPEED], m[car + LATERAL_SPEED],
            m[car + EFFECT_WORD], magnitude)


def _pit_wall(m, car, reach):
    """9791-9819: a car on the pit wall (or that reaches it, `reach` ahead) is put back on the track side of it."""
    along = m[car + ALONG]
    if 36900 <= along < 37000:
        if (along + reach) & WORD < 36980 or signed(m[car + LATERAL]) > 2440:
            return []
        m[car + ALONG] = 37000
    elif 38230 <= along < 38330:
        if (along + reach) & WORD < 38310:
            return []
        lateral = signed(m[car + LATERAL])
        if lateral < 3336 or lateral > 4480:
            return []
        m[car + ALONG] = 38330
    else:
        return []
    effects = []
    if m[car + SPEED]:
        total = (abs16(m[car + LATERAL_SPEED]) + (signed(m[car + SPEED]) >> 3)) & WORD
        effects.append((m[car + ALONG], m[car + LATERAL], 0, 0, m[car + EFFECT_WORD], total))
    for field in (SPEED, LATERAL_SPEED, LATERAL_ACCELERATION):
        m[car + field] = 0
    m[car + TARGET] = m[car + LATERAL]
    return effects


def _with_sign(value, negative):
    """The word of a value, negated if `negative`."""
    return -value & WORD if negative else value & WORD


def crash_motion(m, car):
    """9614-96D4: a crashed car slides, slows down and loses its lean.

    The routine drops its return address: the steering of the caller is skipped.
    """
    angle = m[car + ANGLE]
    turned = abs16(angle)
    if turned > 0x4000:
        turned = (0x4000 - turned) & WORD
    grip = m[GRIP_CURVE + 2 * (turned >> 8)]
    speed_byte = m.data[car + SPEED_HIGH]
    spin = (50 - speed_byte) << 2                   # the spin changes against its sign, less at speed
    m.add(car + ANGLE_RATE, spin if m[car + ANGLE_RATE] & SIGN else -spin)
    pull = max(_BANK_PULL[speed_byte], 1500)
    along, across = polar(_mul_high(grip, pull), angle)
    drag = max((_mul_high(_ROLL_DRAG[speed_byte], m[car + DRAG]) + abs16(across)) & WORD, 800) >> 1
    if m[car + SPEED] < drag:                       # the car stops
        for field in (SPEED, ANGLE_RATE, LATERAL_SPEED, LATERAL_ACCELERATION):
            m[car + field] = 0
        m[car + TARGET] = m[car + LATERAL]
        return
    m.add(car + SPEED, -drag)
    sideways = _with_sign(signed(-along << 2) >> 8, angle & SIGN)
    limit = m[car + SPEED] >> 6                     # it slides sideways at most by a 64th of its speed
    if abs16(sideways) >= limit:
        sideways = _with_sign(limit, sideways & SIGN)
    m[car + LATERAL_ACCELERATION] = sideways
    m[car + TARGET] = m[car + LATERAL]
