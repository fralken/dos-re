"""Differential test of the contacts between cars and the start of a crash.

Usage: uv run --with unicorn python indy500/test_crash.py [cases]

Runs 0000:981A (the contacts of a crashed car), 9AA0, 9AB8 and 9C68 on random fields and
compares the whole 64 KB data segment, the carry returned and the argument lists of the
effect routine C8D1 (patched to return, its arguments read from the stack).
"""
import collections, random, struct, sys

from unicorn import UC_HOOK_CODE, UcError
from unicorn.x86_const import (UC_X86_REG_BP, UC_X86_REG_DI, UC_X86_REG_EFLAGS, UC_X86_REG_SI,
                               UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_SP, UC_X86_REG_SS)

import cars as c
import crash as k
import special as s
import test_behaviour as tb
import test_special as ts
from test_wall_response import DATA, STACK, machine

EFFECT, RETURN = 0xC8D1, 0xFFF2
stops, reached, effects = set(), [], []


def watch(uc, address, size, data):
    if address == EFFECT:
        sp = uc.reg_read(UC_X86_REG_SP)
        words = struct.unpack("<6H", bytes(uc.mem_read(STACK + sp + 2, 12)))
        effects.append(words)
    elif address in stops:
        reached.append(address)
        uc.emu_stop()


def original(state, start, car, other=0, distance=0):
    machine.mem_write(DATA, bytes(state))
    machine.mem_write(STACK + 0xEFFE, struct.pack("<H", RETURN))
    for register, value in ((UC_X86_REG_CS, 0), (UC_X86_REG_DS, DATA >> 4),
                            (UC_X86_REG_SS, STACK >> 4), (UC_X86_REG_SP, 0xEFFE),
                            (UC_X86_REG_SI, car), (UC_X86_REG_DI, other),
                            (UC_X86_REG_BP, distance)):
        machine.reg_write(register, value)
    stops.clear()
    stops.add(RETURN)
    reached.clear()
    effects.clear()
    try:
        machine.emu_start(start, 0, count=300000)
    except UcError:
        return "fault"
    if not reached:
        return "no end"
    return (bytes(machine.mem_read(DATA, 0x10000)),
            bool(machine.reg_read(UC_X86_REG_EFLAGS) & 1), list(effects))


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


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
    machine.hook_add(UC_HOOK_CODE, watch)
    machine.mem_write(EFFECT, b"\xc2\x0c\x00")        # ret 0xc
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
    print(dict(sorted(seen.items())))


if __name__ == "__main__":
    main()
