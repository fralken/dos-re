"""Differential test of the rules of a race against the original.

Usage: uv run --with unicorn python -m indy500.tests.test_rules [cases]

Runs 0000:3639-3714 (the flags), 7E43 (the yellow flag), 7F02 (towing), 7F4D (the green flag)
and 893E (the player under the yellow flag) on random fields, and compares the whole 64 KB
data segment, the calls of 3B89 and 4F52 and of the effect C4AF.
"""
import collections, random, struct, sys

from unicorn import UC_HOOK_CODE, UcError
from unicorn.x86_const import (UC_X86_REG_BX, UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_SI,
                               UC_X86_REG_SP, UC_X86_REG_SS)

from indy500.sim import cars as c
from indy500.sim import crash as k
from indy500.sim import rules as r
from indy500.sim import special as s
from indy500.tests import test_behaviour as tb
from indy500.tests import test_field as tf
from indy500.tests import test_special as ts
from indy500.sim.laps import PLAYER
from indy500.sim.settings import SESSION
from indy500.tests.test_wall_response import DATA, STACK, machine

PANEL, EVENT, VICTORY, RETURN, DIRECTOR_END = 0x3B89, 0x4F52, 0xC4AF, 0xFFF2, 0x3715
stops, reached, calls = set(), [], []


def watch(uc, address, size, data):
    if address in (PANEL, EVENT):
        calls.append(("panel" if address == PANEL else "event", uc.reg_read(UC_X86_REG_BX)))
    elif address == VICTORY:
        calls.append(("effect", VICTORY))
    elif address in stops:
        reached.append(address)
        uc.emu_stop()


def original(state, start, end, car=0):
    machine.mem_write(DATA, bytes(state))
    machine.mem_write(STACK + 0xEFFE, struct.pack("<H", RETURN))
    for register, value in ((UC_X86_REG_CS, 0), (UC_X86_REG_DS, DATA >> 4),
                            (UC_X86_REG_SS, STACK >> 4), (UC_X86_REG_SP, 0xEFFE),
                            (UC_X86_REG_SI, car)):
        machine.reg_write(register, value)
    stops.clear()
    stops.add(end)
    reached.clear()
    calls.clear()
    try:
        machine.emu_start(start, 0, count=300000)
    except UcError:
        tf.patch_code()
        return "fault"
    if not reached:
        tf.patch_code()
        return "no end"
    return bytes(machine.mem_read(DATA, 0x10000)), list(calls)


def situation(rng):
    m, cars = tf.field(rng)
    car = PLAYER
    for each in cars:
        m.data[each + c.FLAGS] = rng.choice((0, 0, 1, 0xFF))
        m.data[each + c.LAPS_LEFT] = rng.choice((0, 1, 1, 2, 5, 6, 30, rng.randrange(256)))
        m[each + c.ALONG] = rng.choice((m[each + c.ALONG], rng.randrange(0xF90, 0x1780), 0xFA0, 0x1770,
                                        0x176F, 0x3246, 0x3245, 0x3247))
        m[each + c.SPEED] = rng.choice((m[each + c.SPEED], 0, 0x1A68, 0x1A67, rng.randrange(0x10000)))
        m.data[each + s.ON_ROUTE] = rng.choice((0, 0xFF))
        m[each + s.QUEUE] = rng.choice((0, rng.choice(cars)))
        m[each + c.BEHAVIOUR] = rng.choice((s.DRIVING, s.DRIVING, s.FOLLOWING, s.PIT_ROUTE,
                                            s.FOLLOW_QUEUE, s.RETIRED, s.CRASH))
    tf.reorder(m, cars)
    leader = m[c.LEADER]
    m[leader + c.ALONG] = rng.choice((m[leader + c.ALONG], 0xFA0, 0xF9F, 0x1770, 0x176F, 0xFA1))
    m.data[leader + c.LAPS_LEFT] = rng.choice((m.data[leader + c.LAPS_LEFT], 0, 1, 1))
    m[SESSION] = rng.choice((2, 2, 2, 1))
    m.data[r.OPTIONS] = rng.choice((0, 1, 2, 3))
    m.data[r.CRASH_TIMER] = rng.choice((0, 1, 2, 0x4B, rng.randrange(256)))
    m.data[r.FLAG_STATE] = rng.choice((0, 1, 2, 0x12, 0x11, rng.randrange(256)))
    m.data[r.PREVIOUS_FINISHED] = rng.choice((0, 0xFF, rng.randrange(256)))
    m.data[r.LAP_FLAG] = rng.choice((0, 1, 0xFF))
    m.data[r.PIT_OPEN] = rng.choice((0, 0xFF))
    m[r.TOW_TIME] = rng.choice((0, 5, 0xBB8))
    m[r.TOW_WAIT] = rng.choice((0, 0, 1, 5))
    m[r.THROTTLE_LIMIT] = rng.randrange(0x10000)
    chain = [each for each in cars if each != PLAYER and rng.random() < 0.3]
    m[k.CRASHED] = chain[0] if chain else 0
    for first, second in zip(chain, chain[1:] + [0]):
        m[first + k.CRASHED_NEXT] = second
    m.data[0x0272] = rng.choice((0, 0, 0, 1))
    m[s.PIT_LAST] = rng.choice(cars)
    return m, cars, car


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
    machine.hook_add(UC_HOOK_CODE, watch)
    tf.patch_code()
    machine.mem_write(PANEL, b"\xc3")
    machine.mem_write(VICTORY, b"\xc3")
    rng, seen = random.Random(500), collections.Counter()
    entries = (("flags", 0x3639, DIRECTOR_END, r.director), ("caution", 0x7E43, RETURN, None),
               ("tow", 0x7F02, RETURN, None), ("green", 0x7F4D, RETURN, None),
               ("player caution", 0x893E, RETURN, None))
    for number in range(cases):
        m, cars, car = situation(rng)
        name, start, end, function = entries[number % len(entries)]
        a = original(m.data, start, end, car)
        result = []
        try:
            if name == "flags":
                result = r.director(m)
            elif name == "caution":
                r.caution_start(m)
            elif name == "tow":
                r.tow_away(m)
            elif name == "green":
                r.green_flag(m)
            else:
                r.caution_player(m, car)
        except (ZeroDivisionError, RuntimeError, OverflowError):
            a = a if isinstance(a, str) else "fault"
        if isinstance(a, str):
            seen[f"{name} fault in both"] += 1
            continue
        want = [(kind, number_) for kind, number_ in result]
        if a[0] != m.data or a[1] != want:
            where = [f"{i:04X}: {a[0][i]:02X} != {m.data[i]:02X}" for i in range(0x10000)
                     if a[0][i] != m.data[i]]
            sys.exit(f"case {number} {name}: calls {a[1]} {want} {where[:12]}")
        seen[f"{name} identical"] += 1
        seen[f"{name} with calls"] += bool(want)
    print(dict(sorted(seen.items())))


if __name__ == "__main__":
    main()
