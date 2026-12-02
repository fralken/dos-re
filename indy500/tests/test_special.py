"""Differential test of the other behaviours of the cars in the field against the original.

Usage: uv run --with unicorn python -m indy500.tests.test_special [cases]

Runs 0000:8C8F, 8F0A, 8C35 and 8918 on random fields (valid car lists, queues, stalls) and
compares the whole 64 KB data segment, the value returned in AX, the incident (the call of
9C68 is not rebuilt) and divide faults.
"""
import collections, random, struct, sys

from unicorn import UC_HOOK_CODE, UcError
from unicorn.x86_const import (UC_X86_REG_AX, UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_SI,
                               UC_X86_REG_SP, UC_X86_REG_SS)

from indy500.sim import behaviour as b
from indy500.sim import cars as c
from indy500.sim import special as s
from indy500.tests import test_behaviour as tb
from indy500.sim.settings import SESSION
from indy500.tests.test_wall_response import DATA, STACK, machine

ENTRIES = ((0x8C8F, s.pit_route), (0x8F0A, s.pit_queue), (0x8C35, s.following),
           (0x8918, s.player_route), (0x89BA, s.car_step))
INCIDENT, RETURN = 0x8A9F, 0xFFF2
stops, reached = set(), []


def watch(uc, address, size, data):
    if address in stops:
        reached.append(address)
        uc.emu_stop()


def original(state, car, start):
    """Return (data segment, AX, incident), "fault" or "no end"."""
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
        machine.emu_start(start, 0, count=200000)
    except UcError:
        return "fault"
    if not reached:
        return "no end"
    return (bytes(machine.mem_read(DATA, 0x10000)), machine.reg_read(UC_X86_REG_AX),
            reached[0] == INCIDENT)


def situation(rng):
    m, car = tb.situation(rng)
    cars = [each for each in c_cars(m)]
    for each in cars:
        m.data[each + c.COUNTDOWN] = rng.choice((0, 1, 2, 3, 0x80, rng.randrange(256)))
        m.data[each + s.SERVICE] = rng.choice((0, 0, 1, 0x3F, 0x40, 0x5F, 0x60, 0x61,
                                               rng.randrange(256)))
        m[each + s.QUEUE] = rng.choice((0, 0, rng.choice(cars)))
        m.data[each + s.ON_ROUTE] = rng.choice((0, 0xFF))
        m.data[each + s.LAPS_DONE] = rng.choice((0, 1, 2, 0xFF, rng.randrange(256)))
        m.data[each + s.LANE_SAVED] = rng.choice((0, 2, 4))
        m.data[each + c.FLAGS] = rng.choice((0, 0, 1, 0xFF))
        m[each + c.CHANGING] = rng.randrange(-300, 300) & 0xFFFF
        m[each + c.ACCELERATION] = rng.randrange(-2000, 2000) & 0xFFFF
        m[each + c.SPEED] = rng.choice((0, rng.randrange(0x400), rng.randrange(0x1400),
                                       rng.randrange(0x2000), rng.randrange(20000),
                                       0x1194, 0x1195, 0x1770, 0x1A68, 0x1310, 0x130F))
        m[each + c.ALONG] = rng.choice((m[each + c.ALONG], rng.randrange(0x9AB0),
                                        rng.randrange(0x61A8, 0x6978), 0x2F2B, 0x2F2A,
                                        rng.randrange(0x8000, 0x91AA + 5),
                                        rng.randrange(0x926C - 20, 0x926C + 400),
                                        *rng.sample((0x91A9, 0x91AA, 0x91AB, 0x6977, 0x6978,
                                                     0x61A7, 0x61A8, 0xFBB, 0xFBC, 0x926B,
                                                     0x926C, 0x8E6B, 0x8E6C, 0x1EDB, 0x1EDC,
                                                     0x178B, 0x178C), 3)))
    distance = rng.choice((0, 1, 2, 3, 0x96, 0x97, 0x98, 0xFA0, 0xFA1, 0x2328, 0x2329,
                           rng.randrange(0x3000), rng.randrange(-300, 0) & 0xFFFF,
                           rng.randrange(0x9AB0)))
    roll = c._ROLL_DRAG[m.data[car + c.SPEED + 1]]
    exact = [left for left in range(2, 0xFA1, 2) if roll * 0x348 // left == 0x1F4]
    if exact and rng.random() < 0.3:
        distance = rng.choice(exact[:2] + exact[-2:])
    elif rng.random() < 0.1:
        distance = 0x3E8
    m[car + s.STALL] = (m[car + c.ALONG] - distance) & 0xFFFF
    for each in cars:
        if rng.random() < 0.3:
            m[each + c.LATERAL] = rng.choice((0x12C0, 0x12BF, 0x12C1, 0x12C0))
    for each in (car, ):                        # cars at the edges of the distances looked at
        neighbour = m[each + rng.choice((c.NEXT, c.PREVIOUS))]
        if neighbour != each and rng.random() < 0.4:
            offset = rng.choice((50, 49, 51, 1000, 998, 1002, 0xB4, 0xB3, 0xB5, -50, -49,
                                 -51, -1000, -3000))
            m[neighbour + c.ALONG] = (m[each + c.ALONG] + offset) % 39600
            m[neighbour + c.TARGET] = (m[each + c.TARGET] + rng.choice(
                (0, 0x340, 0x33F, 0x341, -0x340, -0x33F, -0x341, 9000))) & 0xFFFF
            m[neighbour + c.SPEED] = rng.choice((m[each + c.SPEED],
                                                 m[each + c.SPEED] - offset * 8,
                                                 m[each + c.SPEED] + offset * 8, 0)) & 0xFFFF
    m[s.PIT_LAST] = rng.choice(cars)
    m[SESSION] = rng.choice((0, 1, 2))
    m.data[s.PIT_OPEN] = rng.choice((0, 1))
    return m, car


def c_cars(m):
    first = m[c.FIRST_CAR]
    cars, car = [first], m[first + c.NEXT]
    while car != first:
        cars.append(car)
        car = m[car + c.NEXT]
    return cars


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 5000
    machine.hook_add(UC_HOOK_CODE, watch)
    rng, seen = random.Random(500), collections.Counter()
    for number in range(cases):
        m, car = situation(rng)
        start, function = ENTRIES[number % len(ENTRIES)]
        name = hex(start)
        if start == 0x89BA:
            m[car + c.BEHAVIOUR] = rng.choice((s.DRIVING, s.FOLLOWING, s.PIT_ROUTE,
                                               s.FOLLOW_QUEUE))
        a = original(m.data, car, start)
        try:
            result, incident = function(m, car), False
        except b.Incident:
            result, incident = None, True
        except ZeroDivisionError:
            result, incident = "fault", False
        except RuntimeError:
            result, incident = "no end", False
        except OverflowError:
            seen["outside the tables, not compared"] += 1
            continue
        if isinstance(a, str) or isinstance(result, str):
            if not (isinstance(a, str) and isinstance(result, str)):
                sys.exit(f"case {number} {name}: original {a if isinstance(a, str) else 'ends'}"
                         f", rebuild {result if isinstance(result, str) else 'ends'}")
            seen[f"{name} no end or fault in both"] += 1
            continue
        if start == 0x89BA:
            a = a[0], result, a[2]
        if a[0] != m.data or a[2] != incident or (not incident and a[1] != result):
            where = [f"{i:04X}: {a[0][i]:02X} != {m.data[i]:02X}" for i in range(0x10000)
                     if a[0][i] != m.data[i]]
            sys.exit(f"case {number} {name}: incident {a[2]} {incident} AX {a[1]} {result} "
                     f"{where[:12]}")
        seen[f"{name} incident" if incident else f"{name} identical"] += 1
    print(dict(sorted(seen.items())))


if __name__ == "__main__":
    main()
