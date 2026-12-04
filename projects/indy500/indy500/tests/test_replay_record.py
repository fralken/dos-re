"""Compare the recording of the replay (0000:9D63 and the log 9D16) with the original in Unicorn.

Usage: uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_replay_record [cases]

Random records of the 33 cars, ring and log pointers, log entries that are about to be overwritten, sessions and lists of cars to follow: the data
segment and the replay segment must be identical after the original and the rebuild have recorded a frame and logged an effect.
"""
import collections
import random
import struct
import sys

from unicorn import UcError
from unicorn.x86_const import UC_X86_REG_BP, UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_SP, UC_X86_REG_SS

from indy500.gameplay import recording
from indy500.core.memory import Memory
from indy500.tests.machine import DATA, DATA_IMAGE, PRISTINE, STACK, STOP, finished, machine

RECORD, LOG, START = 0x9D63, 0x9D16, 0x9CBF
SEGMENT = 0x8000


def run(entry, m, buffer, bp=None):
    machine.mem_write(DATA, bytes(m.data))
    machine.mem_write(SEGMENT * 16, bytes(buffer.data))
    for register, value in ((UC_X86_REG_CS, 0), (UC_X86_REG_DS, DATA >> 4), (UC_X86_REG_SS, STACK >> 4), (UC_X86_REG_SP, 0xF000)):
        machine.reg_write(register, value)
    if bp is not None:
        machine.reg_write(UC_X86_REG_BP, bp)
    machine.mem_write(STACK + 0xF000, struct.pack("<H", STOP))
    finished.clear()
    machine.emu_start(entry, 0, count=100000)
    return finished, bytes(machine.mem_read(DATA, 0x10000)), bytes(machine.mem_read(SEGMENT * 16, 0x10000))


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 500
    machine.mem_write(0, PRISTINE)
    rng = random.Random(500)
    seen = collections.Counter()
    for case in range(cases):
        m = Memory(bytearray(DATA_IMAGE))
        buffer = recording.new_buffer()
        m[0x2C20] = SEGMENT
        for car in range(recording.CARS):
            for field in (6, 8, 10):
                m[recording.FIRST_RECORD - 6 + 0x44 * car + field] = rng.randrange(0x10000)
        m[recording.WRITE] = rng.choice((0, rng.randrange(0, recording.RING_END, 6), recording.RING_END - 4, recording.RING_END))
        m[recording.FRAMES] = rng.choice((0, rng.randrange(0, 300), 299, 300))
        m[recording.LOG_START] = rng.choice((recording.LOG_FIRST, rng.randrange(recording.LOG_FIRST, recording.LOG_LAST, 2)))
        m[recording.LOG_WRITE] = rng.choice((recording.LOG_FIRST, rng.randrange(recording.LOG_FIRST, recording.LOG_LAST, 2), recording.LOG_LAST - 6))
        for entry in range(recording.LOG_FIRST, recording.LOG_LAST, 14):             # log entries, some stamped with the next write place
            buffer[entry] = rng.choice((0xFFFF, m[recording.WRITE], rng.randrange(0x10000), (m[recording.WRITE] + 198) & 0xFFFF))
        m.data[recording.SESSION] = rng.choice((0, 1, 2, 2))
        m[recording.LEADER] = rng.randrange(0x10000)
        pairs = rng.randrange(0, 5)
        m[recording.FOLLOW] = 0x2F00
        for number in range(pairs):
            m[0x2F00 + 4 * number], m[0x2F02 + 4 * number] = rng.choice((1, 1, 2, 5)), rng.randrange(0x10000)
        m[0x2F00 + 4 * pairs] = 0
        m[0x2F02 + 4 * pairs] = rng.randrange(0x10000)
        args = [rng.randrange(0x10000) for _ in range(6)]
        frame = 0xF010
        for number, value in enumerate(args):                       # the arguments at BP+2 ... BP+0Ch
            machine.mem_write(STACK + frame + 2 + 2 * number, struct.pack("<H", value))
        try:
            done, data1, segment1 = run(RECORD, m, buffer)
            if not done:
                sys.exit(f"case {case}: the original did not return (record)")
            data2 = data1
            done, data2, segment2 = run(LOG, Memory(bytearray(data1)), Memory(bytearray(segment1)), bp=frame)
            if not done:
                sys.exit(f"case {case}: the original did not return (log)")
        except UcError as error:
            sys.exit(f"case {case}: {error}")
        recording.record_frame(m, buffer)
        if bytes(m.data) != data1 or bytes(buffer.data) != segment1:
            where = [i for i in range(0x10000) if m.data[i] != data1[i]]
            where_buffer = [i for i in range(0x10000) if buffer.data[i] != segment1[i]]
            sys.exit(f"case {case}: record differs in the data at {[hex(i) for i in where[:6]]}, in the buffer at {[hex(i) for i in where_buffer[:6]]}")
        recording.log_effect(m, buffer, args[0], args[1], args[2], args[3], args[4], args[5])
        if bytes(m.data) != data2 or bytes(buffer.data) != segment2:
            where = [i for i in range(0x10000) if m.data[i] != data2[i]]
            where_buffer = [i for i in range(0x10000) if buffer.data[i] != segment2[i]]
            sys.exit(f"case {case}: log differs in the data at {[hex(i) for i in where[:6]]}, in the buffer at {[hex(i) for i in where_buffer[:6]]}")
        done, data3, segment3 = run(START, Memory(bytearray(data2)), Memory(bytearray(segment2)))
        if not done:
            sys.exit(f"case {case}: the original did not return (start)")
        if m.data[recording.SESSION] == 2:                # the original clears the list through ES = 1483h, which here is not the data segment
            data3 = data3[:recording.FOLLOW_AREA] + bytes(2 * recording.FOLLOW_WORDS) + data3[recording.FOLLOW_AREA + 2 * recording.FOLLOW_WORDS:]
        recording.start(m, buffer)
        if bytes(m.data) != data3 or bytes(buffer.data) != segment3:
            where = [i for i in range(0x10000) if m.data[i] != data3[i]]
            where_buffer = [i for i in range(0x10000) if buffer.data[i] != segment3[i]]
            sys.exit(f"case {case}: start differs in the data at {[hex(i) for i in where[:6]]}, in the buffer at {[hex(i) for i in where_buffer[:6]]}")
        seen["identical"] += 1
        seen[f"session {m.data[recording.SESSION]}"] += 1
    print(f"{cases} cases: {dict(seen)}")


if __name__ == "__main__":
    main()
