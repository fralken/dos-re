"""Differential test of the contacts between cars and the start of a crash.

Usage: uv run --with unicorn python -m indy500.tests.test_crash [cases]

Runs 0000:981A (the contacts of a crashed car), 9AA0, 9AB8 and 9C68 on random fields and
compares the whole 64 KB data segment, the carry returned and the argument lists of the
effect routine C8D1 (patched to return, its arguments read from the stack).
"""
import collections, random, struct, sys

from unicorn import UC_HOOK_CODE, UcError
from unicorn.x86_const import (UC_X86_REG_AX, UC_X86_REG_BX, UC_X86_REG_BP, UC_X86_REG_DI, UC_X86_REG_EFLAGS, UC_X86_REG_SI,
                               UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_SP, UC_X86_REG_SS)

from indy500.sim import cars as c
from indy500.sim import crash as k
from indy500.sim import player as pl
from indy500.sim import special as s
from indy500.tests import test_behaviour as tb
from indy500.tests import test_special as ts
from indy500.tests.test_wall_response import DATA, STACK, machine

EFFECT, EVENT, RETURN = 0xC8D1, 0x4F52, 0xFFF2
stops, reached, effects, events = set(), [], [], []


def watch(uc, address, size, data):
    if address == EFFECT:
        sp = uc.reg_read(UC_X86_REG_SP)
        words = struct.unpack("<6H", bytes(uc.mem_read(STACK + sp + 2, 12)))
        effects.append(words)
    elif address == EVENT:
        events.append(uc.reg_read(UC_X86_REG_BX))
    elif address in stops:
        reached.append(address)
        uc.emu_stop()


def original(state, start, car, other=0, distance=0, registers=()):
    machine.mem_write(DATA, bytes(state))
    machine.mem_write(STACK + 0xEFFC, struct.pack("<HH", 0x1234, RETURN))
    machine.mem_write(STACK + 0xEFFE, struct.pack("<H", RETURN))
    for register, value in ((UC_X86_REG_CS, 0), (UC_X86_REG_DS, DATA >> 4),
                            (UC_X86_REG_SS, STACK >> 4), (UC_X86_REG_SP, 0xEFFE),
                            (UC_X86_REG_SI, car), (UC_X86_REG_DI, other),
                            (UC_X86_REG_BP, distance), *registers):
        machine.reg_write(register, value)
    stops.clear()
    stops.add(RETURN)
    reached.clear()
    effects.clear()
    events.clear()
    try:
        machine.emu_start(start, 0, count=300000)
    except UcError:
        return "fault"
    if not reached:
        return "no end"
    return (bytes(machine.mem_read(DATA, 0x10000)),
            bool(machine.reg_read(UC_X86_REG_EFLAGS) & 1), list(effects),
            machine.reg_read(UC_X86_REG_AX), machine.reg_read(UC_X86_REG_BX), list(events))


def situation(rng):
    m, car = tb.situation(rng)
    cars = ts.c_cars(m)
    for each in cars:
        m[each + c.SPEED] = rng.choice((rng.randrange(18000), rng.randrange(2000),
                                        m[car + c.SPEED], 0))
        m[each + c.LATERAL_SPEED] = rng.randrange(-200, 200) & 0xFFFF
        m[each + c.ANGLE_RATE] = rng.randrange(-500, 500) & 0xFFFF
        m.data[each + 0xD] = rng.choice((m.data[car + 0xD], rng.randrange(256)))
        m.data[each + 0x19] = rng.randrange(256)
        m.data[each + 0x1A] = rng.randrange(256)
        m[each + 0x26] = rng.choice((s.DRIVING, s.DRIVING, s.CRASH, s.PIT_ROUTE))
        m.data[each + k.ON_ROUTE] = rng.choice((0, 0xFF))
        m[each + c.LATERAL] = (m[car + c.LATERAL] + rng.choice(
            (rng.randrange(-700, 700), rng.randrange(-100, 100), 0x26F, 0x270, -0x26F, -0x270,
             rng.randrange(0x10000)))) & 0xFFFF
        m[each + c.ALONG] = (m[car + c.ALONG] + rng.choice(
            (rng.randrange(-60, 60), rng.randrange(-5, 5), 39, 40, -39, -40, 0,
             rng.randrange(-3000, 3000)))) % 39600
    m[k.PAIR_COUNT] = rng.choice((0, 0, 1, 3, k.PAIR_LIMIT - 1, k.PAIR_LIMIT))
    for entry in range(k.PAIR_LIMIT):
        a, b = rng.sample(cars, 2) if len(cars) > 1 else (car, car)
        low, high = sorted((a, b))
        m[k.PAIRS + 4 * entry], m[k.PAIRS + 4 * entry + 2] = low, high
    for each in cars:                          # cars queueing behind a car about to crash
        if rng.random() < 0.3:
            m[each + s.QUEUE] = rng.choice(cars + [0])
    m[k.CRASHED] = rng.choice((0, rng.choice(cars)))
    m[k.CAMERA_QUEUE] = rng.choice((m[k.CAMERA_QUEUE], 0x2F60, 0x2F80))
    m.data[k.CRASH_FLAG] = rng.choice((0, 0, 0x4B, 1))
    m.data[k.PIT_OPEN] = rng.choice((0, 1))
    return m, car, cars


def wall_situation(rng):
    m, car, cars = situation(rng)
    along = rng.choice((rng.randrange(39600), rng.randrange(0x9020, 0x90A0),
                        rng.randrange(0x9550, 0x95C0), rng.randrange(0x77D0, 0x7FB0),
                        rng.randrange(0x8F00, 0x91D0), rng.randrange(0x3240, 0x41C8),
                        rng.randrange(0x1B00, 0x2B00), rng.randrange(0x1B12 - 0xB00, 0x1B12)))
    m[car + c.ALONG] = along
    m[car + c.LATERAL] = rng.choice((rng.randrange(0, 0x3000), rng.randrange(0x900, 0x1200),
                                     rng.randrange(0xC00, 0x1300), rng.randrange(0x10000)))
    m[car + c.LATERAL_SPEED] = rng.choice((rng.randrange(-300, 300), 0)) & 0xFFFF
    m[car + c.SPEED] = rng.choice((rng.randrange(20000), rng.randrange(500), 0))
    m[car + c.ANGLE] = rng.choice((rng.randrange(0x10000), rng.randrange(-0x5000, 0x5000)))
    m[car + c.ANGLE_RATE] = rng.randrange(0x10000)
    m[car + c.DRAG] = rng.randrange(0x10000)
    m.data[car + 0x19:car + 0x1B] = rng.randbytes(2)
    return m, car


def walls(cases, rng, seen):
    """96D5 (the walls of a crashed car), 9614 (its slide) and 9589 (the limits)."""
    for number in range(cases):
        m, car = wall_situation(rng)
        kind = number % 3
        name = ("walls", "slide", "limits")[kind]
        if kind == 2:
            along, lateral = rng.randrange(0x10000), rng.randrange(0x10000)
            if rng.random() < 0.7:
                along = m[car + c.ALONG]
            registers = ((UC_X86_REG_AX, along), (UC_X86_REG_BX, lateral))
            a = original(m.data, 0x9589, car, registers=registers)
        elif kind == 1:
            a = original(m.data, 0x9614, car, registers=((UC_X86_REG_SP, 0xEFFC),))
        else:
            a = original(m.data, 0x96D5, car)
        calls = []
        try:
            if kind == 2:
                result = k.wall_limits(m, along, lateral)
            elif kind == 1:
                k.crash_motion(m, car)
            else:
                calls = k.crashed_wall(m, car)
        except (ZeroDivisionError, IndexError, OverflowError):
            a = "fault"
        if isinstance(a, str):
            seen[f"{name} fault"] += 1
            continue
        if kind == 2:
            same = a[0] == m.data and (machine_ax(a), machine_bx(a)) == result
        else:
            same = a[0] == m.data and a[2] == [tuple(x) for x in calls]
        if not same:
            where = [f"{i:04X}: {a[0][i]:02X} != {m.data[i]:02X}" for i in range(0x10000)
                     if a[0][i] != m.data[i]]
            sys.exit(f"case {number} {name}: {a[2]} {calls} {where[:12]}")
        seen[f"{name} identical"] += 1
        seen[f"{name} with effects"] += bool(calls)


def player_part(cases, rng, seen):
    """985E (the contacts of the player's record) and 9949 (the response)."""
    for number in range(cases):
        m, car, cars = situation(rng)
        car = k.PLAYER
        record = rng.choice((0, 0, 1, 0x4000, 0x8000, 0xFFF0, rng.randrange(0x10000)))
        m[pl.RECORD_SPEED_ALONG] = record
        m[car + c.SPEED] = rng.randrange(0x10000) if rng.random() < 0.3 else rng.randrange(20000)
        m.data[pl.OPTIONS] = rng.choice((0, 2, 2, 3))
        m[pl.TRACK_ANGLE] = rng.randrange(0x10000)
        m[pl.HEADING] = rng.randrange(0x10000)
        m[pl.STEERING] = rng.choice((rng.randrange(0x10000), rng.randrange(-0xC80, 0xC80) & 0xFFFF))
        m[pl.YAW_RATE] = rng.randrange(0x10000)
        m[pl.DAMAGE_FLAGS] = rng.randrange(256)
        if number % 2:
            other = rng.choice([each for each in cars if each != car] or cars)
            m[k.CLOSING_SPEED] = rng.choice((rng.randrange(0x10000), rng.randrange(0x400),
                                             0xF9, 0xFA, 0x257, 0x258))
            m[k.DIRECTION_ALONG] = rng.randrange(0x10000)
            m[k.DIRECTION_SIDE] = rng.randrange(0x10000)
            a = original(m.data, 0x9949, car, other)
            name = "response"
        else:
            a = original(m.data, 0x985E, car)
            name = "player contacts"
        calls, found = [], []
        try:
            if number % 2:
                calls = pl.response(m, car)
            else:
                calls, found = pl.contacts(m)
        except (ZeroDivisionError, RuntimeError, OverflowError):
            a = "fault"
        if isinstance(a, str):
            seen[f"{name} fault"] += 1
            continue
        same = (a[0] == m.data and a[2] == [tuple(x) for x in found]
                and a[5] == [call[1] for call in calls])
        if not same:
            where = [f"{i:04X}: {a[0][i]:02X} != {m.data[i]:02X}" for i in range(0x10000)
                     if a[0][i] != m.data[i]]
            sys.exit(f"case {number} {name}: effects {a[2]} {found} events {a[5]} {calls} "
                     f"{where[:12]}")
        seen[f"{name} identical"] += 1
        seen[f"{name} with events"] += bool(calls)
        seen[f"{name} with effects"] += bool(found)


def record_part(cases, rng, seen):
    """92DB: the player's record takes the state of the real car."""
    for number in range(cases):
        m, car, cars = situation(rng)
        car = k.PLAYER
        m.data[pl.REPLAY_FLAG] = rng.choice((0, 0, 0, 1, 2))
        m[pl.TRACK_LATERAL] = rng.choice((rng.randrange(0x10000), rng.randrange(0, 700),
                                          (m[car + c.LATERAL] >> 4) + rng.randrange(-200, 200)))
        m[car + c.ALONG] = rng.choice((rng.randrange(39600), 0, 39599))
        m[pl.TRACK_ALONG] = rng.choice((rng.randrange(0x10000), rng.randrange(39600),
                                        (pl.ORIGIN - m[car + c.ALONG]) % 39600
                                        + rng.randrange(-300, 300)))
        m[pl.HEADING] = rng.randrange(0x10000)
        m[pl.TRACK_ANGLE] = rng.randrange(0x10000)
        m.data[pl.LAP_FLAG] = rng.choice((0, 1, 1, 0xFF))
        m[pl.CROSSING] = rng.choice((rng.randrange(0x10000), rng.randrange(-300, 300) & 0xFFFF,
                                     0, 0x8000))
        m.data[car + 4] = rng.choice((0, 1, 0xFF, rng.randrange(256)))
        a = original(m.data, 0x92DB, car)
        try:
            pl.sync_record(m)
        except (ZeroDivisionError, RuntimeError, OverflowError):
            a = "fault"
        if isinstance(a, str):
            seen["record fault"] += 1
            continue
        if a[0] != m.data:
            where = [f"{i:04X}: {a[0][i]:02X} != {m.data[i]:02X}" for i in range(0x10000)
                     if a[0][i] != m.data[i]]
            sys.exit(f"case {number} record: {where[:12]}")
        seen["record identical"] += 1


def machine_ax(a):
    return a[3]


def machine_bx(a):
    return a[4]


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
    machine.hook_add(UC_HOOK_CODE, watch)
    machine.mem_write(EFFECT, b"\xc2\x0c\x00")        # ret 0xc
    machine.mem_write(EVENT, b"\xc3")
    rng, seen = random.Random(500), collections.Counter()
    for number in range(cases):
        m, car, cars = situation(rng)
        other = rng.choice([each for each in cars if each != car] or cars)
        kind = number % 4
        if kind == 0:
            start, name = 0x981A, "crashed contacts"
        elif kind == 1:
            start, name = 0x9AA0, "contact"
        elif kind == 2:
            start, name = 0x9AB8, "contact near"
        else:
            start, name = 0x9C68, "crash start"
        distance = rng.choice((rng.randrange(-40, 40), 0, 1, -1)) & 0xFFFF
        a = original(m.data, start, car, other, distance)
        result, carry, calls = None, None, []
        try:
            if kind == 0:
                calls = k.crashed_contacts(m, car)
            elif kind == 1:
                carry, calls = k.collide(m, car, other, distance)
            elif kind == 2:
                carry, calls = k.collide_near(m, car, other, distance)
            else:
                k.crash_start(m, car, other)
        except ZeroDivisionError:
            result = "fault"
        except RuntimeError:
            result = "no end"
        if isinstance(a, str) or result:
            if not (isinstance(a, str) and result):
                sys.exit(f"case {number} {name}: original {a if isinstance(a, str) else 'ends'}, "
                         f"rebuild {result or 'ends'}")
            seen[f"{name} fault in both"] += 1
            continue
        if kind == 3:                     # no carry result
            carry = a[1]
        if kind == 0:
            carry = a[1]
        if a[0] != m.data or a[1] != carry or a[2] != [tuple(x) for x in calls]:
            where = [f"{i:04X}: {a[0][i]:02X} != {m.data[i]:02X}" for i in range(0x10000)
                     if a[0][i] != m.data[i]]
            sys.exit(f"case {number} {name}: carry {a[1]} {carry} effects {a[2]} {calls} "
                     f"{where[:12]}")
        seen[f"{name} identical"] += 1
        seen[f"{name} with effects"] += bool(calls)
        seen["crash started"] += m[car + 0x26] == s.CRASH or m[other + 0x26] == s.CRASH
    walls(cases, rng, seen)
    player_part(cases, rng, seen)
    record_part(cases, rng, seen)
    print(dict(sorted(seen.items())))


if __name__ == "__main__":
    main()
