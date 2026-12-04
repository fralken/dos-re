"""Rebuilt logic: the rules of a race (original 0000:3639-3715, 7E43-7F4C and 893E-89B9).

An accident brings the yellow flag after a pause (when the race has the rule): the cars line up
behind the leader, the player's throttle is limited so as to keep the place in the line, the
crashed cars are towed away, and the green flag comes back when the leader reaches the
stretch of the finish line. The finish and the last lap are also flagged here. Names are
interpretations (see docs/indy500/notes.md).
"""
from indy500.field import cars as c
from indy500.field import special as s
from indy500.field.behaviour import abs16, distance, random
from indy500.field.crash import CRASHED, CRASHED_NEXT
from indy500.core.fixed_math import signed
from indy500.race.laps import FLAG_STATE, LAP_FLAG, PLAYER, STANDINGS
from indy500.field.special import gap, join_queue, leave_queue, player_route
from indy500.physics.wall_response import OPTIONS

PIT_OPEN, CRASH_TIMER = 0xA51C, 0xA51D
TOW_TIME, TOW_WAIT = 0xA510, 0xA512
PREVIOUS_FINISHED = 0x9859
THROTTLE_LIMIT = 0x9845
FINISH_EFFECT = 0x986F
CAUTION_PLAYER, PLAYER_ROUTE = 0x893E, 0x8918
CAUTION_LAPS = 5
YELLOW_RULE = 0x01              # bit of the options: the race has the yellow flag
CRASH_DELAY = 0x4B
RESTART_ZONE = (0xFA0, 0x1770)
GONE = 0xD8F0                   # lateral position of a car taken away
REDRAW = 0x9854
EVENT_FINISH, EVENT_WINNER = ("event", 0x18), ("event", 0x28)
EFFECT_WINNER = ("effect", 0xC4AF)


def s16(value):
    return signed(value & 0xFFFF)


def caution_start(m):
    """7E43-7F01: line the cars up behind the leader and send some to the pits."""
    m.data[PIT_OPEN] = 0xFF
    m[TOW_TIME] = m[TOW_WAIT] = 0xBB8
    first, leader = m[c.FIRST_CAR], m[c.LEADER]
    m[s.PIT_LAST] = leader
    value, previous, car = 0x80, 0, leader
    while True:
        m.data[car + s.LAPS_DONE] = value
        if car == first:
            value = 0x7F
        m[car + s.QUEUE] = previous
        previous, car = car, m[car + c.NEXT]
        if car == leader:
            break
    if m.data[leader + c.LAPS_LEFT] >= CAUTION_LAPS:
        car = leader
        while True:
            number = ((random(m) & 0xF) + CAUTION_LAPS) & 0xFF
            counter = m.data[car + c.COUNTDOWN]
            if number >= counter and counter < m.data[car + c.LAPS_LEFT]:
                odd = number & 1
                if not odd:
                    odd = int(m[car + c.ALONG] < 0x3246)
                chosen = bool(odd)
                if not odd and m[car + c.BEHAVIOUR] == s.DRIVING:
                    m[car + c.BEHAVIOUR] = s.PIT_ROUTE
                    chosen = True
                if chosen and m.data[car + c.COUNTDOWN]:
                    m.data[car + c.COUNTDOWN] = odd
            car = m[car + c.NEXT]
            if car == leader:
                break
    car = first
    while True:
        behaviour = m[car + c.BEHAVIOUR]
        if behaviour == s.DRIVING:
            behaviour = s.FOLLOWING
        if behaviour == s.PIT_ROUTE:
            behaviour = s.FOLLOW_QUEUE
        m[car + c.BEHAVIOUR] = behaviour
        if m.data[car + s.ON_ROUTE]:
            leave_queue(m, car)
        car = m[car + c.PREVIOUS]
        if car == first:
            break
    if m.data[0x0272] != 1:
        m[THROTTLE_LIMIT] = 0x6000
        m[PLAYER + c.BEHAVIOUR] = CAUTION_PLAYER


def green_flag(m):
    """7F4D-7F8A: the cars drive freely again."""
    m.data[PIT_OPEN] = 0
    first = car = m[c.FIRST_CAR]
    while True:
        behaviour = m[car + c.BEHAVIOUR]
        if behaviour == s.FOLLOWING:
            behaviour = s.DRIVING
        if behaviour == s.FOLLOW_QUEUE:
            behaviour = s.PIT_ROUTE
        m[car + c.BEHAVIOUR] = behaviour
        car = m[car + c.PREVIOUS]
        if car == first:
            break
    if m.data[0x0272] != 1:
        m[THROTTLE_LIMIT] = 0xFFFF
        m[PLAYER + c.BEHAVIOUR] = PLAYER_ROUTE


def tow_away(m):
    """7F02-7F4C: take away the oldest crashed car once the player is well clear of it."""
    car = m[CRASHED]
    if not car:
        return
    if m[TOW_WAIT]:
        m[TOW_WAIT] = (m[TOW_WAIT] - 1) & 0xFFFF
        return
    if abs16(distance(m, PLAYER, car)) < 0x7D0:
        return
    m[car + c.LATERAL] = m[car + c.TARGET] = GONE
    m[car + c.BEHAVIOUR] = s.RETIRED
    m[CRASHED] = m[car + CRASHED_NEXT]
    m[TOW_TIME] = m[TOW_TIME] >> 1
    m[TOW_WAIT] = m[TOW_TIME]


def caution_player(m, car):
    """893E-89B9: the player's record in a caution; the throttle limit keeps its place."""
    saved = m.data[car + s.ON_ROUTE]
    player_route(m, car)
    if saved != m.data[car + s.ON_ROUTE]:
        if saved:
            join_queue(m, car)
        else:
            leave_queue(m, car)
    ahead = m[car + s.QUEUE]
    if not ahead:
        m[THROTTLE_LIMIT] = 0 if m[car + c.SPEED] >= s.FOLLOW_SPEED else 0x3000
        return
    m[THROTTLE_LIMIT] = 0x6000
    along, carry, below = gap(m, car, ahead)
    if carry:
        m[THROTTLE_LIMIT] = 0
        return
    if not below:
        m[THROTTLE_LIMIT] = 0xFFFF
        return
    closing = (m[car + c.SPEED] - m[ahead + c.SPEED]) & 0xFFFF
    if not closing & 0x8000:
        closing = (closing << 2) & 0xFFFF
    closing = s16(closing) >> 1 & 0xFFFF
    along = (along - 0x21C - closing) & 0xFFFF
    if not along & 0x8000:
        along = 0
    along = (-along) & 0xFFFF
    along = min(along, 0x168)
    m[THROTTLE_LIMIT] = (m[THROTTLE_LIMIT] - (along * m[THROTTLE_LIMIT]) // 0x168) & 0xFFFF


s.EXTRA_BEHAVIOURS[CAUTION_PLAYER] = lambda m, car: caution_player(m, car)


def director(m):
    """3639-3715: the flags of a race, every step (the caller checks that it is a race).

    Return the calls made.
    """
    calls = []
    flags = m.data[PLAYER + c.FLAGS]
    previous, m.data[PREVIOUS_FINISHED] = m.data[PREVIOUS_FINISHED], flags
    if previous ^ flags:
        calls.append(STANDINGS)
        m.data[REDRAW] = 0xFF
        m.data[FLAG_STATE] = m.data[FLAG_STATE] & 0xFB | 0x18
        if m[c.LEADER] == PLAYER:
            m.data[FINISH_EFFECT] |= 4
            calls += [EFFECT_WINNER, EVENT_FINISH, EVENT_WINNER]
        return calls
    if not m.data[OPTIONS] & YELLOW_RULE:
        if not m.data[CRASH_TIMER]:
            m.data[FLAG_STATE] = m.data[FLAG_STATE] & 0xFD | 0x01
        else:
            if m.data[CRASH_TIMER] == CRASH_DELAY:
                m.data[FLAG_STATE] = m.data[FLAG_STATE] & 0xFE | 0x12
            m.data[CRASH_TIMER] -= 1
    elif not m.data[FLAG_STATE] & 2:
        if m.data[CRASH_TIMER]:
            m.data[CRASH_TIMER] -= 1
            if not m.data[CRASH_TIMER]:
                m.data[FLAG_STATE] = m.data[FLAG_STATE] & 0xFE | 0x12
                caution_start(m)
    elif m[CRASHED]:
        tow_away(m)
    else:
        leader = m[c.LEADER]
        if RESTART_ZONE[0] <= m[leader + c.ALONG] < RESTART_ZONE[1]:
            m.data[FLAG_STATE] = m.data[FLAG_STATE] & 0xFD | 0x11
            green_flag(m)
    if m.data[LAP_FLAG] & 1 and m.data[m[c.LEADER] + c.LAPS_LEFT] == 1:
        m.data[FLAG_STATE] |= 0x14
    return calls
