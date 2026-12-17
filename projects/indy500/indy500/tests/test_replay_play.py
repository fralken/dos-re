"""Compare the tape of the Instant Replay (0000:A623, A75E, AFAE, A96A's pointers) with the original in Unicorn.

Usage: uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_replay_play [cases]

A random tape (frames, log of effects with entries on the frames passed), random state of the tape; the data segment and the buffer must be identical.
"""
import collections
import random
import sys

from unicorn import UcError

from indy500.gameplay import recording
from indy500.replay import cars as cars, play as rp
from indy500.core.memory import Memory
from indy500.sound import layer as sound
from indy500.tests.machine import DATA_IMAGE, PRISTINE, header, image, machine
from indy500.tests.test_replay_cars import SEGMENT, run


class QuietLayer(sound.SoundLayer):
    """The layer with C5B2 and C540 as `ret`, as in the machine."""
    def stop_car_sounds(self):
        pass

    def start_car_sounds(self):
        pass


def main():
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 500
    machine.mem_write(0, PRISTINE)
    rng = random.Random(500)
    seen = collections.Counter()
    for case in range(count):
        m = Memory(bytearray(DATA_IMAGE))
        buffer = recording.new_buffer()
        m[0x2C20] = SEGMENT
        frames = [rng.randrange(0, rp.LAST_FRAME + 1, rp.STEP) for _ in range(4)]
        oldest, newest = rng.choice(frames), rng.choice(frames)
        m[rp.OLDEST], m[rp.NEWEST], m[rp.FRAME] = oldest, newest, rng.choice(frames + [oldest, newest])
        m.data[rp.STATE] = rng.choice((0, 0, 1, 2, 4, 8, 3, 5, 9, 12))
        m.data[rp.TOGGLE], m.data[rp.HELD] = rng.randrange(2), rng.randrange(2)
        m.data[0x3087] = rng.randrange(2)
        m[rp.LOG_NEXT] = m[recording.LOG_START] = rng.randrange(recording.LOG_FIRST, recording.LOG_LAST - 14, 14)
        for entry in range(recording.LOG_FIRST, recording.LOG_LAST, recording.LOG_BYTES):
            buffer[entry] = rng.choice(frames + [0xFFFF])
        m[rp.PREVIOUS_ALONG], m[rp.REFERENCE_ALONG] = rng.randrange(0x10000), rng.randrange(0x10000)
        m[0xA8A4] = 0
        pressed = {k for k in rp.KEYS if k not in ("ctrl", "lshift", "rshift") and rng.random() < 0.25}
        m.data[sound.FLAGS] = rng.randrange(256)                                  # Ctrl-S: C368
        for address in (0x1650, 0x167C, 0x167E, 0x1680, 0x96FE):                 # the messages and the pause (P: 4F52, 3811)
            m[address] = rng.choice((0, rng.randrange(0x10000)))
        m.data[0x986D] = rng.randrange(256)
        down = {k for k in ("ctrl", "lshift", "rshift") if rng.random() < 0.4}
        m.data[0x30AC] = rng.choice((5, 6))
        m.data[0x2F4F] = rng.randrange(m.data[0x30AC])
        for key, address in rp.KEYS.items():                  # the keyboard table in the code segment: 0xFF a key just pressed, 1 one that is down
            machine.mem_write(address, bytes([0xFF if key in pressed else 1 if key in down else 0]))
        for routine, label in ((0xA623, "move"), (0xA75E, "end"), (0xAFAE, "speed"), (0xA798, "keys")):
            if label == "keys":                               # P: the real 4F52 (machine.py makes it a `ret`), without the sound of the pause
                machine.mem_write(0x4F52, image[header + 0x4F52:header + 0x4F53])
                machine.mem_write(0xC5B2, b"\xc3")
                machine.mem_write(0xC540, b"\xc3")
            try:
                expected = run(routine, m, buffer)
            except (UcError, RuntimeError) as error:
                sys.exit(f"case {case} {label}: {error}")
            finally:
                for address in (0x4F52, 0xC5B2, 0xC540):
                    machine.mem_write(address, PRISTINE[address:address + 1])
            got = Memory(bytearray(m.data))
            {"move": lambda: rp.move(got, buffer), "end": lambda: rp.end_of_tape(got), "speed": lambda: rp.speed(got),
             "keys": lambda: rp.keys(got, pressed, down, QuietLayer(got, None))}[label]()
            if bytes(got.data) != expected:
                where = [f"{i:04X}: {expected[i]:02X} != {got.data[i]:02X}" for i in range(0x10000) if expected[i] != got.data[i]]
                sys.exit(f"case {case} {label} (state {m.data[rp.STATE]}, keys {sorted(pressed)} {sorted(down)}): {where[:10]}")
            seen[label] += 1
    print(f"{count} cases identical: {dict(seen)}")


if __name__ == "__main__":
    main()
