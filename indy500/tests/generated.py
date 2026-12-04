"""States of the game for the tests of the whole step, made from the files of the game.

A state is the car of a settings file started in a session and then driven for a while by the
rebuilt logic with random keys, so that it holds a running car (hot tyres, used fuel, weight
moved). The tests give each state to the original and to the rebuild: where the states come
from does not matter, only that the two agree on them.
"""
import random

from indy500.engine import boot
from indy500.race import car_choice, laps
from indy500.field import special
from indy500.race import settings as s
from indy500.field.field import field_step
from indy500.core.gamefiles import read
from indy500.gameplay.world import world_step
from indy500.tests.machine import events

SOUND = 0x3B89                                  # the routine that opens a panel
SETTINGS = ("DEFSET.1", "DEFSET.2", "DEFSET.3")
KEYS = (0x48, 0x4B, 0x4D, 0x30, 0x2D, 0x2E)     # up, left, right, brake, reverse, hold speed


def note_sound(uc, address, size, data):
    from unicorn.x86_const import UC_X86_REG_BX
    if address == SOUND:
        events.append(("panel", uc.reg_read(UC_X86_REG_BX)))


def generated_states(count, seed=500):
    """`count` data images of cars in play, the same every time for the same seed."""
    rng = random.Random(seed)
    for _ in range(count):
        name = rng.choice(SETTINGS)
        m = boot.initial_memory(read(name))
        car_choice.choose(m, car_choice.car_of_file(name))      # the car of the file: its number and its engine
        kind = rng.choice((s.PRACTICE, s.QUALIFYING, s.RACE))
        x, y = boot.start_session(m, kind, rng.choice((10, 60)), rng.randrange(0x10000))
        boot.place_car(m, x, y)
        for step in range(rng.choice((0, 5, 40, 150, 400))):
            if step % 20 == 0:
                held = {key for key in KEYS if rng.random() < 0.4} | {0x48}
            try:
                world_step(m, held)
                laps.laps_and_pit(m)
                field_step(m)
            except (ZeroDivisionError, OverflowError, RuntimeError, special.NotRebuilt):
                break
        yield bytes(m.data)
