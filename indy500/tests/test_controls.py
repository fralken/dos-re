"""Differential test of the controls against the original bytes in Unicorn.

Usage: uv run --with unicorn python -m indy500.tests.test_controls [cases]

Each case runs 0000:1297-14C8 and the rebuild on the same random game state and keys and
compares the whole 64 KB data segment and the calls to 0000:4F52 and 0000:3B89.
"""
import collections, random, sys

from unicorn import UC_HOOK_CODE, UcError
from unicorn.x86_const import (UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_SP,
                               UC_X86_REG_SS)

from indy500.core import car_state
from indy500.physics import controls as c
from indy500.core.memory import Memory
from indy500.tests.machine import DATA, DATA_IMAGE, STACK, events, machine
from unicorn.x86_const import UC_X86_REG_BX

START, END, SOUND = 0x1297, 0x14C9, 0x3B89
reached = []


def stop_at_end(uc, address, size, data):
    if address == END:
        reached.append(True)
        uc.emu_stop()


def note_sound(uc, address, size, data):
    if address == SOUND:
        events.append(("panel", uc.reg_read(UC_X86_REG_BX)))


machine.hook_add(UC_HOOK_CODE, stop_at_end)
machine.hook_add(UC_HOOK_CODE, note_sound)
machine.mem_write(SOUND, b"\xc3")                # ret


def original(state, table):
    machine.mem_write(DATA, bytes(state))
    machine.mem_write(c.KEY_TABLE, table)
    for register, value in ((UC_X86_REG_CS, 0), (UC_X86_REG_DS, DATA >> 4),
                            (UC_X86_REG_SS, STACK >> 4), (UC_X86_REG_SP, 0xF000)):
        machine.reg_write(register, value)
    reached.clear()
    events.clear()
    try:
        machine.emu_start(START, 0, count=3000)
    except UcError:
        return None
    if not reached:
        return None
    calls = [x if isinstance(x, tuple) else ("event", x) for x in events]
    return bytes(machine.mem_read(DATA, 0x10000)), calls


def random_state(rng):
    m = Memory(DATA_IMAGE)
    wild = rng.random() < 0.15

    def put(address, low, high):
        m[address] = rng.randrange(0x10000) if wild else rng.randrange(low, high) & 0xFFFF

    def choose(address, *values):
        if rng.random() < 0.5:
            m[address] = rng.choice(values) & 0xFFFF

    put(car_state.STEERING, -3300, 3300)
    choose(car_state.STEERING, 0, 3199, 3200, 3201, -3200, -3201)
    put(c.STEERING_CENTRING, 0, 1500)
    put(c.STEERING_STEP, 0, 2000)
    m[c.INPUT_MODE] = rng.choice((0, 1, 2, 3, rng.randrange(0x10000)))
    put(c.STEERING_AXIS, -200, 200)
    put(c.PEDAL_AXIS, 60, 120)
    choose(c.PEDAL_AXIS, 0x57, 0x58, 0x59)
    put(c.OTHER_AXIS, 0, 600)
    choose(c.OTHER_AXIS, 0x171, 0x172, 0x173)
    for address in (c.BUTTONS_A, c.BUTTONS_B):
        m.data[address] = rng.randrange(256) if rng.random() < 0.2 else 0
    put(car_state.SPEED, 0, 16000)
    choose(car_state.SPEED, 0x7FD0, 0x7FD7, 0x7FD8, 0x7FFF)
    m[c.HOLD_SPEED] = rng.choice((0, 0, 0, rng.randrange(0x10000), (m[car_state.SPEED] + rng.randrange(-2, 3)) & 0xFFFF,
                                  0x7FD7, 0x7FD8))
    m[c.PREVIOUS_HOLD] = rng.choice((0, rng.randrange(0x10000)))
    for pedal in (c.THROTTLE, c.BRAKE):
        m[pedal] = rng.choice((0, rng.randrange(0x10000), rng.randrange(0, 0xC001, 0x2000),
                               0x400, 0x401, 0xBC00, 0xBC01, 0xC000, 0xFFFF))
    m.data[c.PIT_FLAGS] = rng.randrange(256)
    m.data[car_state.DAMAGE_FLAGS] = rng.randrange(256) if rng.random() < 0.3 else 0
    return m


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 60000
    rng = random.Random(500)
    seen = collections.Counter()
    for number in range(cases):
        m = random_state(rng)
        often = rng.choice((0.05, 0.2, 0.5))
        keys = {key for key in range(128) if rng.random() < often}
        table = bytearray(rng.randrange(0, 256, 2) for _ in range(128))   # none held
        for key in keys:
            table[key] |= 1
        a = original(m.data, bytes(table))
        if a is None:
            sys.exit(f"case {number}: the original did not reach the end")
        sent = c.controls(m, keys)
        if a[0] != m.data:
            where = [f"{i:04X}: {a[0][i]:02X} != {m.data[i]:02X}" for i in range(0x10000)
                     if a[0][i] != m.data[i]]
            sys.exit(f"case {number}: {where[:12]} keys {sorted(map(hex, keys))}")
        if a[1] != sent:
            sys.exit(f"case {number}: calls {a[1]} != {sent}")
        seen["identical"] += 1
        seen.update(f"{kind} {value:02X}h" for kind, value in sent)
    print(f"{cases} cases: {dict(seen)}")


if __name__ == "__main__":
    main()
