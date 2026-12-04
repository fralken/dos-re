"""Differential test of the driving behaviour of the other cars against the original.

Usage: uv run --with unicorn python -m indy500.tests.test_behaviour [cases]

Runs 0000:8A66 on random fields (valid car lists, lanes, positions, random number state)
and compares the whole 64 KB data segment, the returned lateral position and whether the
car had an incident. The call of 9C68 that follows an incident is not part of the rebuild.
"""
import collections, random, struct, sys

from unicorn import UC_HOOK_CODE, UcError
from unicorn.x86_const import (UC_X86_REG_AX, UC_X86_REG_CS, UC_X86_REG_DS,
                               UC_X86_REG_SI, UC_X86_REG_SP, UC_X86_REG_SS)

from indy500.field import behaviour as b
from indy500.tests.machine import DATA, STACK, machine
from indy500.tests.scenarios import lane_situation

START, INCIDENT, RETURN = 0x8A66, 0x8A9F, 0xFFF2
stops, reached = set(), []


def watch(uc, address, size, data):
    if address in stops:
        reached.append(address)
        uc.emu_stop()


def original(state, car):
    """Return (data segment, AX, incident) or None."""
    machine.mem_write(DATA, bytes(state))
    machine.mem_write(STACK + 0xEFFE, struct.pack("<H", RETURN))
    for register, value in ((UC_X86_REG_CS, 0), (UC_X86_REG_DS, DATA >> 4),
                            (UC_X86_REG_SS, STACK >> 4), (UC_X86_REG_SP, 0xEFFE),
                            (UC_X86_REG_SI, car)):
        machine.reg_write(register, value)
    stops.clear()
    stops.update((INCIDENT, RETURN))
    reached.clear()
    try:
        machine.emu_start(START, 0, count=100000)
    except UcError:
        return None
    if not reached:
        return None
    return (bytes(machine.mem_read(DATA, 0x10000)), machine.reg_read(UC_X86_REG_AX),
            reached[0] == INCIDENT)


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 20000
    machine.hook_add(UC_HOOK_CODE, watch)
    rng, seen = random.Random(500), collections.Counter()
    for number in range(cases):
        m, car = lane_situation(rng)
        a = original(m.data, car)
        try:
            result, incident = b.drive(m, car), False
        except b.Incident:
            result, incident = None, True
        except OverflowError:
            seen["outside the tables, not compared"] += 1
            continue
        if a is None:
            sys.exit(f"case {number}: the original does not end")
        if a[0] != m.data or a[2] != incident or (not incident and a[1] != result):
            where = [f"{i:04X}: {a[0][i]:02X} != {m.data[i]:02X}" for i in range(0x10000)
                     if a[0][i] != m.data[i]]
            sys.exit(f"case {number}: incident {a[2]} {incident} result {a[1]} {result} "
                     f"{where[:12]}")
        seen["incident" if incident else "identical"] += 1
        if not incident:
            seen["lane " + str(m.data[car + b.LANE])] += 1
            seen["squeezed"] += m[b.PRESSURE] == m[b.PRESSURE + 2] == m[b.PRESSURE + 4] != 0
    print(dict(seen))


if __name__ == "__main__":
    main()
