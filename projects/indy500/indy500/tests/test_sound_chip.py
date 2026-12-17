"""The sound of a race and of its Instant Replay, from the game to the chip: the rebuilt game drives (the engine and the nearby cars, 3360, every
step; the effects of the hits) and then plays the tape back (A0DD every frame), with the sound layer ticked 60 times a second (four ticks a step);
every call that the layer makes to the driver goes both to the original AdLib driver in Unicorn and to the rebuilt one, and the writes to the chip
after each call must be identical.

    uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_sound_chip [steps] [frames] [seed]

The parts are compared on their own elsewhere (test_car_sound, test_replay_sound, test_sound_layer, test_adlib); this runs them together on the values
of real driving and of a real tape.
"""
import collections
import random
import sys

from indy500.drivers.adlib import AdlibDriver
from indy500.engine.game import Game, starting_state
from indy500.gameplay import recording
from indy500.race import settings as s
from indy500.replay import play as replay_play
from indy500.sound import layer as sound
from indy500.core.memory import Memory
from indy500.tests.adlib_oracle import AdlibDriver as Original

TICKS_PER_STEP = 4                          # the timer of the game runs at 60 Hz, the steps at 15 a second
EFFECT_ENTRIES = {"crash": 0x12, "effect 7": 0x15, "effect 8": 0x18, "effect 9": 0x1B}
THROTTLE, LEFT, RIGHT, BRAKE = 0x48, 0x4B, 0x4D, 0x30


class Both:
    """A driver for the sound layer: each call to the original and to the rebuild, their writes to the chip compared."""

    def __init__(self):
        self.original, self.rebuilt = Original(), AdlibDriver()
        self.seen = collections.Counter()

    def _compare(self, name, before):
        expected = [(port, value) for _, port, value in self.original.last]
        got = self.rebuilt.writes[before:]
        if expected != got:
            sys.exit(f"call {sum(self.seen.values())} ({name}): the writes to the chip differ\n{expected[:12]}\n{got[:12]}")
        self.seen[name] += 1
        self.seen["writes"] += len(got)

    def _call(self, name, entry, rebuilt, **registers):
        before = len(self.rebuilt.writes)
        self.original.call(entry, **registers)
        rebuilt()
        self._compare(name, before)

    def update(self, di, si, bp, ax, bl, bh, dl, dh):
        arguments = dict(di=di, si=si, bp=bp, ax=ax, bl=bl, bh=bh, dl=dl, dh=dh)
        self._call("update", "update", lambda: self.rebuilt.update(**arguments), **arguments)

    def start_effect(self, name, strength):
        self._call(name, EFFECT_ENTRIES[name], lambda: self.rebuilt.start_effect(name, strength), dl=strength)

    def reset(self):
        self._call("reset", 0x21, self.rebuilt.reset)

    def stop(self):
        self._call("stop", 0x06, self.rebuilt.stop)

    def start_engine(self):
        self._call("start_engine", 0x09, self.rebuilt.start_engine)

    def stop_engine(self):
        self._call("stop_engine", 0x0C, self.rebuilt.stop_engine)


def car_sounds(m, driver):
    """The sound layer on the memory of a car that starts (as `frontends.platform.audio.new_driver_and_layer`): the car sounds on."""
    m.data[sound.FLAGS], m.data[sound.WAITING] = 4, 1
    layer = sound.SoundLayer(m, driver)
    layer.start_car_sounds()
    return layer


def main():
    steps = int(sys.argv[1]) if len(sys.argv) > 1 else 900
    frames = int(sys.argv[2]) if len(sys.argv) > 2 else 400
    rng = random.Random(int(sys.argv[3]) if len(sys.argv) > 3 else 7)
    driver = Both()
    game = Game(starting_state(), session=s.RACE, laps=10)
    m = game.m
    layer = car_sounds(m, driver)
    keys = {THROTTLE}
    for step in range(steps):
        if rng.random() < 0.1:                   # a driver who steers about and brakes now and then, so that the car meets walls and cars
            keys = {THROTTLE} | {rng.choice((LEFT, RIGHT, BRAKE, THROTTLE))}
        if game.step(keys) is None:
            sys.exit(f"step {step}: {game.error}")
        for _ in range(TICKS_PER_STEP):
            layer.timer()
    driving = dict(driver.seen)
    tape = Memory(bytearray(m.data))
    buffer = Memory(bytearray(game.replay.data))
    stack = Memory(bytearray(game.stack.data))
    layer = car_sounds(tape, driver)
    replay_play.start(tape)
    played = 0
    for frame in range(frames):
        pressed = {rng.choice(("space", "right", "left"))} if rng.random() < 0.03 else set()
        if replay_play.step(tape, buffer, stack, pressed) or tape.data[replay_play.OVER]:
            tape.data[replay_play.OVER] = 0
        for _ in range(TICKS_PER_STEP):
            layer.timer()
        played += 1
    replay = {key: value - driving.get(key, 0) for key, value in driver.seen.items()}
    print(f"{steps} steps of a race and {played} frames of its replay: the writes to the chip identical; "
          f"driving {driving}; replay {replay}; frames recorded {m[recording.FRAMES]}")


if __name__ == "__main__":
    main()
