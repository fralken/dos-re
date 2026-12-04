"""Compare the sound of the Instant Replay (0000:A0DD) with the original in Unicorn.

Usage: uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_replay_sound [cases]

Whole races of cars on the list of the replay, a random frame of the tape (places that are the same as the entries' now and then, so that the cars do not move),
a random camera, view, slots (owners, rings, indexes) and state of the sound: the data segment must be identical after the routine.
"""
import collections
import random
import sys

from unicorn import UcError

from indy500.engine import boot
from indy500.gameplay import recording
from indy500.sim import replay_cars as rc
from indy500.race import settings as s
from indy500.sound import replay_sound as rs
from indy500.core.gamefiles import read
from indy500.tests.test_replay_cars import SEGMENT, run


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    rng = random.Random(500)
    seen = collections.Counter()
    for case in range(cases):
        m = boot.initial_memory(read("DEFSET.1"))
        boot.start_session(m, s.RACE, 10, rng.randrange(0x10000))
        buffer = recording.new_buffer()
        m[0x2C20] = SEGMENT
        rc.start(m)
        count = m[rc.COUNT]
        near = rng.randrange(0x10000)
        frame = rng.randrange(0, recording.RING_END, recording.RECORD_BYTES)
        m[rc.FRAME] = frame
        for car in range(count):
            entry = rc.ENTRIES + rc.ENTRY_BYTES * car
            place = (near + rng.randrange(-0x1200, 0x1200)) & 0xFFFF
            m[entry + 8], m[entry + 0xA], m[entry + 0xC] = place, rng.randrange(0x200, 0x3000), rng.randrange(0x10000)
            for field, value in enumerate((place if rng.random() < 0.3 else (place + rng.randrange(-0x40, 0x40)) & 0xFFFF,
                                           (m[entry + 0xA] + rng.randrange(-0x80, 0x80)) & 0xFFFF, rng.randrange(0x10000))):
                buffer[(m[entry + 4] + frame + 2 * field) & 0xFFFF] = value
            record = m[entry + 6]
            m.data[(record + 0x43) & 0xFFFF] = rng.choice((0, 0x80, 0xFF))
        entries = [rc.ENTRIES + rc.ENTRY_BYTES * k for k in range(count)]
        m[rc.NEAREST], m[rc.REFERENCE_ENTRY] = rng.choice(entries), rng.choice(entries)
        # (the list is circular in the order of the places: build it as the original does)
        rc.build(m, buffer)
        frame = (frame + recording.RECORD_BYTES) % (recording.RING_END + recording.RECORD_BYTES)         # A623 has moved to the next frame of the tape
        m[rc.FRAME] = frame
        for entry in entries:                                         # its places: most cars have moved a little
            for field, value in enumerate((m[entry + 8] + (rng.randrange(1, 0x40) if rng.random() < 0.8 else 0),
                                           m[entry + 0xA] + rng.randrange(-0x80, 0x80), rng.randrange(0x10000))):
                buffer[(m[entry + 4] + frame + 2 * field) & 0xFFFF] = value & 0xFFFF
        m[rc.NEAREST] = rng.choice(entries)
        m[rc.CAMERA_LAP] = (near + rng.randrange(-0x600, 0x600)) & 0xFFFF
        m[rs.CAMERA_LATERAL] = rng.randrange(0x10000) if rng.random() < 0.3 else rng.randrange(0x100, 0x1800)
        m.data[rs.VIEW], m.data[rs.WHEEL_BYTE] = rng.randrange(0, 6), rng.randrange(256)
        m.data[rs.TAPE_END] = 1 if rng.random() < 0.1 else 0
        m[rs.SLOT] = rng.choice((0, 2))
        for slot in (0, 2):
            m[rs.OWNER + slot] = rng.choice((0, rng.choice(entries)))
            m[rs.RING + slot], m[rs.INDEX + slot] = 0xB000 + 0x20 * slot, rng.choice(range(0, 16, 2))
            m[rs.SUM + slot] = rng.randrange(0x10000)
            for k in range(8):
                m[0xB000 + 0x20 * slot + 2 * k] = rng.randrange(0x400)
        for step in (0, 2):                                           # the cars that the routine will find may own a slot already (and then the sound goes on)
            found = rs.next_candidate(m, buffer, m[rs.NEAREST], step, frame)
            if found and rng.random() < 0.6:
                m[rs.OWNER + rng.choice((0, 2))] = found[0]
        m[rs.LEADER_FLAG] = rng.choice((0, 1, 0xFFFF))
        m[rs.LEADER_SUM], m[rs.LEADER_INDEX] = rng.randrange(0x10000), rng.choice(range(0, 16, 2))
        m.data[rs.SMOOTH_IN] = rng.randrange(256)
        for k in range(8):
            m[rs.LEADER_RING + 2 * k] = rng.randrange(0x400)
        try:
            expected = run(0xA0DD, m, buffer)
        except (UcError, RuntimeError):
            try:
                rs.update(m, buffer)
            except (ZeroDivisionError, OverflowError):
                seen["both fail"] += 1
                continue
            sys.exit(f"case {case}: the original failed but the rebuild did not")
        try:
            rs.update(m, buffer)
        except (ZeroDivisionError, OverflowError):
            sys.exit(f"case {case}: the rebuild failed but the original did not")
        if bytes(m.data) != expected:
            where = [f"{i:04X}: {expected[i]:02X} != {m.data[i]:02X}" for i in range(0x10000) if expected[i] != m.data[i]]
            sys.exit(f"case {case} (view {m.data[rs.VIEW]}): data differs {where[:12]} ({len(where)} bytes)")
        seen["identical"] += 1
        seen["volume > 0"] += any(m.data[a] for a in (0xA87C, 0xA87D, 0xA87E))
        seen["tape ended"] += bool(m.data[rs.TAPE_END])
        seen["a slot used"] += bool(m[rs.OWNER] or m[rs.OWNER + 2])
        seen["leader sound"] += bool(m.data[rs.LEADER_VOLUME])
    print(f"{cases} cases: {dict(seen)}")


if __name__ == "__main__":
    main()
