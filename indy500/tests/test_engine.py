"""Differential test of the engine code against the original bytes in Unicorn.

Usage: uv run --with unicorn python -m indy500.tests.test_engine [cases]

Each case runs 0000:2452-26DB and the rebuild on the same random game state and compares
the whole 64 KB data segment and the events sent to 0000:4F52.
"""
import collections, random, sys

from unicorn import UC_HOOK_CODE, UcError
from unicorn.x86_const import (UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_SP,
                               UC_X86_REG_SS)

from indy500.core import car_state
from indy500.physics import engine as e
from indy500.physics import tyre_forces as t
from indy500.core.memory import Memory
from indy500.physics import wheel_slip as s
from indy500.tests.machine import DATA, DATA_IMAGE, STACK, events, machine

START, END = 0x2452, 0x26DC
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
    wild = rng.random() < 0.2

    def put(address, low, high):
        m[address] = rng.randrange(0x10000) if wild else rng.randrange(low, high) & 0xFFFF

    def near(address, centre, spread):
        put(address, max(centre - spread, 0), centre + spread)

    put(s.REAR_AVERAGE, -2000, 16000)
    if rng.random() < 0.15:
        put(s.REAR_AVERAGE, 0, 300)
    put(e.RPM, 0, 8000)
    m[e.GEAR] = rng.randrange(4)
    for gear in range(4):
        put(e.RATIOS + 2 * gear, 20000, 0xFFFF)
    put(e.RATIO, 20000, 0xFFFF)
    near(e.SHIFT_UP, 6000, 800)
    near(e.SHIFT_DOWN, 2500, 700)
    if rng.random() < 0.2:                      # engine speed at a threshold
        m[e.RPM] = (m[rng.choice((e.SHIFT_UP, e.SHIFT_DOWN))] + rng.randrange(-1, 2)) & 0xFFFF
        m[e.RATIO] = rng.randrange(0x10000)
    near(e.POWER_RISE, 1500, 400)
    near(e.POWER_FALL, 11000, 3000)
    put(e.THROTTLE, 0, 49153)
    put(e.THROTTLE_LIMIT, 0, 0xFFFF)
    put(e.BOOST, 40000, 0xFFFF)
    put(e.BOOST_SMOOTHED, 40000, 0xFFFF)
    put(e.SPLIT, -2000, 2000)
    for wheel in (0, 1):
        put(t.LOAD[wheel], 0, 0x2000)
        put(t.LIMIT_BASE[wheel], 0, 0x7FFF)
    put(e.MIXTURE, 15000, 45000)
    m[e.SLOW_COUNTER] = 1 if rng.random() < 0.6 else rng.randrange(0x10000)
    near(e.FLOW_FACTOR, 900, 400)
    put(e.FUEL, 0, 0xFFFF)
    put(e.FUEL + 2, 0, rng.choice((2, 1500)))
    put(e.TEMPERATURE, 20000, 24000)
    near(e.AIR_TEMPERATURE, 17000, 4000)
    put(e.AIR_SPEED, 0, 16000)
    near(e.SAFE_RPM, 6000, 1500)
    put(e.WEAR_FACTOR, 0, rng.choice((40, 2000)))
    put(e.HEALTH, 0, 0xFFFF)
    put(e.HEALTH + 2, 0, rng.choice((2, 40, 90, 200)))
    m.data[car_state.DAMAGE_FLAGS] = rng.randrange(256) if rng.random() < 0.3 else 0
    m.data[e.WARNING] = rng.randrange(256)
    if rng.random() < 0.1:                      # steady engine speed at a threshold
        speed = rng.choice((1000, 2500, 6000)) + rng.randrange(-4, 5)
        m[e.RPM], m[e.RATIO], m[s.REAR_AVERAGE] = speed, 0xFFFF, speed + 1
        for threshold in (e.SHIFT_UP, e.SHIFT_DOWN):
            m[threshold] = speed + rng.randrange(-1, 2)
        m.data[car_state.DAMAGE_FLAGS] = 0
    return m


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 60000
    rng = random.Random(500)
    seen = collections.Counter()
    for number in range(cases):
        m = random_state(rng)
        a = original(m.data)
        if a is None:
            sys.exit(f"case {number}: the original did not reach the end")
        sent = e.engine(m)
        if a[0] != m.data:
            where = [f"{i:04X}: {a[0][i]:02X} != {m.data[i]:02X}" for i in range(0x10000)
                     if a[0][i] != m.data[i]]
            sys.exit(f"case {number}: {where[:12]}")
        if a[1] != sent:
            sys.exit(f"case {number}: events {a[1]} != {sent}")
        seen["identical"] += 1
        seen.update(f"event {x:02X}h" for x in sent)
    print(f"{cases} cases: {dict(seen)}")


if __name__ == "__main__":
    main()
