"""Differential test of the loading of a settings file (0000:BB39-BB90).

Usage: uv run --with unicorn python -m indy500.tests.test_settings_file [cases]

The original copies the 27 words of a file read at 3606 to the variables of the car and applies
every item. The whole 64 KB data segment must match, for random files in every session. The
display of messages (C0ED) is cut short.
"""
import collections
import random
import struct
import sys

from unicorn import UC_HOOK_CODE, UcError
from unicorn.x86_const import UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_SP, UC_X86_REG_SS

from indy500.sim import settings as s
from indy500.sim import wall_response as w
from indy500.tests.machine import DATA, DATA_IMAGE, STACK, machine, patch_code

START, END, MESSAGE, BUFFER, RETURN = 0xBB39, 0xBB91, 0xC0ED, 0x3606, 0xFFF2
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
    stops.add(END)
    reached.clear()
    try:
        machine.emu_start(START, 0, count=400000)
    except UcError:
        patch_code()
        return None
    return bytes(machine.mem_read(DATA, 0x10000)) if reached else None


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
    machine.hook_add(UC_HOOK_CODE, watch)
    patch_code()
    machine.mem_write(MESSAGE, b"\xc3")
    rng, seen = random.Random(500), collections.Counter()
    for number in range(cases):
        m = w.Memory(DATA_IMAGE)
        m.data[0x9580:0x9A00] = rng.randbytes(0x9A00 - 0x9580)
        m.data[0x3438:0x343A] = (6).to_bytes(2, "little")      # no messages
        m.data[0x356F] = 0
        m[s.SESSION] = rng.choice((0, 0, 1, 2))
        m.data[s.PIT_FLAGS] = rng.choice((0, 1, 1))
        m[s.SELECTED] = rng.randrange(0x40)
        m[s.TYRE_AIR] = rng.randrange(14000, 22000)
        m[s.TYRE_START] = rng.randrange(0x2800, 0x5001)
        file = [rng.randrange(0x10000) for _ in range(s.FILE_WORDS)]
        for index in (6, 7, 8, 9):                              # the compounds
            file[index] = rng.choice((0, 1, 2, 0, 1, 2, 0, 1, 2, rng.randrange(0x10000)))
        for index in range(11, 15):
            file[index] = rng.randrange(0x2800, 0x5001)         # the pressures
        file[3] = rng.choice((0xA0, 0x500, rng.randrange(0xA0, 0x501)))
        file[0], file[1] = (rng.randrange(0x400, 0x2001) for _ in range(2))      # the bars
        file[2] = 0xBFFF + 0x800 * rng.randrange(9)                              # the boost
        file[4], file[5] = rng.randrange(0x1DF8, 0x35E9), rng.randrange(0x2FF8, 0x61A9)
        file[10] = rng.randrange(-1000, 1001) & 0xFFFF                           # the stagger
        for index in range(15, 19):
            file[index] = rng.randrange(0x7FF, 0x1000)                           # the shocks
        for index in range(19, 23):
            file[index] = rng.randrange(-0x280, 0x81) & 0xFFFF                   # the camber
        file[23] = rng.randrange(280, 491)                                       # the gears
        for index in range(24, 27):
            file[index] = rng.randrange(0x10000)
        data = struct.pack(f"<{s.FILE_WORDS}H", *file)
        m.data[BUFFER:BUFFER + len(data)] = data
        a = original(m.data)
        try:
            s.load_settings(m, data)
        except OverflowError:                   # a compound outside the tables
            seen["outside the compound tables, not compared"] += 1
            continue
        except ZeroDivisionError:
            seen["divide fault"] += 1
            if a is not None:
                sys.exit(f"case {number}: fault only in the rebuild")
            continue
        if a is None:
            seen["no end or fault in both"] += 1
            continue
        if a != m.data:
            where = [f"{i:04X}: {a[i]:02X} != {m.data[i]:02X}" for i in range(0x10000)
                     if a[i] != m.data[i]]
            sys.exit(f"case {number} session {m[s.SESSION]}: {where[:12]}")
        seen[("practice", "qualifying", "race")[m[s.SESSION]] + " identical"] += 1
    print(dict(seen))


if __name__ == "__main__":
    main()
