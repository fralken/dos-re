"""Rebuilt logic: the other behaviours of a car in the field (original 0000:8918, 8C35-8C8E,
8C8F-8F39, 8F3A-9039 and 929A-92DA).

Once a car has finished, or has to go into the pits, it leaves the lanes and follows the road
to the pit lane (8C8F), queueing behind the cars ahead of it (8C35 and the queue of 8F0A).
After a failure the car retires (8F3A). The behaviour of the player's record is 8918.
Names are interpretations (see docs/indy500/notes.md).

Left out: the crash behaviour 9614 and its start 9C68.
"""
from indy500.sim.behaviour import (LANE, WANTED_LANE, abs16, distance, distance_between, drive,
                       follow_lanes, random)
from indy500.sim.cars import (ACCELERATION, ALONG, BEHAVIOUR, CHANGING, COUNTDOWN, FLAGS, LATERAL,
                  LATERAL_SPEED, NEXT, PREVIOUS, SPEED, TARGET, _ROLL_DRAG, steer)
from indy500.core.fixed_math import signed
from indy500.sim.settings import SESSION, PRACTICE
from indy500.sim.track_limits import LAP_LENGTH

QUEUE = 0x2A                    # the car this one follows in the pit queue
LAPS_DONE = 0x2C                # byte
ON_ROUTE = 0x2D                 # byte
STALL = 0x2E                    # ALONG of the car's stall
LANE_SAVED = 0x30               # byte
SERVICE = 0x31                  # byte, time left in the pit
REASON = 0x34                   # byte, why the car retired
PIT_LAST = 0x9A46               # last car in the queue
PIT_TARGET = 0x9A40
PIT_OPEN = 0xA51C               # byte
DRIVING, FOLLOWING, PIT_ROUTE, FOLLOW_QUEUE = 0x8A66, 0x8C35, 0x8C8F, 0x8F0A
RETIRED, CRASH, PLAYER_ROUTE = 0x910C, 0x9614, 0x8918
PIT_LATERAL = 0x270             # lateral of the pit box times 16
SLOW_SPEED, FOLLOW_SPEED = 0x1194, 0x1A68
PIT_START, PIT_END = 0x61A8, 0x6978
_BOUND = 100000


class Retired(Exception):
    """The car does not take part in the steering this step (the behaviour 910C)."""


def _guard(counter):
    counter[0] += 1
    if counter[0] > _BOUND:
        raise RuntimeError("the queue does not close")


def gap(m, car, other):
    """929A: the distance from the other car along the lap, as (AX, carry, not above).

    The carry is set when the other car is ahead; not above is carry or zero.
    """
    borrow = m[car + ALONG] < m[other + ALONG]
    low = (m[car + ALONG] - m[other + ALONG]) & 0xFFFF
    if borrow:
        low = (low + LAP_LENGTH) & 0xFFFF
    laps = (m.data[other + LAPS_DONE] - m.data[car + LAPS_DONE] - borrow) & 0xFF
    laps = laps - 0x100 if laps & 0x80 else laps
    total = (laps * 0x4D58 * 2 + low) & 0xFFFFFFFF
    high, ax = total >> 16, total & 0xFFFF
    if high & 0x8000:
        high = (high + 1) & 0xFFFF
        if high or ax < 0xB2A8:
            ax = 0xB2A8
        return ax, True, True
    if high or ax >= 0xFA0:
        return 0x4D58, False, False
    return ax, False, True


def divide(dividend, divisor):
    if not divisor or dividend >> 16 >= divisor:
        raise ZeroDivisionError("divide fault")
    return dividend // divisor


def stopping(m, speed_byte, distance_left):
    """8DB9-8DD3: deceleration that stops the car in the distance left."""
    quotient = divide(_ROLL_DRAG[speed_byte] * 0x348, distance_left)
    if signed(quotient) <= 0x1F4:
        quotient = 0xFED4
    return -quotient & 0xFFFF


def route_target(along):
    """8E36-8E71: lateral position of the road to the pit lane at this distance."""
    if along >= 0x926C:
        return 0xBC0
    if along >= 0x8E6C:
        return (0x926C - along + 0xBC0) & 0xFFFF
    if along >= 0x61A8:
        return 0xFC0
    if along >= 0x1EDC:
        return 0x1310
    if along < 0x178C:
        return 0xBC0
    return (along - 0x178C + 0xBC0) & 0xFFFF


def keep_clear(m, car, wanted):
    """8E72-8F09: leave a lateral position taken by a car ahead; slow for cars behind."""
    m[PIT_TARGET] = wanted
    if abs16((wanted - m[car + TARGET]) & 0xFFFF) >= 0x340:
        other, counter = m[car + NEXT], [0]
        while other != car:
            _guard(counter)
            ahead = (distance(m, car, other) - 1) & 0xFFFF
            if ahead < 0xF830:
                break
            ahead = (ahead + 0x32) & 0xFFFF
            if ahead & 0x8000:
                speed = (m[car + SPEED] - m[other + SPEED]) & 0xFFFF
                if not speed & 0x8000 or signed(ahead) < signed(speed) >> 3:
                    other = m[other + NEXT]
                    continue
            if abs16((m[PIT_TARGET] - m[other + TARGET]) & 0xFFFF) >= 0x340:
                other = m[other + NEXT]
                continue
            m[PIT_TARGET] = m[car + TARGET]
            break
    other, counter = m[car + PREVIOUS], [0]
    while other != car:
        _guard(counter)
        ahead = distance(m, car, other)
        if ahead >= 0x3E8:
            break
        if abs16((m[PIT_TARGET] - m[other + TARGET]) & 0xFFFF) < 0x340:
            speed = (m[car + SPEED] - m[other + SPEED]) & 0xFFFF
            urge = (((0xB4 - ahead) & 0xFFFF) << 1) & 0xFFFF
            if signed(urge) + signed(speed) > 0:
                brake = -((urge + speed) & 0xFFFF) & 0xFFFF
                if signed(brake) <= signed(m[car + ACCELERATION]):
                    if signed(brake) < signed(0xF8F8):
                        brake = 0xFB50
                    m[car + ACCELERATION] = brake
                break
        other = m[other + PREVIOUS]
    return m[PIT_TARGET]


def _on_the_road(m, car):
    """8E36: the road to the pit lane."""
    return keep_clear(m, car, route_target(m[car + ALONG]))


def _slow_road(m, car):
    """8D8E-8DA6."""
    along = m[car + ALONG]
    if 0xFBC <= along < 0x926C:
        return keep_clear(m, car, m[car + TARGET])
    return keep_clear(m, car, 0x710)


def pit_route(m, car):
    """8C8F-8F09: the route of a car that has finished or goes into the pits."""
    if not (m.data[car + COUNTDOWN] - 1) & 0x80:
        return _serviced(m, car)
    if not m.data[car + SERVICE]:
        if m[car + ALONG] >= 0x2F2B:
            return drive(m, car)
        value = random(m)
        low = (value & 0x7F) + 0x80
        if m[SESSION] != PRACTICE:
            low >>= 1
            if value >> 8 > 0x19:
                low = (low & 0xF) + 0x18
        m.data[car + SERVICE] = low
    left = distance_between(m[car + ALONG], m[car + STALL])
    if signed(left) <= 1:
        return _arrived(m, car)
    if signed(left) <= 0x96:
        return _stopping(m, car, left, m.data[car + SPEED + 1])
    if signed(left) <= 0xFA0:
        return _braking(m, car, left)
    if signed(left) <= 0x2328:
        return _lane_change(m, car)
    return drive(m, car)


def _arrived(m, car):
    """8CEC-8D13: the car stands in its stall."""
    for field in (SPEED, 0x0A, 0x10, LATERAL_SPEED):
        m[car + field] = 0
    low = random(m) & 0x1F
    if m.data[car + SERVICE] < 0x40:
        low = (low & 3) + 0x1F
    m.data[car + COUNTDOWN] = (m.data[car + COUNTDOWN] + low + 2) & 0xFF
    return _serviced(m, car)


def _serviced(m, car):
    """8D14-8D42 and 8D43-8DA6."""
    if m.data[car + SERVICE]:
        if m[SESSION] != PRACTICE:
            if m.data[car + FLAGS] & 1:
                m[car + BEHAVIOUR] = RETIRED
            elif m.data[car + SERVICE] >= 0x60:
                return retire(m, car)
        m.data[car + SERVICE] = (m.data[car + SERVICE] - 1) & 0xFF
        m[car + ACCELERATION] = 0
        return m[car + TARGET]
    m[car + ACCELERATION] = m[car + CHANGING]
    along = m[car + ALONG]
    if along & 0x8000 and along < 0x91AA:
        m.data[car + ON_ROUTE] = 0
    if signed(m[car + SPEED]) <= SLOW_SPEED:
        return _slow_road(m, car)
    if not PIT_START <= along < PIT_END:
        return _on_the_road(m, car)
    m[car + BEHAVIOUR] = FOLLOWING if m.data[PIT_OPEN] else DRIVING
    m.data[car + LANE] = 0
    m.data[car + WANTED_LANE] = m.data[car + LANE_SAVED]
    return keep_clear(m, car, 0x1310)


def _stopping(m, car, left, speed_byte):
    """8DAA-8DD9: stop in the distance left."""
    if signed(m[car + SPEED]) <= 0:
        return _arrived(m, car)
    m[car + ACCELERATION] = stopping(m, speed_byte, left)
    return PIT_LATERAL


def _braking(m, car, left):
    """8DDA-8E0B."""
    m[car + ACCELERATION] = stopping(m, m.data[car + SPEED + 1], left)
    if signed(m[car + SPEED]) > 0x1770 or signed(left) > 0x3E8:
        return _on_the_road(m, car)
    return _slow_road(m, car)


def _lane_change(m, car):
    """8E0C-8E35."""
    m[car + ACCELERATION] = m[car + CHANGING]
    if m.data[car + ON_ROUTE]:
        return _on_the_road(m, car)
    m.data[car + WANTED_LANE] = 0
    result = follow_lanes(m, car)
    if m.data[car + LANE]:
        if not m[car + ACCELERATION] & 0x8000:
            m[car + ACCELERATION] >>= 1
        return result
    m.data[car + ON_ROUTE] = 0xFF
    return _on_the_road(m, car)


def retire(m, car):
    """8F3A-8FA1: the car fails; a random reason is kept."""
    value = random(m) & 0x3F
    for width, reason in ((0x13, 0x02), (8, 0x0E), (7, 0x06), (7, 0x08), (7, 0x0A),
                          (4, 0x0C), (6, 0x04), (3, 0x10), (1, 0x12), (1, 0x14)):
        if value < width:
            break
        value -= width
    else:
        reason = 0x16
    m.data[car + REASON] = reason
    m[car + BEHAVIOUR] = RETIRED
    m[car + ACCELERATION] = 0
    return m[car + TARGET]


def leave_queue(m, car):
    """8FA2-8FC6: the cars that followed this one follow what it followed."""
    ahead = m[car + QUEUE]
    other, counter = car, [0]
    while True:
        _guard(counter)
        other = m[other + PREVIOUS]
        if other == car:
            return
        if m[other + QUEUE] != car:
            continue
        m[other + QUEUE] = ahead
        if not ahead and not m.data[other + ON_ROUTE]:
            m[PIT_LAST] = other


def join_queue(m, car, depth=0):
    """8FC7-9039: queue behind the car ahead."""
    if depth > 50:
        raise RuntimeError("the queue does not close")
    ahead = m[car + QUEUE]
    if not ahead:
        ahead = m[PIT_LAST]
        if m.data[ahead + ON_ROUTE]:
            m[PIT_LAST] = car
            return
        _, carry, _ = gap(m, car, ahead)
        if carry:
            m[ahead + QUEUE] = car
            m[PIT_LAST] = car
            return
    else:
        _, carry, _ = gap(m, car, ahead)
    if not carry:
        ahead = _find_ahead(m, car, ahead, depth)
        m[car + QUEUE] = ahead
        before = m[car + ALONG] < m[ahead + ALONG]
        m.data[car + LAPS_DONE] = (m.data[ahead + LAPS_DONE] - before) & 0xFF
    other, counter = car, [0]
    while True:
        _guard(counter)
        other = m[other + PREVIOUS]
        if other == car:
            return
        if m[other + QUEUE] == ahead:
            m[other + QUEUE] = car


def _find_ahead(m, car, ahead, depth):
    """8FEA-9014."""
    other, counter = car, [0]
    while True:
        _guard(counter)
        other = m[other + PREVIOUS]
        if not m.data[other + ON_ROUTE]:
            return other
        if not m[other + SPEED]:
            continue
        along = m[other + ALONG]
        if not along & 0x8000 or along >= 0x91AA:
            continue
        m.data[other + ON_ROUTE] = 0
        join_queue(m, other, depth + 1)
        return other


def follow_tail(m, car, wanted):
    """8C38-8C8E: keep behind the car this one follows."""
    ahead = m[car + QUEUE]
    if not ahead:
        m[car + ACCELERATION] = signed(m[car + ACCELERATION]) >> 2 & 0xFFFF
        if m[car + SPEED] >= FOLLOW_SPEED:
            m[car + ACCELERATION] = 0
        return wanted
    m[car + TARGET] = wanted
    ax, carry, below = gap(m, car, ahead)
    if below:
        speed = m[car + SPEED]
        m[car + ACCELERATION] = signed(m[car + ACCELERATION]) >> 1 & 0xFFFF
        urge = (-((ax - 0x168) & 0xFFFF)) & 0xFFFF
        total = (urge + ((speed - m[ahead + SPEED]) & 0xFFFF)) & 0xFFFF
        if not total & 0x8000:
            if speed < 0x1310:
                total = 0
            m[car + ACCELERATION] = (m[car + ACCELERATION] - total) & 0xFFFF
            if signed(m[car + ACCELERATION]) <= signed(0xFBB4):
                m[car + ACCELERATION] = 0xFBB4
    return m[car + TARGET]


def following(m, car):
    """8C35."""
    return follow_tail(m, car, follow_lanes(m, car))


def pit_queue(m, car):
    """8F0A-8F39."""
    saved = m.data[car + ON_ROUTE]
    m[car + TARGET] = pit_route(m, car)
    if saved != m.data[car + ON_ROUTE]:
        if saved:
            join_queue(m, car)
        else:
            leave_queue(m, car)
    before = m[car + ACCELERATION]
    result = follow_tail(m, car, m[car + TARGET])
    if signed(before) < signed(m[car + ACCELERATION]):
        m[car + ACCELERATION] = before
    return result


def player_route(m, car):
    """8918-893D: whether the player's record is on the road; AX is what the code leaves."""
    if not m[car + SPEED]:
        m.data[car + ON_ROUTE] = 0xFF
        return 0
    if signed(m[car + LATERAL]) > 0x12C0:
        m.data[car + ON_ROUTE] = 0
        return m[car + LATERAL]
    along = m[car + ALONG]
    if along < 0x100E or along >= 0x91AA:
        m.data[car + ON_ROUTE] = 0xFF
    else:
        m.data[car + ON_ROUTE] = 0
    return along


EXTRA_BEHAVIOURS = {}               # routines added by other modules (rules.py)


class NotRebuilt(Exception):
    """The behaviour of the car is not rebuilt (the crash, 9614, or an unknown routine)."""


def run_behaviour(m, car):
    """Call the behaviour of the car through its pointer; return the target it gives.

    Raises Retired for a retired car, NotRebuilt for the crash and unknown routines, and
    Incident (from behaviour) after the part of 8A66 that precedes a crash.
    """
    behaviour = m[car + BEHAVIOUR]
    if behaviour == RETIRED:
        raise Retired
    routines = {DRIVING: drive, FOLLOWING: following, PIT_ROUTE: pit_route,
                FOLLOW_QUEUE: pit_queue, PLAYER_ROUTE: player_route}
    routines.update(EXTRA_BEHAVIOURS)
    if behaviour not in routines:
        raise NotRebuilt(hex(behaviour))
    return routines[behaviour](m, car)


def car_step(m, car):
    """89BA-8A65: call the behaviour of the car, then steer toward the target it returns.

    A retired car, or one in the crash behaviour, drops the steering of the caller.
    """
    steer(m, car, run_behaviour(m, car))
