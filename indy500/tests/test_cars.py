"""Differential test of the car movement, order and steering against the original.

Usage: uv run --with unicorn python -m indy500.tests.test_cars [cases]

Part 1 runs 0000:8735-888A and the rebuild on random fields over valid car lists. Part 2
follows whole fields over many steps. Part 3 runs 89BF-8A65 on random records. The whole
64 KB data segment must match.
"""
import collections
import random
import sys

from unicorn import UC_HOOK_CODE, UcError
from unicorn.x86_const import (UC_X86_REG_AX, UC_X86_REG_CS, UC_X86_REG_DS,
                               UC_X86_REG_SI, UC_X86_REG_SP, UC_X86_REG_SS)

from indy500.sim import cars as c
from indy500.sim import wall_response as w
from indy500.sim.laps import RECORD_SIZE
from indy500.tests.machine import DATA, DATA_IMAGE, STACK, machine
from indy500.tests.scenarios import CARS, random_cars

MOVE, MOVE_END, STEER, STEER_END = 0x8735, 0x888B, 0x89BF, 0x8A65
LIMIT = 200000                      # instructions
stops, reached = set(), []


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


def chain(rng, seen, runs, steps):
    """Whole fields going round: crossings and overtaking follow from the movement."""
    for run in range(runs):
        m, cars = random_cars(rng)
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
        m, _ = random_cars(rng)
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
