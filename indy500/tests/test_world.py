"""Differential test of whole steps on the track against the original bytes in Unicorn.

Usage: uv run --with unicorn python -m indy500.tests.test_world [runs] [steps]

Each run takes a game state generated from the game files (a car of a settings file, started in a session and driven for a while), sometimes
moves the car next to the pit wall, changes the keys now and then, and runs many steps in a
row, each continuing from its own previous result. The original runs 0000:1297-2FAF, the
few instructions at 2FB0 and the routine 4779; the rebuild runs world_step. The whole 64 KB
data segment and the calls must match after every step.
"""
import collections, random, struct, sys

from unicorn import UC_HOOK_CODE, UcError
from unicorn.x86_const import (UC_X86_REG_AX, UC_X86_REG_BX, UC_X86_REG_CS,
                               UC_X86_REG_DS, UC_X86_REG_SP, UC_X86_REG_SS)

from indy500.core import car_state
from indy500.physics import barriers as b
from indy500.physics import controls as c
from indy500.physics import engine as e
from indy500.core.memory import Memory
from indy500.gameplay import world
from indy500.core.car_state import ALONG_LAP, LATERAL
from indy500.tests.generated import SOUND, generated_states, note_sound
from indy500.tests.machine import DATA, STACK, events, machine
from indy500.track.track import track_direction, track_position

STATES = 300                                # states generated, then reused by the runs
START, COLLIDED, DIRECTION, RETURN = 0x1297, 0x2FB0, 0x4779, 0xFFF2
AFTER_HOLD, NO_CONTACT = 0x2FBE, 0x3011
stops, reached = set(), []


def stop(uc, address, size, data):
    if address in stops:
        reached.append(address)
        uc.emu_stop()


def run(start, until, registers=()):
    machine.mem_write(STACK + 0xEFFE, struct.pack("<H", RETURN))
    for register, value in ((UC_X86_REG_CS, 0), (UC_X86_REG_DS, DATA >> 4),
                            (UC_X86_REG_SS, STACK >> 4), (UC_X86_REG_SP, 0xEFFE),
                            *registers):
        machine.reg_write(register, value)
    stops.clear()
    stops.update(until)
    reached.clear()
    machine.emu_start(start, 0, count=300000)
    return bool(reached)


def read(address):
    return struct.unpack("<H", machine.mem_read(DATA + address, 2))[0]


def original(state, keys):
    """Return (data segment, calls), "unfinished", or None after a fault."""
    machine.mem_write(DATA, state)
    machine.mem_write(c.KEY_TABLE, bytes(key in keys for key in range(128)))
    events.clear()
    try:
        if not run(START, (COLLIDED,)):
            return "unfinished"
        calls = list(events)
        assert run(COLLIDED, (AFTER_HOLD, NO_CONTACT))
        assert run(DIRECTION, (RETURN,), ((UC_X86_REG_AX, read(ALONG_LAP)),
                                          (UC_X86_REG_BX, read(LATERAL))))
    except UcError:
        return None
    calls = [x if isinstance(x, tuple) else ("event", x) for x in calls]
    return bytes(machine.mem_read(DATA, 0x10000)), calls


def starting_state(rng, states):
    m = Memory(rng.choice(states))
    if rng.random() < 0.05:                     # a tank about to run dry
        m[e.FUEL], m[e.FUEL + 2] = 0, 1
    if rng.random() < 0.4:                      # next to the barriers of the main straight
        m[car_state.X] = rng.randrange(-9800, 9800) & 0xFFFF
        m[car_state.Y] = rng.choice((6742, 6875, 7002, 7042)) + rng.randrange(-40, 41)
    track_position(m)
    m[b.PREVIOUS_ALONG], m[b.PREVIOUS_LATERAL] = m[ALONG_LAP], m[LATERAL]
    try:
        track_direction(m, m[ALONG_LAP], m[LATERAL])
    except OverflowError:
        pass
    return m


def main():
    runs = int(sys.argv[1]) if len(sys.argv) > 1 else 500
    steps = int(sys.argv[2]) if len(sys.argv) > 2 else 300
    states = list(generated_states(STATES))
    machine.hook_add(UC_HOOK_CODE, stop)
    machine.hook_add(UC_HOOK_CODE, note_sound)
    machine.mem_write(SOUND, b"\xc3")            # ret
    rng = random.Random(500)
    seen = collections.Counter()
    useful = [c.__dict__[name] for name in ("LEFT_KEYS", "RIGHT_KEYS", "THROTTLE_KEYS",
                                            "BRAKE_KEYS", "REVERSE_KEYS")]
    for number in range(runs):
        m = starting_state(rng, states)
        keys = set()
        for step in range(steps):
            if rng.random() < 0.05:
                keys = {rng.choice(sorted(group)) for group in useful if rng.random() < 0.2}
                if rng.random() < 0.3:
                    keys.add(rng.choice(sorted(c.THROTTLE_KEYS)))
                if rng.random() < 0.05:
                    keys.add(c.HOLD_KEY)
            a = original(bytes(m.data), keys)
            if a == "unfinished":
                seen["runs ended in an endless contact, not compared"] += 1
                break
            try:
                calls = world.world_step(m, keys)
            except (ZeroDivisionError, OverflowError) as error:
                if "outside" in str(error) or "arctangent" in str(error):
                    seen["runs ended outside a table, not compared"] += 1
                    break
                calls = None
            except RuntimeError:
                sys.exit(f"run {number} step {step}: only the original ends")
            if a is None or calls is None:
                if (a is None) != (calls is None):
                    sys.exit(f"run {number} step {step}: fault only in "
                             f"{'original' if a is None else 'rebuild'}")
                seen["runs ended by a divide fault in both"] += 1
                break
            if a[0] != m.data:
                where = [f"{i:04X}: {a[0][i]:02X} != {m.data[i]:02X}" for i in range(0x10000)
                         if a[0][i] != m.data[i]]
                sys.exit(f"run {number} step {step}: {where[:12]}")
            if a[1] != calls:
                sys.exit(f"run {number} step {step}: calls {a[1]} != {calls}")
            seen["identical steps"] += 1
            seen["  with a contact"] += bool(m[car_state.IMPACT])
            seen.update(f"{kind} {value:02X}h" for kind, value in calls)
        else:
            seen["runs completed"] += 1
    print(f"{len(states)} generated states, {runs} runs of {steps} steps: {dict(seen)}")


if __name__ == "__main__":
    main()
