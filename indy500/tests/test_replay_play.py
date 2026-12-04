"""Compare the tape of the Instant Replay (0000:A623, A75E, AFAE, A96A's pointers) with the original in Unicorn.

Usage: uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_replay_play [cases]

A random tape (frames, log of effects with entries on the frames passed), random state of the tape; the data segment and the buffer must be identical.
"""
import collections
import random
import sys

from unicorn import UcError

from indy500.sim import replay, replay_cars as cars, replay_play as rp
from indy500.sim import wall_response as w
from indy500.tests.machine import DATA_IMAGE, PRISTINE, machine
from indy500.tests.test_replay_cars import SEGMENT, run


def main():
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 500
    machine.mem_write(0, PRISTINE)
    rng = random.Random(500)
    seen = collections.Counter()
    for case in range(count):
        m = w.Memory(bytearray(DATA_IMAGE))
        buffer = replay.new_buffer()
        m[0x2C20] = SEGMENT
        frames = [rng.randrange(0, rp.LAST_FRAME + 1, rp.STEP) for _ in range(4)]
        oldest, newest = rng.choice(frames), rng.choice(frames)
        m[rp.OLDEST], m[rp.NEWEST], m[rp.FRAME] = oldest, newest, rng.choice(frames + [oldest, newest])
        m.data[rp.STATE] = rng.choice((0, 0, 1, 2, 4, 8, 3, 5, 9, 12))
        m.data[rp.TOGGLE], m.data[rp.HELD] = rng.randrange(2), rng.randrange(2)
        m.data[0x3087] = rng.randrange(2)
        m[rp.LOG_NEXT] = m[replay.LOG_START] = rng.randrange(replay.LOG_FIRST, replay.LOG_LAST - 14, 14)
        for entry in range(replay.LOG_FIRST, replay.LOG_LAST, replay.LOG_BYTES):
            buffer[entry] = rng.choice(frames + [0xFFFF])
        m[rp.PREVIOUS_ALONG], m[rp.REFERENCE_ALONG] = rng.randrange(0x10000), rng.randrange(0x10000)
        m[0xA8A4] = 0
        for routine, label in ((0xA623, "move"), (0xA75E, "end"), (0xAFAE, "speed")):
            try:
                expected = run(routine, m, buffer)
            except (UcError, RuntimeError) as error:
                sys.exit(f"case {case} {label}: {error}")
            got = w.Memory(bytearray(m.data))
            {"move": lambda: rp.move(got, buffer), "end": lambda: rp.end_of_tape(got), "speed": lambda: rp.speed(got)}[label]()
            if bytes(got.data) != expected:
                where = [f"{i:04X}: {expected[i]:02X} != {got.data[i]:02X}" for i in range(0x10000) if expected[i] != got.data[i]]
                sys.exit(f"case {case} {label} (state {m.data[rp.STATE]}): {where[:10]}")
            seen[label] += 1
    print(f"{count} cases identical: {dict(seen)}")


if __name__ == "__main__":
    main()
