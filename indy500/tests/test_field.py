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

from indy500.sim import cars as c
from indy500.sim import crash as k
from indy500.sim import field as f
from indy500.sim import special as s
from indy500.tests import test_behaviour as tb
from indy500.tests import test_special as ts
from indy500.sim.laps import OTHERS, OTHER_COUNT, PLAYER, RECORD_SIZE
from indy500.tests.test_wall_response import DATA, STACK, machine

START, EFFECT, EVENT, REPLAY, RETURN = 0x8732, 0xC8D1, 0x4F52, 0x9D63, 0xFFF2
stops, reached, effects, events = set(), [], [], []
PRISTINE = bytes(machine.mem_read(0, 0xCDF0))


def patch_code():
    """The code as in the file, with the routines that are not rebuilt cut short."""
    machine.mem_write(0, PRISTINE)
    machine.mem_write(EFFECT, b"\xc2\x0c\x00")
    machine.mem_write(EVENT, b"\xc3")
    machine.mem_write(REPLAY, b"\xc3")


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


def reorder(m, cars):
    """Valid lists: round the lap by distance, and the race order, both from the records."""
    order = sorted(cars, key=lambda car: m[car + c.ALONG])
    for place, car in enumerate(order):
        m[car + c.NEXT] = order[(place + 1) % len(order)]
        m[car + c.PREVIOUS] = order[place - 1]
    m[c.FIRST_CAR] = order[0]
    race = list(order)
    for place, car in enumerate(race):
        m[car + c.BEHIND] = race[place - 1] if place else 0
        m[car + c.AHEAD] = race[place + 1] if place + 1 < len(race) else 0
    m[c.LEADER] = race[-1]


def field(rng):
    m, car = tb.situation(rng)
    cars = ts.c_cars(m)
    reorder(m, cars)
    behaviours = (s.DRIVING, s.DRIVING, s.DRIVING, s.PIT_ROUTE, s.FOLLOW_QUEUE, s.FOLLOWING,
                  s.RETIRED)
    previous = 0
    for each in cars:
        m[each + c.SPEED] = rng.randrange(3000, 17000)
        m[each + c.ALONG] = rng.randrange(39600)
        m[each + c.LATERAL] = rng.randrange(3000, 9500)
        m[each + c.LATERAL_SPEED] = rng.randrange(-30, 30) & 0xFFFF
        m[each + c.LATERAL_ACCELERATION] = 0
        m[each + c.TARGET] = m[each + c.LATERAL]
        m.data[each + c.LAPS_LEFT] = rng.choice((5, 6, 8, 200))
        m.data[each + c.FLAGS] = 0
        m[each + c.DRAG] = rng.randrange(0x400, 0x2000)
        m[each + c.CORNER_DRAG] = rng.randrange(0x400, 0x2000)
        m[each + c.ACCELERATION] = rng.randrange(-300, 300) & 0xFFFF
        m[each + s.QUEUE] = 0
        m.data[each + s.SERVICE] = 0
        m.data[each + c.COUNTDOWN] = rng.choice((1, 3, 20, 200))
        m[each + 0x26] = rng.choice(behaviours) if each != PLAYER else s.PLAYER_ROUTE
        m.data[each + 0x35] = rng.randrange(1, 17)
        m.data[each + s.ON_ROUTE] = rng.choice((0, 0xFF))
        m.data[each + s.LAPS_DONE] = rng.randrange(0, 5)
        m[each + s.STALL] = rng.randrange(39600)
        m[each + c.ANGLE] = rng.randrange(-300, 300) & 0xFFFF
        m[each + c.ANGLE_RATE] = rng.randrange(-30, 30) & 0xFFFF
    for each in range(PLAYER, OTHERS + OTHER_COUNT * RECORD_SIZE, RECORD_SIZE):
        if each not in cars:                   # records outside the lists still get their turn
            m[each + 0x26] = s.RETIRED
    reorder(m, cars)
    chain = [each for each in cars if each != PLAYER and rng.random() < 0.15]
    for each in chain:                         # the crashed cars
        m[each + 0x26] = s.CRASH
    m[k.CRASHED] = chain[0] if chain else 0
    for first, second in zip(chain, chain[1:] + [0]):
        m[first + k.CRASHED_NEXT] = second
    m.data[player_replay()] = 0
    m[ts.s.PIT_LAST] = rng.choice(cars)
    m[c.ROTATION if hasattr(c, "ROTATION") else f.ROTATION] = OTHERS + 4 * RECORD_SIZE * rng.randrange(
        0, 8)
    m[0x99A0] = rng.choice((rng.randrange(0x10000), rng.randrange(20000)))
    return m, cars


def player_replay():
    return 0x0272


def main():
    fields = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    steps = int(sys.argv[2]) if len(sys.argv) > 2 else 40
    machine.hook_add(UC_HOOK_CODE, watch)
    patch_code()
    rng, seen = random.Random(500), collections.Counter()
    for number in range(fields):
        m, cars = field(rng)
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
