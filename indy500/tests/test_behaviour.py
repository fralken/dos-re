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

from indy500.sim import behaviour as b
from indy500.sim import cars as c
from indy500.tests import test_cars as t
from indy500.tests.test_wall_response import DATA, STACK, machine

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


def situation(rng):
    m, cars = t.field(rng)
    car = rng.choice(cars)
    for each in cars:
        m[each + c.ALONG] = (m[car + c.ALONG] + rng.choice(
            (rng.randrange(-80, 80), rng.randrange(-600, 600), rng.randrange(-20000, 20000)))
        ) % 39600 if rng.random() < 0.7 else m[each + c.ALONG]
        m.data[each + 0x35] = rng.choice((1, 2, 5, 16, rng.randrange(256)))
        m.data[each + b.WANTED_LANE] = rng.choice((0, 2, 4))
        m.data[each + b.LANE] = rng.choice((0, 2, 4))
        m[each + c.TARGET] = rng.choice((
            b.stack_word(rng.choice(b.LANE_TABLES), (m[each + c.ALONG] >> 7) << 1)
            + rng.randrange(-900, 900), rng.randrange(0x10000)))
        m[each + c.LATERAL] = rng.randrange(0, 12000)
        m[each + c.SPEED] = rng.choice((rng.randrange(18000), m[car + c.SPEED]))
        m[each + 0x26] = rng.choice((0x9614, c.DRIVING, c.DRIVING))
    behind = m[car + c.PREVIOUS]
    if behind != car and rng.random() < 0.5:    # values at the edges of the tests
        distance = rng.choice((90, 91, 180, 178, 182, 1000, 998, 1002, 270, 19800, 19798, 19802))
        m[behind + c.ALONG] = (m[car + c.ALONG] - distance) % 39600
        along = m[car + c.ALONG] - (m[car + c.SPEED] >> 4)
        index = ((along % 39600) >> 7) << 1
        urge = ((b.NEAR - b.distance(m, car, behind)) << 2) & 0xFFFF
        if rng.random() < 0.5:
            m[behind + c.SPEED] = (m[car + c.SPEED] + urge) & 0xFFFF
        m[behind + c.LATERAL] = rng.choice((0, 0xFFFF, m[car + c.LATERAL] - 1))
        if rng.random() < 0.5:
            m[behind + c.TARGET] = (b.stack_word(b.INNER, index) - b.LANE_SIZE
                                    + rng.choice((-1, 0, 0, 1))) & 0xFFFF
        else:
            m[behind + c.TARGET] = (b.stack_word(b.OUTER, index) + b.LANE_SIZE
                                    + rng.choice((-1, 0, 0, 1))) & 0xFFFF
        m[behind + 0x26] = c.DRIVING
    for address in (b.RANDOM_FIRST, b.RANDOM_SECOND):
        m[address] = 2 * rng.randrange(0x37)
    m.data[b.RANDOM_BASE:b.RANDOM_FIRST] = rng.randbytes(b.RANDOM_FIRST - b.RANDOM_BASE)
    for address in (b.RANDOM_FIRST, b.RANDOM_SECOND):
        m[address] = 2 * rng.randrange(0x37)
    along = (m[car + c.ALONG] - (m[car + c.SPEED] >> 4)) % 39600
    index = (along >> 7) << 1
    if rng.random() < 0.15:                     # the random number at the edge of the chance
        m.data[car + b.CHANCE_COUNTER] = 1
        banking = (-c._BANKED[m.data[car + c.ALONG + 1]]) & 0xFF
        chance = ((banking - 0x100 if banking & 0x80 else banking) << 4) + 2 & 0xFFFF
        wanted = (chance + rng.choice((-1, 0, 1, 2))) & 0xFFFF
        second = m[b.RANDOM_BASE + m[b.RANDOM_SECOND]]
        m[b.RANDOM_BASE + m[b.RANDOM_FIRST]] = (wanted - second) & 0xFFFF
    pair = m[m[car + c.PREVIOUS] + c.PREVIOUS]
    near = m[car + c.PREVIOUS]
    if rng.random() < 0.25 and near != car and pair not in (car, near):
        # two cars behind that leave no room, or room exactly at a lane or between two
        lanes = [b.stack_word(base, index) for base in b.LANE_TABLES]
        centre = rng.choice((lanes[0], lanes[1], lanes[2], (lanes[0] + lanes[1]) // 2,
                             (lanes[1] + lanes[2]) // 2)) + rng.choice((-1, 0, 0, 1))
        for other, gap, side, shift in ((near, 50, 100, -b.LANE_SIZE),
                                        (pair, 60, 9000, b.LANE_SIZE)):
            m[other + c.ALONG] = (m[car + c.ALONG] - gap) % 39600
            m[other + c.LATERAL] = side
            m[other + c.TARGET] = (centre + shift) & 0xFFFF
            m[other + 0x26] = c.DRIVING
        m[car + c.LATERAL] = 5000
    m.data[car + c.ALONG + 1] &= 0xFF
    m.data[b.BLOCKED] = m.data[b.COUNT] = 0
    for word in (b.LIMIT_LOW, b.LIMIT_HIGH, b.PRESSURE, b.PRESSURE + 2, b.PRESSURE + 4):
        m[word] = rng.randrange(0x10000)
    m[c.LEADER] = m[c.LEADER]
    return m, car


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 20000
    machine.hook_add(UC_HOOK_CODE, watch)
    rng, seen = random.Random(500), collections.Counter()
    for number in range(cases):
        m, car = situation(rng)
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
