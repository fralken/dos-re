"""Choosing the car (the garage menu, BE26): three cars, each with its default setup and its engine.

The menu loads the setup file of the car (BAE6 takes `car + 3` as the index in the table of file names at 358Bh:
DEFSET.2 for the car 0, DEFSET.1 for 1, DEFSET.3 for 2), stores the car in `348Ah` (it is also the number of the dashboard:
0 red, 1 blue, 2 yellow) and 379E sets the constants of the engine. Two engines exist: the red car has its own (more
power, higher revolutions, a different rise and fall of the power curve), the blue and the yellow car share the other,
which the executable holds as its initial values. The sound uses `348Ah` too (`sim/car_sound.py`).
"""
CAR = 0x348A
CAR_FILES = ("DEFSET.2", "DEFSET.1", "DEFSET.3")
PLAYER_FLAGS = 0x9A5A + 0x43
PLAYER_LIVERY = 0x9A5A + 0x19
# The livery word of the player's car (the two colours that replace the template's 0Ch and 09h in the sprite): the game's setup chooses it, the car
# initialisation (7D57) leaves the player's alone. Measured for the blue car (0909h in the game); the red and the yellow are the same pair of the colour of the
# car (an assumption: nothing of the game was captured for them).
LIVERY = (0x0C0C, 0x0909, 0x0E0E)
# 97A6h: the factor of the flow, 97A8h and 97AAh the revolutions to shift up and down, 97ACh and 97AEh the rise and the fall
# of the power, 97B0h the safe revolutions, 97B2h the wear factor, and the flags of the player's record
RED_ENGINE = ((0x97A6, 0x470), (0x97A8, 0x109A), (0x97AA, 0x76C), (0x97AC, 0x7C2), (0x97AE, 0x3F60), (0x97B0, 0x122A),
              (0x97B2, 72))
OTHER_ENGINE = ((0x97A6, 0x352), (0x97A8, 0x1676), (0x97AA, 0x9C4), (0x97AC, 0x5C0), (0x97AE, 0x29DF), (0x97B0, 0x1770),
                (0x97B2, 18))


def car_of_file(name):
    """The car whose setup a file holds: DEFSET.2, DEFSET.1, DEFSET.3 are the cars 0, 1, 2; SETTING.n the car n - 1."""
    if name.upper().startswith("DEFSET."):
        return CAR_FILES.index(name.upper()) if name.upper() in CAR_FILES else 1
    if name.upper().startswith("SETTING.") and name[-1] in "123":
        return int(name[-1]) - 1
    return 1


def engine_constants(m, car):
    """379E: the constants of the engine of the car (the red one has its own) and the flags of the player's car (91h for the red, 11h)."""
    values, flags = (RED_ENGINE, 0x91) if car == 0 else (OTHER_ENGINE, 0x11)
    for address, value in values:
        m[address] = value
    m.data[PLAYER_FLAGS] = flags


def choose(m, car):
    """The car in the memory of the game, after its setup was loaded: the number and the engine."""
    m[CAR] = car
    engine_constants(m, car)
