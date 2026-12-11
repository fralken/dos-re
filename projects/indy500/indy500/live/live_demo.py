"""The demo of the opening in the running game (Spice86) against the rebuilt demo (`engine/demo.py`).

    python3 -m indy500.live.live_demo

Start the game with /A and let the credits run to the demo (do not press a key). The script waits for the first frames of the demo, notes the tick counter (the
seed of the race is the counter a few ticks earlier), waits until the tape holds about 880 frames (the last section, where the player's car crashes), reads the
tape of the replay and compares its frames (the places along the lap, the lateral places and the directions of the 33 cars) with those of the rebuilt demo for
the seeds near the tick counter. Prints the seed that matches and the number of differing words.
"""
import struct
import sys
import time

from indy500.engine.demo import Demo
from indy500.live.replay_frames import read

DS, TAPE_FRAMES, WAIT_FRAMES = 0x1600, 300, (880, 895)
COUNTER, SESSION, TICKS, SEGMENT = 0x307E, 0x9560, 0x9865, 0x2C20
FRAME_BYTES, CARS = 198, 33


def word(segment, offset):
    return struct.unpack("<H", read(segment, offset, 2))[0]


def main():
    ticks, start = None, time.time()
    while time.time() - start < 400:
        time.sleep(0.2)
        counter = word(DS, COUNTER)
        if ticks is None and 0 < counter < 8 and word(DS, SESSION) == 2:
            ticks = word(DS, TICKS)
            print(f"the demo started, counter {counter}, ticks {ticks}")
        if ticks is not None and WAIT_FRAMES[0] <= counter <= WAIT_FRAMES[1]:
            break
    else:
        sys.exit("the demo did not reach its last section: is the game at the credits, with no key pressed?")
    at_read = word(DS, COUNTER)
    tape = read(word(DS, SEGMENT), 0, 0xE742)               # 299 frames (the last slot of the ring is not read)
    after_read = word(DS, COUNTER)                          # the game goes on while the tape is read: the frames after `at_read` are not in it, and as many of the oldest are overwritten
    total = after_read + 1
    original = lambda frame: [struct.unpack_from("<HHH", tape, (frame % TAPE_FRAMES) * FRAME_BYTES + car * 6) for car in range(CARS)]
    results = []
    for seed in range(ticks - 40, ticks + 1):
        demo, differing = Demo(seed), 0
        for frame in range(total):
            demo.step()
            slot = frame % TAPE_FRAMES
            if after_read - TAPE_FRAMES + 3 <= frame <= at_read and slot != TAPE_FRAMES - 1:
                buffer = demo.buffer
                mine = [(buffer[slot * FRAME_BYTES + car * 6], buffer[slot * FRAME_BYTES + car * 6 + 2], buffer[slot * FRAME_BYTES + car * 6 + 4]) for car in range(CARS)]
                differing += sum(mine[car] != original(frame)[car] for car in range(CARS))
        results.append((differing, seed))
    results.sort()
    print(f"frames compared {at_read - after_read + TAPE_FRAMES - 2} of the last {TAPE_FRAMES}, the best seeds (differing cars, seed): {results[:3]}")
    sys.exit(0 if results[0][0] == 0 else 1)


if __name__ == "__main__":
    main()
