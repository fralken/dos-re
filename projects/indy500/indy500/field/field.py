"""Rebuilt logic: one step of all the cars of the field (original 0000:8732-88E4).

The player's record is brought up to date from the real car, the cars move and are put in
order, the crashed cars are kept between the walls, the player's contacts and those of the
crashed cars are tested, then the behaviour and steering of four cars run (the whole field in
eight steps, the player's record every eight steps). Left out: the replay buffer and the
camera (9D63), and the graphical effects (their arguments are returned).
"""
from indy500.field import cars as c
from indy500.field import crash
from indy500.field import player
from indy500.field import special
from indy500.field.behaviour import Incident
from indy500.race.laps import PLAYER

ROTATION = 0x9A30               # the next car whose behaviour runs
END_OF_RECORDS = 0xA31E
OTHERS_START = PLAYER + 0x44
PER_STEP = 4
CRASHED_LIST = crash.CRASHED


def car_step(m, car):
    """89BA with the crash behaviour: behaviour, then steering (not for crashed or retired)."""
    try:
        special.car_step(m, car)
    except special.Retired:
        pass
    except Incident:
        crash.crash_start(m, 0, car)
        crash.crash_motion(m, car)
    except special.NotRebuilt:
        if m[car + c.BEHAVIOUR] != special.CRASH:
            raise
        crash.crash_motion(m, car)


def crashed_cars(m):
    car = m[CRASHED_LIST]
    while car:
        yield car
        car = m[car + crash.CRASHED_NEXT]


DEMO_CRASH = 0x3088             # the demo sets it to 1 to make the player's car crash, and the step to FFh


def demo_player(m):
    """88E5-8911 with 0272 = 1 (the demo): the player's record is a car like the others; once, when `3088` is 1, its behaviour becomes the crash (9614) and it
    is put first in the list of the crashed cars."""
    if m.data[DEMO_CRASH] == 1:
        m.data[DEMO_CRASH] = 0xFF
        if m[PLAYER + c.BEHAVIOUR] != special.CRASH:
            m[PLAYER + c.BEHAVIOUR] = special.CRASH
            m[PLAYER + crash.CRASHED_NEXT] = m[CRASHED_LIST]
            m[CRASHED_LIST] = PLAYER
    car_step(m, PLAYER)


def field_step(m):
    """8732-88E4. Return (calls of 4F52, argument lists of the effect routine C8D1)."""
    calls, effects = [], []
    if m.data[player.REPLAY_FLAG] != 1:                 # 92DB returns at once in the demo: there is no real car
        player.sync_record(m)
    c.move_cars(m)
    for car in list(crashed_cars(m)):
        effects += crash.crashed_wall(m, car)
    m[crash.PAIR_COUNT] = 0
    if m.data[player.REPLAY_FLAG] != 1:
        found_calls, found = player.contacts(m)
        calls += found_calls
        effects += found
    for car in list(crashed_cars(m)):
        effects += crash.crashed_contacts(m, car)
    car = m[ROTATION]
    for _ in range(PER_STEP):
        car_step(m, car)
        car += 0x44
    if car == END_OF_RECORDS:
        if m.data[player.REPLAY_FLAG] == 1:
            demo_player(m)
        else:
            try:
                special.run_behaviour(m, PLAYER)
            except special.Retired:
                pass
        car = OTHERS_START
    m[ROTATION] = car
    return calls, effects
