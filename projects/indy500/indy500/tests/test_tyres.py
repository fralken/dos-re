"""Differential test of the tyres against the original bytes in Unicorn.

Usage: uv run --with unicorn python -m indy500.tests.test_tyres [cases]

Each case runs 0000:1646-1D1D and the rebuild on the same random game state and compares
the whole 64 KB data segment and the events sent to 0000:4F52.
"""
import collections, random, sys

from unicorn import UC_HOOK_CODE, UcError
from unicorn.x86_const import (UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_SP,
                               UC_X86_REG_SS)

from indy500.core import car_state
from indy500.physics import engine as e
from indy500.physics import suspension as q
from indy500.physics import tyre_forces as t
from indy500.physics import tyres as y
from indy500.core.memory import Memory
from indy500.tests.machine import DATA, DATA_IMAGE, STACK, events, machine

START, END = 0x1646, 0x1D1E
reached = []


def stop_at_end(uc, address, size, data):
    if address == END:
        reached.append(True)
        uc.emu_stop()


machine.hook_add(UC_HOOK_CODE, stop_at_end)


def original(state):
    machine.mem_write(DATA, bytes(state))
    for register, value in ((UC_X86_REG_CS, 0), (UC_X86_REG_DS, DATA >> 4),
                            (UC_X86_REG_SS, STACK >> 4), (UC_X86_REG_SP, 0xF000)):
        machine.reg_write(register, value)
    reached.clear()
    events.clear()
    try:
        machine.emu_start(START, 0, count=3000)
    except UcError:
        return None
    return (bytes(machine.mem_read(DATA, 0x10000)), list(events)) if reached else None


def random_state(rng):
    m = Memory(DATA_IMAGE)
    wild = rng.random() < 0.15

    def put(address, low, high):
        m[address] = rng.randrange(0x10000) if wild else rng.randrange(low, high) & 0xFFFF

    put(e.AIR_TEMPERATURE, 12000, 22000)
    put(e.AIR_SPEED, 0, 16000)
    put(y.EVEN_PRESSURE, 600, 24000)
    put(y.GRIP_PRESSURE, 600, 24000)
    for address in set(y.CAMBER_DIVISOR + y.PRESSURE_DIVISOR):
        put(address, 600, 0x7FFF)
    for wheel in range(4):
        r = lambda field: car_state.tyre_field(wheel, field)
        put(r(y.HEATING), 0, 24000)
        put(r(y.COOLING), 0, 3000)
        put(r(y.WEAR), 0, 0xFFFF)
        put(r(y.WEAR) + 2, 0, rng.choice((1, 4, 400)))
        put(r(y.BEST_TEMPERATURE), 17000, 26000)
        for counter in (y.HEAT_COUNTER, y.PRESSURE_COUNTER):
            m[r(counter)] = 1 if rng.random() < 0.6 else rng.randrange(0x10000)
        put(r(y.TEMPERATURE_GRIP), 40000, 0xFFFF)
        put(r(y.RESISTANCE), 0, 3000)
        put(r(y.PRESSURE_FACTOR), 600, 16000)
        put(r(y.PRESSURE), 600, 24000)
        put(r(y.PRESSURE_ERROR), -12000, 4000)
        centre = rng.randrange(12000, 28000)
        spread = rng.choice((3, 200, 2000, 20000))
        for field in y.TEMPERATURES:
            put(r(field), max(centre - spread, 0), centre + spread)
        if rng.random() < 0.05:                 # hot enough to wrap around when raised
            m[r(rng.choice(y.TEMPERATURES))] = rng.randrange(0xF300, 0x10000)
        put(t.WORK + 2 * wheel, 0, rng.choice((300, 3000, 0xFFFF)))
        put(q.WHEEL_ANGLE + 2 * wheel, -200, 800)
        put(t.SLIDE_LIMIT + 2 * wheel, 0, 0xFFFF)
    m.data[car_state.DAMAGE_FLAGS] = rng.randrange(256) if rng.random() < 0.3 else 0
    if rng.random() < 0.05:                     # boundaries: an idle tyre
        wheel = rng.randrange(4)
        centre = rng.randrange(12000, 28000)
        m[car_state.tyre_field(wheel, y.HEAT_COUNTER)] = 1
        m[t.WORK + 2 * wheel] = 0
        for field in y.TEMPERATURES:
            m[car_state.tyre_field(wheel, field)] = centre
        if rng.random() < 0.5:                  # no wear left and none used
            m[car_state.tyre_field(wheel, y.WEAR)] = m[car_state.tyre_field(wheel, y.WEAR) + 2] = 0
            m.data[car_state.DAMAGE_FLAGS] = 0
        else:                                   # as far from the best temperature as can be
            m[car_state.tyre_field(wheel, y.BEST_TEMPERATURE)] = centre + 0x8000 + rng.randrange(-30, 31)
    return m


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 60000
    rng = random.Random(500)
    seen = collections.Counter()
    for number in range(cases):
        m = random_state(rng)
        a = original(m.data)
        try:
            sent = y.tyres(m)
        except ZeroDivisionError:
            sent = None
        if a is None or sent is None:
            if (a is None) != (sent is None):
                sys.exit(f"case {number}: fault only in {'original' if a is None else 'rebuild'}")
            seen["divide fault in both"] += 1
            continue
        if a[0] != m.data:
            where = [f"{i:04X}: {a[0][i]:02X} != {m.data[i]:02X}" for i in range(0x10000)
                     if a[0][i] != m.data[i]]
            sys.exit(f"case {number}: {where[:12]}")
        if a[1] != sent:
            sys.exit(f"case {number}: events {a[1]} != {sent}")
        seen["identical"] += 1
        seen["with blowout"] += bool(sent)
    print(f"{cases} cases: {dict(seen)}")


if __name__ == "__main__":
    main()
