"""Differential test of a whole physics step against the original bytes in Unicorn.

Usage: uv run --with unicorn python -m indy500.tests.test_physics [runs] [steps]

Each run takes a game state generated from the game files (a car of a settings file, started in a session and driven for a while), changes the
keys now and then, and runs 0000:1297-2CCB and the rebuild for many steps in a row, each
continuing from its own previous result. The whole 64 KB data segment and the calls must
match after every step.
"""
import collections
import random
import sys

from unicorn import UC_HOOK_CODE, UcError
from unicorn.x86_const import (UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_SP,
                               UC_X86_REG_SS)

from indy500.physics import controls as c
from indy500.physics import engine as e
from indy500.physics import physics
from indy500.core.memory import Memory
from indy500.tests.machine import DATA, STACK, events, machine
from indy500.tests.generated import SOUND, generated_states, note_sound

STATES = 300                                # states generated, then reused by the runs
START, END = 0x1297, 0x2CCC
reached = []


def stop_at_end(uc, address, size, data):
    if address == END:
        reached.append(True)
        uc.emu_stop()


def original(state, keys):
    machine.mem_write(DATA, state)
    machine.mem_write(c.KEY_TABLE, bytes(key in keys for key in range(128)))
    for register, value in ((UC_X86_REG_CS, 0), (UC_X86_REG_DS, DATA >> 4),
                            (UC_X86_REG_SS, STACK >> 4), (UC_X86_REG_SP, 0xF000)):
        machine.reg_write(register, value)
    reached.clear()
    events.clear()
    try:
        machine.emu_start(START, 0, count=20000)
    except UcError:
        return None
    if not reached:
        return None
    calls = [x if isinstance(x, tuple) else ("event", x) for x in events]
    return bytes(machine.mem_read(DATA, 0x10000)), calls


def main():
    runs = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
    steps = int(sys.argv[2]) if len(sys.argv) > 2 else 200
    states = list(generated_states(STATES))
    machine.hook_add(UC_HOOK_CODE, stop_at_end)
    machine.hook_add(UC_HOOK_CODE, note_sound)
    machine.mem_write(SOUND, b"\xc3")            # ret
    rng = random.Random(500)
    seen = collections.Counter()
    useful = [c.__dict__[name] for name in ("LEFT_KEYS", "RIGHT_KEYS", "THROTTLE_KEYS",
                                            "BRAKE_KEYS", "REVERSE_KEYS")]
    for run in range(runs):
        m = Memory(rng.choice(states))
        if rng.random() < 0.05:                 # a tank about to run dry
            m[e.FUEL], m[e.FUEL + 2] = 0, 1
        keys = set()
        for step in range(steps):
            if rng.random() < 0.05:
                keys = {rng.choice(sorted(group)) for group in useful if rng.random() < 0.2}
                if rng.random() < 0.05:
                    keys.add(c.HOLD_KEY)
            a = original(bytes(m.data), keys)
            try:
                calls = physics.physics_step(m, keys)
            except (ZeroDivisionError, OverflowError) as error:
                if "arctangent" in str(error):  # the original reads outside its table
                    seen["runs ended outside a table, not compared"] += 1
                    break
                calls = None
            if a is None or calls is None:
                if (a is None) != (calls is None):
                    sys.exit(f"run {run} step {step}: fault only in "
                             f"{'original' if a is None else 'rebuild'}")
                seen["runs ended by a divide fault in both"] += 1
                break
            if a[0] != m.data:
                where = [f"{i:04X}: {a[0][i]:02X} != {m.data[i]:02X}" for i in range(0x10000)
                         if a[0][i] != m.data[i]]
                sys.exit(f"run {run} step {step}: {where[:12]}")
            if a[1] != calls:
                sys.exit(f"run {run} step {step}: calls {a[1]} != {calls}")
            seen["identical steps"] += 1
            seen.update(f"{kind} {value:02X}h" for kind, value in calls)
        else:
            seen["runs completed"] += 1
    print(f"{len(states)} generated states, {runs} runs of {steps} steps: {dict(seen)}")


if __name__ == "__main__":
    main()
