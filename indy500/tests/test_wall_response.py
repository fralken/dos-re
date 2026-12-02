"""Differential test of the wall response against the original bytes in Unicorn.

Usage: uv run --with unicorn python -m indy500.tests.test_wall_response [cases]

Each case runs 0000:44E0 and the rebuild on the same random game state and compares the
whole 64 KB data segment and the events sent to 0000:4F52.
"""
import collections, random, struct, sys

from unicorn import UC_ARCH_X86, UC_HOOK_CODE, UC_MODE_16, Uc, UcError
from unicorn.x86_const import (UC_X86_REG_BX, UC_X86_REG_CS, UC_X86_REG_DS,
                               UC_X86_REG_IP, UC_X86_REG_SP, UC_X86_REG_SS)

from indy500.sim import wall_response as w
from indy500.sim.fixed_math import DATA_SEGMENT, EXECUTABLE, LOAD_SEGMENT, STACK_SEGMENT

ENTRY, EVENT, STOP = 0x44E0, 0x4F52, 0xFFF0
DATA, STACK = 0x20000, 0x30000

image = EXECUTABLE.read_bytes()
header = struct.unpack_from("<H", image, 8)[0] * 16


def segment_image(segment):
    start = header + (segment - LOAD_SEGMENT) * 16
    return image[start:start + 0x10000].ljust(0x10000, b"\0")


DATA_IMAGE = segment_image(DATA_SEGMENT)
machine = Uc(UC_ARCH_X86, UC_MODE_16)
machine.mem_map(0, 0x100000)
machine.mem_write(0, image[header:header + 0xCDF0])
machine.mem_write(EVENT, b"\xC3")           # record the event instead of running it
machine.mem_write(STACK, segment_image(STACK_SEGMENT))
events, finished = [], []


def watch(uc, address, size, data):
    if address == EVENT:
        events.append(uc.reg_read(UC_X86_REG_BX))
    elif address == STOP:
        finished.append(True)
        uc.emu_stop()


machine.hook_add(UC_HOOK_CODE, watch)


def original(state):
    machine.mem_write(DATA, bytes(state))
    machine.mem_write(STACK + 0xEFFE, struct.pack("<H", STOP))
    for register, value in ((UC_X86_REG_CS, 0), (UC_X86_REG_DS, DATA >> 4),
                            (UC_X86_REG_SS, STACK >> 4), (UC_X86_REG_SP, 0xEFFE)):
        machine.reg_write(register, value)
    events.clear()
    finished.clear()
    try:
        machine.emu_start(ENTRY, 0, count=2000)
    except UcError:
        return None
    return (bytes(machine.mem_read(DATA, 0x10000)), list(events)) if finished else None


def random_state(rng):
    m = w.Memory(DATA_IMAGE)
    wild = rng.random() < 0.2
    def word(low, high):
        return rng.randrange(0x10000) if wild else rng.randrange(low, high) & 0xFFFF
    for address, low, high in (
            (w.DEPTH, 2, 80), (w.ALONG_SHIFT, -300, 300), (w.PUSH_X, -100, 100),
            (w.PUSH_Y, -100, 100), (w.MOVE_X, -200, 200), (w.MOVE_Y, -200, 200),
            (w.X, -14000, 14000), (w.Y, -9000, 9000), (w.VELOCITY_X, -20000, 20000),
            (w.VELOCITY_Y, -20000, 20000), (w.YAW_RATE, -2000, 2000),
            (w.SHAKE_A, -2000, 2000), (w.SHAKE_B, -2000, 2000), (w.STEERING, 0, 100)):
        m[address] = word(low, high)
    m[w.WALL_NORMAL] = rng.randrange(0x10000)
    m[w.HEADING] = rng.randrange(0x10000)
    m[w.IMPACT] = rng.choice((0, rng.randrange(0, 1000), rng.randrange(0x10000)))
    for address in (w.X_FRACTION, w.Y_FRACTION, w.DAMAGE_FLAGS, w.OPTIONS):
        m.data[address] = rng.randrange(256)
    return m


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 100000
    rng = random.Random(500)
    seen = collections.Counter()
    for number in range(cases):
        m = random_state(rng)
        a = original(m.data)
        try:
            b = w.respond_to_wall(m)
            b = (bytes(m.data), b)
        except OverflowError:
            b = None
        if a is None or b is None:
            seen["fault in both" if a is None and b is None else "fault in one"] += 1
            if (a is None) != (b is None):
                print("fault mismatch in case", number, "original", a is None)
                sys.exit(1)
            continue
        if a != b:
            where = [f"{i:04X}: {a[0][i]:02X} != {b[0][i]:02X}" for i in range(0x10000) if a[0][i] != b[0][i]]
            sys.exit(f"case {number}: events {a[1]} / {b[1]}; memory {where[:12]}")
        seen["identical"] += 1
        seen["with damage"] += bool(b[1])
    print(f"{cases} cases: {dict(seen)}")


if __name__ == "__main__":
    main()
