"""Compare the cars of the Instant Replay (0000:AA7E, A91A, A091 and AFBF) with the original in Unicorn.

Usage: uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_replay_cars [cases]

A race of 33 cars from the generated states, a random frame of the recording (with equal places now and then, which the sort must treat as the original
does), a random view and camera: after each routine the data segment must be identical.
"""
import collections
import random
import struct
import sys

from unicorn import UcError
from unicorn.x86_const import UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_SP, UC_X86_REG_SS

from indy500.engine import boot
from indy500.gameplay import recording
from indy500.sim import replay_cars as rc
from indy500.race import settings as s
from indy500.core.gamefiles import read
from indy500.core.memory import Memory
from indy500.tests.generated import generated_states
from indy500.tests.machine import DATA, PRISTINE, STACK, STOP, finished, machine

SEGMENT = 0x8000


def run(entry, m, buffer):
    machine.mem_write(DATA, bytes(m.data))
    machine.mem_write(SEGMENT * 16, bytes(buffer.data))
    machine.mem_write(STACK + 0xF000, struct.pack("<H", STOP))
    for register, value in ((UC_X86_REG_CS, 0), (UC_X86_REG_DS, DATA >> 4), (UC_X86_REG_SS, STACK >> 4), (UC_X86_REG_SP, 0xF000)):
        machine.reg_write(register, value)
    finished.clear()
    machine.emu_start(entry, 0, count=2000000)
    if not finished:
        raise RuntimeError(f"the original did not return from {entry:04X}")
    return bytes(machine.mem_read(DATA, 0x10000))


def compare(label, case, m, expected):
    if bytes(m.data) != expected:
        where = [f"{i:04X}: {expected[i]:02X} != {m.data[i]:02X}" for i in range(0x10000) if expected[i] != m.data[i]]
        sys.exit(f"case {case} {label}: data differs {where[:12]} ({len(where)} bytes)")


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 60
    machine.mem_write(0, PRISTINE)
    rng = random.Random(500)
    seen = collections.Counter()
    states = generated_states(cases)
    for case in range(cases):
        if case % 2:
            m = Memory(bytearray(next(states)))
        else:                                                # a whole race: 33 cars in the list
            m = boot.initial_memory(read("DEFSET.1"))
            boot.start_session(m, s.RACE, 10, rng.randrange(0x10000))
        buffer = recording.new_buffer()
        m[0x2C20] = SEGMENT
        try:
            compare("start", case, (rc.start(m), m)[1], run(0xAA7E, m, buffer))
            frame = rng.randrange(0, recording.RING_END, recording.RECORD_BYTES)
            m[rc.FRAME] = frame
            places = [rng.randrange(0x10000) for _ in range(recording.CARS)]                # (the entries use the first `count`)
            if rng.random() < 0.4:
                places = [rng.choice((0x1000, 0x1000, 0x2000, 0x5000)) for _ in range(recording.CARS)]
            if rng.random() < 0.3:
                places = [rng.randrange(0x10) for _ in range(recording.CARS)]
            near = rng.randrange(0x10000)                                 # the camera's place on the lap: the cars of most cases are around it
            if rng.random() < 0.7:
                places = [(near + rng.randrange(-0x1800, 0x1800)) & 0xFFFF for _ in range(recording.CARS)]
            for car in range(m[rc.COUNT]):
                for field, value in enumerate((places[car], rng.randrange(0x10000), rng.randrange(0x10000))):
                    buffer[frame + 6 * car + 2 * field] = value
            for entry in range(recording.LOG_FIRST, recording.LOG_LAST, 14):
                buffer[entry] = 0xFFFF
            m[recording.LOG_START], m[recording.LOG_WRITE], m[0x2F48] = recording.LOG_FIRST, recording.LOG_FIRST, recording.LOG_FIRST
            expected = run(0xA91A, m, buffer)
            rc.build(m, buffer)
            compare("build", case, m, expected)
            m.data[rc.VIEW] = rng.choice((0, 1, 2, 3, 4, 5))
            m[rc.CAMERA_ALONG] = (rc.LAP_START - near) & 0xFFFF if rng.random() < 0.7 else rng.randrange(0x10000)
            m[rc.LEADER_ENTRY] = rc.ENTRIES + rc.ENTRY_BYTES * rng.randrange(m[rc.COUNT])
            expected = run(0xA091, m, buffer)
            rc.nearest(m)
            compare("nearest", case, m, expected)
            expected = run(0xAFBF, m, buffer)
            rc.visible(m)
            compare("visible", case, m, expected)
        except (UcError, RuntimeError) as error:
            sys.exit(f"case {case}: {error}")
        seen["identical"] += 1
        seen[f"view {m.data[rc.VIEW]}"] += 1
        seen["cars listed"] += m[rc.LIST]
    print(f"{cases} cases: {dict(sorted(seen.items()))}")


if __name__ == "__main__":
    main()
