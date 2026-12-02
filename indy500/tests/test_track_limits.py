"""Differential test: run the original bytes in Unicorn and compare with the rebuild.

Usage: uv run --with unicorn python -m indy500.tests.test_track_limits [cases]
"""
import collections, random, struct, sys
from pathlib import Path

from unicorn import UC_ARCH_X86, UC_HOOK_CODE, UC_MODE_16, Uc, UcError
from unicorn.x86_const import (UC_X86_REG_AX, UC_X86_REG_CS, UC_X86_REG_DS,
                               UC_X86_REG_DX, UC_X86_REG_SP, UC_X86_REG_SS)

from indy500.sim.track_limits import INNER, State, check_limits

START, HIT_EXIT, MISS_EXIT = 0x2EAE, 0x2F30, 0x2F36
DATA = 0x20000
ADDRESS = {"track_angle": 0x95CA, "along": 0x9592, "lateral": 0x9594, "prev_along": 0x95D0,
           "prev_lateral": 0x95D2, "inner_limit": 0x95D4, "outer_limit": 0x95D6}
OUTPUTS = (0x95D8, 0x95DC, 0x95DA)
UNTOUCHED = 0xA5A5

image = (Path(__file__).parents[2] / "work/indy500/run/INDYU.EXE").read_bytes()
header = struct.unpack_from("<H", image, 8)[0] * 16
code = image[header + START:header + MISS_EXIT]

machine = Uc(UC_ARCH_X86, UC_MODE_16)
machine.mem_map(0, 0x100000)
machine.mem_write(START, code)


end = []


def stop_at_exit(uc, address, size, data):
    if address in (HIT_EXIT, MISS_EXIT):
        end.append(address)
        uc.emu_stop()


machine.hook_add(UC_HOOK_CODE, stop_at_exit)


def word(address):
    return struct.unpack("<H", machine.mem_read(DATA + address, 2))[0]


def original(state):
    """Return None, "fault" or (depth, angle, along_shift, side)."""
    for name, address in ADDRESS.items():
        machine.mem_write(DATA + address, struct.pack("<H", getattr(state, name)))
    for address in OUTPUTS:
        machine.mem_write(DATA + address, struct.pack("<H", UNTOUCHED))
    for register, value in ((UC_X86_REG_CS, 0), (UC_X86_REG_DS, DATA >> 4),
                            (UC_X86_REG_SS, 0x3000), (UC_X86_REG_SP, 0x100)):
        machine.reg_write(register, value)
    end.clear()
    try:
        machine.emu_start(START, 0, count=200)
    except UcError:
        return "fault"
    if not end:
        return "fault"
    if end[-1] == MISS_EXIT:
        assert all(word(a) == UNTOUCHED for a in OUTPUTS), "outputs written without a hit"
        return None
    assert machine.reg_read(UC_X86_REG_AX) == word(0x95DA)
    return (word(0x95D8), word(0x95DC), word(0x95DA), machine.reg_read(UC_X86_REG_DX))


def rebuilt(state):
    try:
        hit = check_limits(state)
    except (ZeroDivisionError, OverflowError):
        return "fault"
    return None if hit is None else (hit.depth, hit.angle, hit.along_shift, hit.side)


def random_state(rng):
    if rng.random() < 0.3:  # arbitrary words
        return State(*(rng.randrange(0x10000) for _ in range(7)))
    inner, outer = rng.randrange(-80, 30), rng.randrange(560, 760)
    lateral = rng.choice((inner, outer)) + rng.randrange(-60, 61)
    along = rng.choice((rng.randrange(39600), rng.randrange(0, 260), rng.randrange(39340, 39600)))
    previous = (along - rng.randrange(-60, 200)) % 39600
    values = (rng.randrange(0x10000), along, lateral, previous,
              lateral + rng.randrange(-60, 61), inner, outer)
    return State(*(v & 0xFFFF for v in values))


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 200000
    rng = random.Random(500)
    seen = collections.Counter()
    for number in range(cases):
        state = random_state(rng)
        a, b = original(state), rebuilt(state)
        if a != b:
            sys.exit(f"case {number} differs: {state}\n original {a}\n rebuilt  {b}")
        seen["no hit" if a is None else "fault" if a == "fault"
             else "inner" if a[3] == INNER else "outer"] += 1
    print(f"{cases} cases identical: {dict(seen)}")


if __name__ == "__main__":
    main()
