"""Rebuilt logic: the other behaviours of a car in the field (original 0000:8918, 8C35-8C8E,
8C8F-8F39, 8F3A-9039 and 929A-92DA).

Once a car has finished, or has to go into the pits, it leaves the lanes and follows the road
to the pit lane (8C8F), queueing behind the cars ahead of it (8C35 and the queue of 8F0A).
After a failure the car retires (8F3A). The behaviour of the player's record is 8918.
Names are interpretations (see docs/README.md).

Left out: the crash behaviour 9614 and its start 9C68.
"""
from indy500.field.behaviour import LANE, LANE_SIZE, WANTED_LANE, distance, distance_between, drive, follow_lanes, random
from indy500.field.cars import ANGLE, ANGLE_RATE, ACCELERATION, ALONG, BEHAVIOUR, CHANGING, COUNTDOWN, FLAGS, LATERAL, LATERAL_SPEED, NEXT, PREVIOUS, SPEED, TARGET, _ROLL_DRAG, steer
from indy500.core.fixed_math import DWORD, SIGN, WORD, abs16, signed
from indy500.race.settings import SESSION, PRACTICE
from indy500.track.track_limits import LAP_LENGTH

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
PIT_LATERAL = 624               # lateral of the pit box times 16
SLOW_SPEED, FOLLOW_SPEED = 4500, 6760
PITS_START, PITS_END = 4110, 37290                # the stretch of the pits: from PITS_END across the line to PITS_START
PIT_START, PIT_END = 25000, 27000
_BOUND = 100000


class Retired(Exception):
    """The car does not take part in the steering this step (the behaviour 910C)."""


def _guard(counter):
    counter[0] += 1
    if counter[0] > _BOUND:
        raise RuntimeError("the queue does not close")


HALF_LAP = 19800


def gap(m, car, other):
    """929A: the distance from the other car along the lap, counted with the laps done, as (AX, carry, not above).

    The carry is set when the other car is ahead (the distance is then at most half a lap: -19800); a car behind by 4000 or more is 19800
    away; not above is carry or zero.
    """
    borrow = m[car + ALONG] < m[other + ALONG]
    within_lap = (m[car + ALONG] - m[other + ALONG]) & WORD
    if borrow:
        within_lap = (within_lap + LAP_LENGTH) & WORD
    laps = signed(m.data[other + LAPS_DONE] - m.data[car + LAPS_DONE] - borrow, 8)
    total = (laps * LAP_LENGTH + within_lap) & DWORD
    high, distance = total >> 16, total & WORD
    if high & SIGN:                                            # the other car is ahead
        if (high + 1) & WORD or distance < -HALF_LAP & WORD:
            distance = -HALF_LAP & WORD
        return distance, True, True
    if high or distance >= 4000:
        return HALF_LAP, False, False
    return distance, False, True


def divide(dividend, divisor):
    if not divisor or dividend >> 16 >= divisor:
        raise ZeroDivisionError("divide fault")
    return dividend // divisor


def stopping(m, speed_byte, distance_left):
    """8DB9-8DD3: deceleration that stops the car in the distance left."""
    quotient = divide(_ROLL_DRAG[speed_byte] * 840, distance_left)
    if signed(quotient) <= 500:
        quotient = -300 & WORD
    return -quotient & WORD


ROAD_END = 37484                     # the place on the lap where the road to the pit lane has reached it


def route_target(along):
    """8E36-8E71: lateral position of the road to the pit lane at this distance."""
    if along >= ROAD_END:
        return 3008
    if along >= ROAD_END - 1024:
        return (ROAD_END - along + 3008) & WORD
    if along >= 25000:
        return 4032
    if along >= 7900:
        return 4880
    if along < 6028:
        return 3008
    return (along - 6028 + 3008) & WORD


def _same_lane(one, other):
    """Two lateral targets nearer than LANE_SIZE are in the same lane."""
    return abs16((one - other) & WORD) < LANE_SIZE


def keep_clear(m, car, wanted):
    """8E72-8F09: keep the lane if a car behind is in the wanted one; brake for the car ahead in the lane."""
    m[PIT_TARGET] = wanted
    if not _same_lane(wanted, m[car + TARGET]):               # a change of lane: not if a car just behind (2000 at most) is in the new one
        other, counter = m[car + NEXT], [0]
        while other != car:
            _guard(counter)
            behind = (distance(m, car, other) - 1) & WORD     # negative: the other car is behind
            if behind < (-2000 & WORD):
                break
            behind = (behind + 50) & WORD
            if behind & SIGN:                                  # more than 50 behind: it counts only if it closes in within 8 steps
                closing = (m[car + SPEED] - m[other + SPEED]) & WORD
                if not closing & SIGN or signed(behind) < signed(closing) >> 3:
                    other = m[other + NEXT]
                    continue
            if not _same_lane(m[PIT_TARGET], m[other + TARGET]):
                other = m[other + NEXT]
                continue
            m[PIT_TARGET] = m[car + TARGET]                    # it keeps its lane
            break
    other, counter = m[car + PREVIOUS], [0]
    while other != car:                                        # the first car within 1000 ahead in the lane: this one brakes for it
        _guard(counter)
        ahead = distance(m, car, other)
        if ahead >= 1000:
            break
        if _same_lane(m[PIT_TARGET], m[other + TARGET]):
            closing = (m[car + SPEED] - m[other + SPEED]) & WORD
            urge = (((180 - ahead) & WORD) << 1) & WORD
            if signed(urge) + signed(closing) > 0:
                brake = -((urge + closing) & WORD) & WORD
                if signed(brake) <= signed(m[car + ACCELERATION]):
                    if signed(brake) < -1800:
                        brake = -1200 & WORD
                    m[car + ACCELERATION] = brake
                break
        other = m[other + PREVIOUS]
    return m[PIT_TARGET]


def _on_the_road(m, car):
    """8E36: the road to the pit lane."""
    return keep_clear(m, car, route_target(m[car + ALONG]))


def _slow_road(m, car):
    """8D8E-8DA6: slowly on the road to the pits: the lane the car has between 4028 and ROAD_END, elsewhere the lateral 1808."""
    along = m[car + ALONG]
    if 4028 <= along < ROAD_END:
        return keep_clear(m, car, m[car + TARGET])
    return keep_clear(m, car, 1808)


def pit_route(m, car):
    """8C8F-8F09: the route of a car that has finished or goes into the pits."""
    if not (m.data[car + COUNTDOWN] - 1) & 0x80:
        return _serviced(m, car)
    if not m.data[car + SERVICE]:
        if m[car + ALONG] >= 12075:
            return drive(m, car)
        value = random(m)
        low = (value & 0x7F) + 128
        if m[SESSION] != PRACTICE:
            low >>= 1
            if value >> 8 > 25:
                low = (low & 0xF) + 24
        m.data[car + SERVICE] = low
    left = distance_between(m[car + ALONG], m[car + STALL])
    if signed(left) <= 1:
        return _arrived(m, car)
    if signed(left) <= 150:
        return _stopping(m, car, left, m.data[car + SPEED + 1])
    if signed(left) <= 4000:
        return _braking(m, car, left)
    if signed(left) <= 9000:
        return _lane_change(m, car)
    return drive(m, car)


def _arrived(m, car):
    """8CEC-8D13: the car stands in its stall."""
    for field in (SPEED, ANGLE, ANGLE_RATE, LATERAL_SPEED):
        m[car + field] = 0
    low = random(m) & 0x1F
    if m.data[car + SERVICE] < 64:
        low = (low & 3) + 31
    m.data[car + COUNTDOWN] = (m.data[car + COUNTDOWN] + low + 2) & 0xFF
    return _serviced(m, car)


def _serviced(m, car):
    """8D14-8D42 and 8D43-8DA6."""
    if m.data[car + SERVICE]:
        if m[SESSION] != PRACTICE:
            if m.data[car + FLAGS] & 1:
                m[car + BEHAVIOUR] = RETIRED
            elif m.data[car + SERVICE] >= 96:
                return retire(m, car)
        m.data[car + SERVICE] = (m.data[car + SERVICE] - 1) & 0xFF
        m[car + ACCELERATION] = 0
        return m[car + TARGET]
    m[car + ACCELERATION] = m[car + CHANGING]
    along = m[car + ALONG]
    if along & SIGN and along < PITS_END:
        m.data[car + ON_ROUTE] = 0
    if signed(m[car + SPEED]) <= SLOW_SPEED:
        return _slow_road(m, car)
    if not PIT_START <= along < PIT_END:
        return _on_the_road(m, car)
    m[car + BEHAVIOUR] = FOLLOWING if m.data[PIT_OPEN] else DRIVING
    m.data[car + LANE] = 0
    m.data[car + WANTED_LANE] = m.data[car + LANE_SAVED]
    return keep_clear(m, car, 4880)


def _stopping(m, car, left, speed_byte):
    """8DAA-8DD9: stop in the distance left."""
    if signed(m[car + SPEED]) <= 0:
        return _arrived(m, car)
    m[car + ACCELERATION] = stopping(m, speed_byte, left)
    return PIT_LATERAL


def _braking(m, car, left):
    """8DDA-8E0B: braking for the stall: on the road to the pits while fast (over 6000) or far (over 1000), then slowly."""
    m[car + ACCELERATION] = stopping(m, m.data[car + SPEED + 1], left)
    if signed(m[car + SPEED]) > 6000 or signed(left) > 1000:
        return _on_the_road(m, car)
    return _slow_road(m, car)


def _lane_change(m, car):
    """8E0C-8E35: the change to the lane of the pits: the car follows its lanes, wanting lane 0, until it is in it (then it is on the road
    to the pits); a positive acceleration is halved meanwhile."""
    m[car + ACCELERATION] = m[car + CHANGING]
    if m.data[car + ON_ROUTE]:
        return _on_the_road(m, car)
    m.data[car + WANTED_LANE] = 0
    result = follow_lanes(m, car)
    if m.data[car + LANE]:
        if not m[car + ACCELERATION] & SIGN:
            m[car + ACCELERATION] >>= 1
        return result
    m.data[car + ON_ROUTE] = 0xFF
    return _on_the_road(m, car)


def retire(m, car):
    """8F3A-8FA1: the car fails; a random reason is kept."""
    value = random(m) & 0x3F
    for width, reason in ((19, 0x02), (8, 0x0E), (7, 0x06), (7, 0x08), (7, 0x0A),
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
    """8FEA-9014: the car this one will follow into the pits: the first car ahead that is not on the road to the pits; a moving car on it
    (place from 32768 to 37290) is taken out of it and joins the queue first."""
    other, counter = car, [0]
    while True:
        _guard(counter)
        other = m[other + PREVIOUS]
        if not m.data[other + ON_ROUTE]:
            return other
        if not m[other + SPEED]:
            continue
        along = m[other + ALONG]
        if not along & SIGN or along >= 37290:
            continue
        m.data[other + ON_ROUTE] = 0
        join_queue(m, other, depth + 1)
        return other


def follow_tail(m, car, wanted):
    """8C38-8C8E: keep behind the car this one follows."""
    ahead = m[car + QUEUE]
    if not ahead:
        m[car + ACCELERATION] = signed(m[car + ACCELERATION]) >> 2 & WORD
        if m[car + SPEED] >= FOLLOW_SPEED:
            m[car + ACCELERATION] = 0
        return wanted
    m[car + TARGET] = wanted
    ax, carry, below = gap(m, car, ahead)
    if below:
        speed = m[car + SPEED]
        m[car + ACCELERATION] = signed(m[car + ACCELERATION]) >> 1 & WORD
        urge = (-((ax - 360) & WORD)) & WORD
        total = (urge + ((speed - m[ahead + SPEED]) & WORD)) & WORD
        if not total & SIGN:
            if speed < 4880:
                total = 0
            m[car + ACCELERATION] = m[car + ACCELERATION] - total
            if signed(m[car + ACCELERATION]) <= signed(0xFBB4):
                m[car + ACCELERATION] = 0xFBB4
    return m[car + TARGET]


def following(m, car):
    """8C35: a car that follows another one (`QUEUE`): it drives by its lanes and keeps behind the one it follows."""
    return follow_tail(m, car, follow_lanes(m, car))


def pit_queue(m, car):
    """8F0A-8F39: a car in the pit queue: the route to the pits (joining or leaving the queue when it goes on or off the road to the pits),
    kept behind the car ahead in the queue."""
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
    if signed(m[car + LATERAL]) > 4800:
        m.data[car + ON_ROUTE] = 0
        return m[car + LATERAL]
    along = m[car + ALONG]
    if along < PITS_START or along >= PITS_END:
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
