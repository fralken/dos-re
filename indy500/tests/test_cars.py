"""Differential test of the car movement, order and steering against the original.

Usage: uv run --with unicorn python -m indy500.tests.test_cars [cases]

Part 1 runs 0000:8735-888A and the rebuild on random fields over valid car lists. Part 2
follows whole fields over many steps. Part 3 runs 89BF-8A65 on random records. The whole
64 KB data segment must match.
"""
import collections, random, struct, sys

from unicorn import UC_HOOK_CODE, UcError
from unicorn.x86_const import (UC_X86_REG_AX, UC_X86_REG_CS, UC_X86_REG_DS,
                               UC_X86_REG_SI, UC_X86_REG_SP, UC_X86_REG_SS)

from indy500.sim import cars as c
from indy500.sim import wall_response as w
from indy500.sim.laps import OTHER_COUNT, PLAYER, RECORD_SIZE, SESSION_TIME
from indy500.sim.settings import SELECTED, SESSION
from indy500.sim.track_limits import LAP_LENGTH
from indy500.tests.test_wall_response import DATA, DATA_IMAGE, STACK, machine

MOVE, MOVE_END, STEER, STEER_END = 0x8735, 0x888B, 0x89BF, 0x8A65
LIMIT = 200000                      # instructions
stops, reached = set(), []
CARS = [PLAYER + RECORD_SIZE * number for number in range(OTHER_COUNT + 1)]


def watch(uc, address, size, data):
    if address in stops:
        reached.append(address)
        uc.emu_stop()


def original(state, start, end, registers=()):
    """Return the data segment, or None if the end was not reached."""
    machine.mem_write(DATA, bytes(state))
    for register, value in ((UC_X86_REG_CS, 0), (UC_X86_REG_DS, DATA >> 4),
                            (UC_X86_REG_SS, STACK >> 4), (UC_X86_REG_SP, 0xEFFE),
                            *registers):
        machine.reg_write(register, value)
    stops.clear()
    stops.add(end)
    reached.clear()
    try:
        machine.emu_start(start, 0, count=LIMIT)
    except UcError:
        return None
    return bytes(machine.mem_read(DATA, 0x10000)) if reached else None


def compare(what, m, a, action, seen, label):
    try:
        action()
    except RuntimeError:
        if a is not None:
            sys.exit(f"{what}: only the rebuild does not end")
        seen[label + " no end in both"] += 1
        return False
    if a is None:
        sys.exit(f"{what}: the original does not end")
    if a != m.data:
        where = [f"{i:04X}: {a[i]:02X} != {m.data[i]:02X}" for i in range(0x10000)
                 if a[i] != m.data[i]]
        sys.exit(f"{what}: {where[:12]}")
    seen[label + " identical"] += 1
    return True


def field(rng):
    """Records with both lists valid; the lap order is mostly by distance."""
    m = w.Memory(DATA_IMAGE)
    m.data[0x9A40:0xA320] = rng.randbytes(0xA320 - 0x9A40)
    count = rng.choice((OTHER_COUNT + 1, OTHER_COUNT + 1, rng.randrange(2, 8)))
    cars = CARS[:count]
    crowd = rng.choice((LAP_LENGTH, 3000, 300))
    base = rng.choice((0, rng.randrange(LAP_LENGTH), LAP_LENGTH - crowd))
    for car in cars:
        m[car + c.ALONG] = (base + rng.randrange(crowd)) % LAP_LENGTH
        if rng.random() < 0.3:                  # about to cross
            m[car + c.ALONG] = rng.choice((0, 0, 1, LAP_LENGTH - 1))
        m[car + c.SPEED] = rng.choice((rng.randrange(18000), rng.randrange(0x10000), 0))
        for offset, spread in ((c.LATERAL_SPEED, 60), (c.LATERAL_ACCELERATION, 8)):
            m[car + offset] = rng.randrange(-spread, spread)
        m.data[car + c.LAPS_LEFT] = rng.choice((0, 1, 2, 5, 6, rng.randrange(256)))
        m.data[car + c.COUNTDOWN] = rng.choice((1, 1, 2, rng.randrange(256)))
        m.data[car + c.FLAGS] = rng.choice((0, 0, 0, 1, 0xFF))
        m[car + c.BEHAVIOUR] = rng.choice((c.DRIVING, c.SPECIAL, 0x8918, c.SLOWING_DOWN))
    order = sorted(cars, key=lambda car: m[car + c.ALONG])
    for _ in range(rng.choice((0, 0, 1, 5))):
        i, j = rng.randrange(count), rng.randrange(count)
        order[i], order[j] = order[j], order[i]
    for place, car in enumerate(order):
        m[car + c.NEXT] = order[(place + 1) % count]
        m[car + c.PREVIOUS] = order[place - 1]
    m[c.FIRST_CAR] = order[0] if rng.random() < 0.8 else rng.choice(order)
    race = rng.sample(cars, count) if rng.random() < 0.4 else list(order)
    for place, car in enumerate(race):          # from the last to the leader
        m[car + c.BEHIND] = race[place - 1] if place else 0
        m[car + c.AHEAD] = race[place + 1] if place + 1 < count else 0
    m[c.LEADER] = race[-1]
    if rng.random() < 0.1:                      # the car behind a leading player crosses
        race.remove(PLAYER)
        race.append(PLAYER)
        for place, car in enumerate(race):
            m[car + c.BEHIND] = race[place - 1] if place else 0
            m[car + c.AHEAD] = race[place + 1] if place + 1 < count else 0
        m[c.LEADER] = PLAYER
        chaser = race[-2]
        m[chaser + c.ALONG], m[chaser + c.SPEED] = 0, 12000
        m.data[chaser + c.FLAGS] = 0
    m[SESSION] = rng.choice((0, 1, 2, 2))
    m[SELECTED] = rng.choice((0, 0, 3))
    m.data[0x9854] = rng.choice((0, 0xFF))         # the redraw request
    m[SESSION_TIME] = rng.randrange(0x10000)
    m[c.RACE_PLACE] = rng.randrange(1, 34)
    return m, cars


def chain(rng, seen, runs, steps):
    """Whole fields going round: crossings and overtaking follow from the movement."""
    for run in range(runs):
        m, cars = field(rng)
        for car in cars:
            m[car + c.SPEED] = rng.randrange(2000, 16000)
            m.data[car + c.LAPS_LEFT] = rng.choice((200, 3, 6))
        for number in range(steps):
            if number % 40 == 0:                # new speeds, so that cars pass each other
                for car in rng.sample(cars, min(5, len(cars))):
                    m[car + c.SPEED] = rng.randrange(0, 30000)
            before = [m[car + c.LAPS_DONE] & 0xFF for car in cars]
            a = original(m.data, MOVE, MOVE_END)
            if not compare(f"chain {run} step {number}", m, a, lambda: c.move_cars(m), seen,
                           "chain"):
                break
            seen["chain laps crossed"] += sum(
                m.data[car + c.LAPS_DONE] != old for car, old in zip(cars, before))


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 20000
    machine.hook_add(UC_HOOK_CODE, watch)
    rng, seen = random.Random(500), collections.Counter()
    for number in range(cases):
        m, _ = field(rng)
        a = original(m.data, MOVE, MOVE_END)
        compare(f"move {number}", m, a, lambda: c.move_cars(m), seen, "move")
    chain(rng, seen, cases // 1000, 600)
    for number in range(cases * 5):
        m = w.Memory(DATA_IMAGE)
        car = rng.choice(CARS)
        m.data[car:car + RECORD_SIZE] = rng.randbytes(RECORD_SIZE)
        if rng.random() < 0.7:                  # values of a running car
            m[car + c.SPEED] = rng.randrange(18000)
            m[car + c.LATERAL_SPEED] = rng.randrange(-80, 80)
            m[car + c.LATERAL] = rng.randrange(0, 10000)
            m[car + c.ANGLE] = rng.randrange(-2000, 2000)
        if rng.random() < 0.7:
            target = (m[car + c.LATERAL] + rng.randrange(-3000, 3000)) & 0xFFFF
        else:
            target = rng.randrange(0x10000)
        a = original(m.data, STEER, STEER_END,
                     ((UC_X86_REG_SI, car), (UC_X86_REG_AX, target)))
        compare(f"steer {number}", m, a, lambda: c.steer(m, car, target), seen, "steer")
    print(dict(seen))


if __name__ == "__main__":
    main()
