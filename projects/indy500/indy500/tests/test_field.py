"""Differential test of one step of the whole field against the original (0000:8732).

Usage: uv run --with unicorn python -m indy500.tests.test_field [fields]

Starts from random fields (valid lists, some cars crashed, others pitting or retired) and
follows each over many steps, comparing the whole 64 KB data segment after every step, the
calls of 4F52 and the argument lists of the effect routine C8D1. The replay buffer and the
camera (9D63) are patched out of the original.
"""
import collections, random, struct, sys

from unicorn import UC_HOOK_CODE, UcError
from unicorn.x86_const import (UC_X86_REG_BX, UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_SP,
                               UC_X86_REG_SS)

from indy500.field import field as f
from indy500.field import special as s
from indy500.tests.machine import DATA, STACK, machine
from indy500.tests.machine import patch_code
from indy500.tests.scenarios import race_field

START, EFFECT, EVENT, REPLAY, RETURN = 0x8732, 0xC8D1, 0x4F52, 0x9D63, 0xFFF2
stops, reached, effects, events = set(), [], [], []
PRISTINE = bytes(machine.mem_read(0, 0xCDF0))


def watch(uc, address, size, data):
    if address == EFFECT:
        sp = uc.reg_read(UC_X86_REG_SP)
        effects.append(struct.unpack("<6H", bytes(uc.mem_read(STACK + sp + 2, 12))))
    elif address == EVENT:
        events.append(uc.reg_read(UC_X86_REG_BX))
    elif address in stops:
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
    effects.clear()
    events.clear()
    try:
        machine.emu_start(START, 0, count=2000000)
    except UcError:
        patch_code()                    # a run that went astray may have written over it
        return "fault"
    if not reached:
        patch_code()
        return "no end"
    return bytes(machine.mem_read(DATA, 0x10000)), list(effects), list(events)


def main():
    fields = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    steps = int(sys.argv[2]) if len(sys.argv) > 2 else 40
    machine.hook_add(UC_HOOK_CODE, watch)
    patch_code()
    rng, seen = random.Random(500), collections.Counter()
    for number in range(fields):
        m, cars = race_field(rng)
        for step in range(steps):
            a = original(m.data)
            try:
                calls, found = f.field_step(m)
            except (ZeroDivisionError, RuntimeError, OverflowError, special_error()):
                a = "fault" if not isinstance(a, tuple) else a
                if isinstance(a, tuple):
                    sys.exit(f"field {number} step {step}: fault only in the rebuild")
                seen["field ended by a fault"] += 1
                break
            if isinstance(a, str):
                sys.exit(f"field {number} step {step}: {a} only in the original")
            if a[0] != m.data or a[1] != [tuple(x) for x in found] or \
                    a[2] != [call[1] for call in calls]:
                where = [f"{i:04X}: {a[0][i]:02X} != {m.data[i]:02X}" for i in range(0x10000)
                         if a[0][i] != m.data[i]]
                sys.exit(f"field {number} step {step}: effects {a[1]} {found} events {a[2]} "
                         f"{calls} {where[:16]}")
            seen["steps identical"] += 1
            seen["steps with effects"] += bool(found)
            seen["steps with events"] += bool(calls)
        crashed = sum(m[each + 0x26] == s.CRASH for each in cars)
        seen["cars crashed at the end"] += crashed
    print(dict(sorted(seen.items())))


def special_error():
    return s.NotRebuilt


if __name__ == "__main__":
    main()
