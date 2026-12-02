"""Differential test of the start of a session for the whole field (0000:7B25).

Usage: uv run --with unicorn python -m indy500.tests.test_start [cases]

Runs 0000:7B25 on random data (practice, qualifying and race, with a qualifying list built
for the race) and compares the whole 64 KB data segment and the plane position returned. The
segment value that the loader would relocate (the camera table of a race) is patched.
"""
import collections, random, struct, sys

from unicorn import UC_HOOK_CODE, UcError
from unicorn.x86_const import (UC_X86_REG_AX, UC_X86_REG_BX, UC_X86_REG_CS, UC_X86_REG_DS,
                               UC_X86_REG_SP, UC_X86_REG_SS)

from indy500.sim import cars as c
from indy500.sim import laps as g
from indy500.sim import start as st
from indy500.sim import wall_response as w
from indy500.tests.test_wall_response import DATA, DATA_IMAGE, STACK, machine

RETURN = 0xFFF2
stops, reached = set(), []


def watch(uc, address, size, data):
    if address in stops:
        reached.append(address)
        uc.emu_stop()


def original(state):
    machine.mem_write(DATA, bytes(state))
    machine.mem_write(STACK + 0xEFFE, struct.pack("<H", RETURN))
    for register, value in ((UC_X86_REG_CS, 0), (UC_X86_REG_DS, DATA >> 4),
                            (UC_X86_REG_SS, STACK >> 4), (UC_X86_REG_SP, 0xEFFE)):
        machine.reg_write(register, value)
    stops.clear()
    stops.add(RETURN)
    reached.clear()
    try:
        machine.emu_start(0x7B25, 0, count=2000000)
    except UcError:
        return None
    if not reached:
        return None
    return (bytes(machine.mem_read(DATA, 0x10000)), machine.reg_read(UC_X86_REG_AX),
            machine.reg_read(UC_X86_REG_BX))


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 300
    machine.hook_add(UC_HOOK_CODE, watch)
    code = bytes(machine.mem_read(0, 0xCDF0))
    machine.mem_write(0x9D00, struct.pack("<H", DATA >> 4))     # the relocated segment
    rng, seen = random.Random(500), collections.Counter()
    for number in range(cases):
        m = w.Memory(DATA_IMAGE)
        m.data[0x9540:0x9B00] = rng.randbytes(0x9B00 - 0x9540)
        m.data[0x98A0:0x9910] = rng.randbytes(0x70)
        m[st.SEED] = rng.randrange(0x10000)
        m[st.SESSION] = session = number % 3
        m.data[st.LAPS_AT_START] = rng.choice((10, 30, 60, 200, rng.randrange(256)))
        m.data[0x0272] = rng.choice((0, 0, 0, 1))
        for each in range(g.PLAYER, st.END_OF_RECORDS, g.RECORD_SIZE):
            m.data[each:each + g.RECORD_SIZE] = rng.randbytes(g.RECORD_SIZE)
        if session == 2:
            g.qualifying_result(m, rng.randrange(0x4C4C, 0x5A00))
        a = original(m.data)
        try:
            position = st.setup_field(m)
        except OverflowError:
            seen["outside the tables, not compared"] += 1
            continue
        if a is None:
            sys.exit(f"case {number}: the original does not end")
        if a[0] != m.data or (a[1], a[2]) != position:
            where = [f"{i:04X}: {a[0][i]:02X} != {m.data[i]:02X}" for i in range(0x10000)
                     if a[0][i] != m.data[i]]
            sys.exit(f"case {number} session {session}: position {a[1:]} {position} "
                     f"{where[:12]}")
        seen[("practice", "qualifying", "race")[session] + " identical"] += 1
    print(dict(seen))


if __name__ == "__main__":
    main()
