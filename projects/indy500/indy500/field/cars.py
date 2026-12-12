"""Rebuilt logic: movement, order and standings of the car records, and the motion of one
car towards the line it wants (original 0000:8655-888A and 89BF-8A65).

Every car, the player included, has a record of 44h bytes. The records form a circular list
in the order of the distance round the lap and a second, open list in the order of the
race. The other cars have no tyre physics: they have a speed, a position across the track
and their rates of change. Names are interpretations (see docs/README.md).

Left out: 92DB, called before, and everything 8732 calls after the ordering.
"""
from indy500.core.fixed_math import SIGN, STACK_SEGMENT, WORD, _table, signed
from indy500.race.laps import PLAYER, SESSION_TIME
from indy500.race.settings import RACE, SELECTED, SESSION
from indy500.track.track_limits import LAP_LENGTH
from indy500.physics.controls import REDRAW_MARK

# Fields of a car record
NEXT, PREVIOUS = 0x00, 0x02         # list round the lap
LAPS_LEFT = 0x04                    # byte
POSITION = 0x05                     # 24 bits, counts down; the upper word is ALONG
ALONG = 0x06                        # distance still to the line, as read by 38A1
LATERAL = 0x08                      # 16 times the lateral of the track
ANGLE, ANGLE_RATE = 0x0A, 0x10
SPEED = 0x0C
LATERAL_SPEED, LATERAL_ACCELERATION = 0x0E, 0x28
ACCELERATION = 0x12
DRAG, CORNER_DRAG = 0x14, 0x16
FLAGS = 0x18                        # bit 0: finished
COUNTDOWN = 0x1B                    # byte: laps until the behaviour changes
LINE_TIME, LINE_CLOCK = 0x1C, 0x1E
CHANGING = 0x22
TARGET = 0x24
BEHAVIOUR = 0x26                    # address of the routine that chooses the target
LAPS_DONE = 0x2C                    # byte
BEHIND, AHEAD = 0x36, 0x38          # list of the race order
TIME_GAP, LAP_GAP = 0x40, 0x42
GAP_SIGN = NUMBER = 0x43            # byte: bits 0-6 the car's number (shown in the standings), bit 7 the gap to the car ahead is negative
COLOURS = 0x19                      # word: the two colours of the livery (AL and AH of the sprites, the colours of the effects)
CHANCE_COUNTER = 0x35               # byte, counts steps between two chances of an incident

LEADER = 0x9A50                     # head of the race order
LAST_CROSSED, FIRST_CAR = 0x9A58, 0x9A56
GAP_AHEAD, GAP_BEHIND = 0x9A48, 0x9A4A      # times, each followed by laps at +4
GAP_AHEAD_LAPS, GAP_BEHIND_LAPS = 0x9A4C, 0x9A4D
SHOWN_CAR = 0x15DC
RACE_PLACE = 0x9A52                 # of the player
LINE_COUNTER = 0x95AE
DRIVING, SLOWING_DOWN = 0x8A66, 0x8C8F      # behaviours switched by the countdown
SPECIAL, SPECIAL_NEXT = 0x8C35, 0x8F0A
LAST_LAPS = 5                       # no countdown once the leader has fewer laps left

_BANKED = _table(STACK_SEGMENT, 0x5FCC, 256, "B")           # by the high byte of ALONG
_BANK_PULL = _table(STACK_SEGMENT, 0x6067, 512, "H")        # by speed
_ROLL_DRAG = _table(STACK_SEGMENT, 0x6113, 512, "H")        # by speed
_BOUND = 100000                     # the original never ends on a broken list


class _Guard:
    def __init__(self):
        self.count = 0

    def __call__(self):
        self.count += 1
        if self.count > _BOUND:
            raise RuntimeError("the car lists do not close")


def _byte(m, address, change):
    m.data[address] = (m.data[address] + change) & 0xFF


def _countdown(m, car):
    """86F5-8710: count a lap off and change the behaviour when none is left."""
    _byte(m, car + COUNTDOWN, -1)
    if m.data[car + COUNTDOWN]:
        return
    behaviour = m[car + BEHAVIOUR]
    if behaviour == DRIVING:
        behaviour = SLOWING_DOWN
    if behaviour == SPECIAL:
        behaviour = SPECIAL_NEXT
    m[car + BEHAVIOUR] = behaviour


def _finished(m, car):
    """86A7-86B9: in a race the car has seen the flag."""
    if m[SESSION] == RACE:
        m.data[car + FLAGS] = 0xFF
        m.data[car + COUNTDOWN] = 1
        m[car + CHANGING] = m[car + CHANGING] >> 1
    _countdown(m, car)


def crossed_line(m, car):
    """8655-872A: a car has completed a lap."""
    time = m[SESSION_TIME]
    m.add(car + ALONG, LAP_LENGTH)
    _byte(m, car + LAPS_DONE, 1)
    m[LAST_CROSSED] = car
    leader = m[LEADER]
    if m.data[car + FLAGS] & 1:
        return
    m[car + LINE_TIME] = time
    gap = (time - m[leader + LINE_TIME]) & WORD
    m[car + TIME_GAP] = gap
    m[car + LINE_CLOCK] = m[LINE_COUNTER]
    _byte(m, car + LAPS_LEFT, -1)
    laps_down = (m.data[car + LAPS_LEFT] - m.data[leader + LAPS_LEFT]) & 0xFF
    m.data[car + LAP_GAP] = laps_down
    if car == PLAYER:
        if car != leader:
            ahead = m[car + AHEAD]
            m[SHOWN_CAR] = ahead
            m[GAP_AHEAD] = m[SESSION_TIME] - m[ahead + LINE_TIME]
            m[GAP_BEHIND] = 0
            m.data[GAP_AHEAD_LAPS] = (m.data[car + LAPS_LEFT]
                                      - m.data[ahead + LAPS_LEFT]) & 0xFF
            m.data[GAP_BEHIND_LAPS] = 0
    elif leader == PLAYER and leader == m[car + AHEAD]:
        m[SHOWN_CAR] = car
        m[GAP_BEHIND] = gap
        m.data[GAP_BEHIND_LAPS] = laps_down
        m[GAP_AHEAD] = 0
        m.data[GAP_AHEAD_LAPS] = 0
        if not m[SELECTED]:
            m.data[REDRAW_MARK] = 0xFF
    if not m.data[car + LAPS_LEFT] or m.data[leader + FLAGS] & 1:
        _finished(m, car)
    elif m.data[leader + LAPS_LEFT] >= LAST_LAPS:
        _countdown(m, car)


def move(m):
    """8735-8763: move every car one step along and across the track."""
    first = m[FIRST_CAR]
    m[LAST_CROSSED] = first
    car, guard = first, _Guard()
    while True:
        guard()
        car = m[car + NEXT]
        m.add(car + LATERAL_SPEED, m[car + LATERAL_ACCELERATION])
        m.add(car + LATERAL, m[car + LATERAL_SPEED])
        m.add(car + ANGLE, m[car + ANGLE_RATE])
        low = m[car + POSITION] - m[car + SPEED]
        m[car + POSITION] = low
        if low < 0:
            high = car + POSITION + 2
            borrow = not m.data[high]
            _byte(m, high, -1)
            if borrow:
                crossed_line(m, car)
        if car == first:
            return


def _swap(m, back, front):
    """Exchange two neighbours of the list round the lap: front moves before back."""
    after = m[front + NEXT]
    m[after + PREVIOUS] = back
    m[back + NEXT] = after
    before = m[back + PREVIOUS]
    m[front + PREVIOUS] = before
    m[front + NEXT] = back
    m[back + PREVIOUS] = front
    m[before + NEXT] = front
    return after


def _overtake(m, passer, passed):
    """87AE-87E7 and 8844-887A: exchange two cars in the race order."""
    if passed <= PLAYER:
        m.add(RACE_PLACE, -1)
    if passer <= PLAYER:
        m.add(RACE_PLACE, 1)
    behind = m[passed + BEHIND]
    if behind:
        m[behind + AHEAD] = passer
    m[passer + BEHIND] = behind
    ahead = m[passer + AHEAD]
    m[passed + AHEAD] = ahead
    m[passed + BEHIND] = passer
    m[passer + AHEAD] = passed
    if ahead:
        m[ahead + BEHIND] = passed
    else:
        m[LEADER] = passed


def after_the_line(m):
    """8764-87E7: move the cars that have just started a lap to their new place."""
    first, guard = m[FIRST_CAR], _Guard()
    car = m[LAST_CROSSED]
    while car != first:
        guard()
        wrapped = m[car + ALONG] & SIGN
        car = m[car + PREVIOUS]
        if wrapped:
            continue
        moving = m[car + NEXT]
        while True:
            guard()
            other = m[moving + NEXT]
            _swap(m, moving, other)
            if (m[moving + BEHIND] == other
                    and m.data[moving + LAPS_LEFT] > m.data[other + LAPS_LEFT]
                    and not m.data[other + FLAGS] & 1):
                _overtake(m, moving, other)
            if other == m[LAST_CROSSED]:
                break


def sort(m):
    """87E9-888A: put the list round the lap back in order after the movement."""
    first, guard = m[LAST_CROSSED], _Guard()
    m[FIRST_CAR] = first
    car = first
    while m[car + PREVIOUS] != first:
        guard()
        previous = m[car + PREVIOUS]
        if m[car + ALONG] >= m[previous + ALONG]:
            car = previous
            continue
        resume = car
        moving, other = previous, car       # moving goes forward past other
        while True:
            guard()
            after = _swap(m, moving, other)
            if (m[moving + BEHIND] == other
                    and m.data[moving + LAPS_LEFT] >= m.data[other + LAPS_LEFT]
                    and not m.data[other + FLAGS] & 1):
                _overtake(m, moving, other)
            if other == first:
                m[FIRST_CAR] = first = moving
                break
            other = after
            if m[other + ALONG] >= m[moving + ALONG]:
                break
        car = resume


def move_cars(m):
    """8735-888A: one step of movement and the new order."""
    move(m)
    after_the_line(m)
    sort(m)


def steer(m, car, target):
    """89BF-8A65: move one car towards the target lateral and update its speed.

    The behaviour routine of the car returns the target and sets ACCELERATION.
    """
    sideways = signed(m[car + LATERAL_SPEED])
    limit = m[car + SPEED] >> 3
    if (abs(sideways) & WORD) >= limit:
        m[car + LATERAL_SPEED] = -limit if sideways < 0 else limit
    speed_across = m[car + LATERAL_SPEED]
    m[car + TARGET] = target
    expected = (m[car + LATERAL] + 4 * speed_across) & WORD
    wanted = signed(target - expected - 8 * speed_across) >> 6
    limit = m[car + SPEED] >> 6
    if (abs(wanted) & WORD) >= limit:
        wanted = -limit if wanted < 0 else limit
    m[car + LATERAL_ACCELERATION] = wanted
    index = limit >> 2
    low = wanted & 0xFF
    lean = -(signed(low << 8 | low) >> 2)
    if _BANKED[m.data[car + ALONG + 1]] & 1:
        lean += _BANK_PULL[index]
    lean &= WORD
    m[car + ANGLE_RATE] = signed((signed(lean) >> 2) - m[car + ANGLE]) >> 3
    speed = m[car + SPEED]
    speed -= (abs(signed(lean)) & WORD) * m[car + CORNER_DRAG] >> 16
    speed -= _ROLL_DRAG[index] * m[car + DRAG] >> 16
    speed = (speed + m[car + ACCELERATION]) & WORD
    m[car + SPEED] = 0 if speed & SIGN else speed
