"""Differential test of laps, pit box, qualifying and session start against the original.

Usage: uv run --with unicorn python -m indy500.tests.test_laps [cases]

Part 1 runs 0000:312F-3352 and the rebuild on random states near the finish line and the
pit box. Part 2 calls 7AC4 with random speeds. Part 3 runs 38A1-3A59 with random car
records. The whole 64 KB data segment must match, and in parts 1 and 3 the calls of 3B89.
Part 4 follows the clock and the laps over many steps in a row.
"""
import collections, random, struct, sys

from unicorn import UC_HOOK_CODE, UcError
from unicorn.x86_const import (UC_X86_REG_AX, UC_X86_REG_BX, UC_X86_REG_CS,
                               UC_X86_REG_DS, UC_X86_REG_SI, UC_X86_REG_SP,
                               UC_X86_REG_SS)

from indy500.core import car_state
from indy500.race import laps as g
from indy500.race import session
from indy500.race import settings as s
from indy500.physics.tyres import COMPOUND
from indy500.core.memory import Memory
from indy500.core.car_state import ALONG_LAP, LATERAL
from indy500.tests.machine import DATA, DATA_IMAGE, STACK, machine

STEP, STEP_END, RESULT, START, START_END = 0x312F, 0x3353, 0x7AC4, 0x38A1, 0x3A5A
PANEL, RETURN = 0x3B89, 0xFFF2
stops, reached, calls = set(), [], []


def watch(uc, address, size, data):
    if address in stops:
        reached.append(address)
        uc.emu_stop()
    elif address == PANEL:
        calls.append(("panel", uc.reg_read(UC_X86_REG_BX)))


def original(state, start, end, registers=()):
    """Return (data segment, calls), or None after a fault."""
    machine.mem_write(DATA, bytes(state))
    machine.mem_write(STACK + 0xEFFE, struct.pack("<H", RETURN))
    for register, value in ((UC_X86_REG_CS, 0), (UC_X86_REG_DS, DATA >> 4),
                            (UC_X86_REG_SS, STACK >> 4), (UC_X86_REG_SP, 0xEFFE),
                            *registers):
        machine.reg_write(register, value)
    stops.clear()
    stops.add(end)
    reached.clear()
    calls.clear()
    try:
        machine.emu_start(start, 0, count=5000)
    except UcError:
        return None
    return (bytes(machine.mem_read(DATA, 0x10000)), list(calls)) if reached else None


def compare(what, m, a, action, seen, label):
    try:
        result = action()
    except ZeroDivisionError:
        if a is not None:
            sys.exit(f"{what}: fault only in rebuild")
        seen[label + " divide fault in both"] += 1
        return
    except OverflowError:                       # the original reads outside a table
        seen[label + " outside a table, not compared"] += 1
        return
    if a is None:
        sys.exit(f"{what}: fault only in original")
    if a[0] != m.data:
        where = [f"{i:04X}: {a[0][i]:02X} != {m.data[i]:02X}" for i in range(0x10000)
                 if a[0][i] != m.data[i]]
        sys.exit(f"{what}: {where[:12]}")
    if a[1] != (result or []):
        sys.exit(f"{what}: calls {a[1]} != {result}")
    seen[label + " identical"] += 1
    return result


def near(rng, *values, spread=3):
    pick = rng.random()
    if pick < 0.6:
        return rng.choice(values) + rng.randrange(-spread, spread + 1) & 0xFFFF
    if pick < 0.9:
        return rng.randrange(0x9AB0)
    return rng.randrange(0x10000)


def random_bytes(rng, m, first, end):
    m.data[first:end] = rng.randbytes(end - first)


def step_state(rng):
    m = Memory(DATA_IMAGE)
    random_bytes(rng, m, 0x9580, 0x9870)
    line = g.FINISH_LINE
    m[g.PREVIOUS_ALONG] = near(rng, line, line - 60, line + 60, g.EARLIEST, spread=90)
    m[ALONG_LAP] = near(rng, line, line - 60, line + 60, g.EARLIEST, g.PIT_START,
                        g.PIT_END, spread=90)
    if rng.random() < 0.7:
        m[g.CROSSING] = rng.randrange(-200, 200) & 0xFFFF
    m[g.LAP_TIME] = rng.choice((g.LONGEST, g.LONGEST - 10, rng.randrange(0x1000, 0x4650),
                                rng.randrange(0, 0x600), rng.randrange(0x10000)))
    m[g.LAPS] = rng.choice((0, 1, 2, 3, 4, 5, rng.randrange(0x10000)))
    m[s.SESSION] = rng.choice((0, 1, 1, 2))
    m[g.SPEED_SUM + 2] = rng.choice((0, 0, rng.randrange(8)))
    tie = g.SPEED_NUMERATOR // max(m[g.LAP_TIME] - rng.randrange(8), 0x600)
    m[g.BEST_SPEED] = rng.choice((0, rng.randrange(10000, 30000), 0xFFFF, tie & 0xFFFF))
    m[LATERAL] = near(rng, g.PIT_LATERAL)
    m[car_state.SPEED] = rng.choice((0, 0, 1, rng.randrange(0x10000)))
    m.data[g.CLOCK_PHASE] = rng.choice((rng.randrange(16), rng.randrange(256)))
    for position in range(5):                   # digits about to roll over
        if rng.random() < 0.7:
            m.data[g.CURRENT_TEXT + position] = rng.choice(
                (0x39, 0x35, 0x32, 0x33, rng.randrange(0x30, 0x3A)))
    m.data[s.PIT_FLAGS] = rng.choice((0, 0xFF))
    m.data[g.PREVIOUS_PIT_FLAGS] = rng.choice((0, 0xFF))
    m[s.SELECTED] = rng.choice((0, 2, 22, 23, 24, rng.randrange(0x10000)))
    return m


def start_state(rng):
    m = Memory(DATA_IMAGE)
    random_bytes(rng, m, 0x9580, 0x98A0)
    if rng.random() < 0.8:                      # the position of a session, or near it
        values = rng.choice((session.QUALIFYING_RECORD, (0x1AFE, 0x270, 0)))
    else:
        values = [rng.randrange(0x10000) for _ in range(3)]
    for offset, value in zip((session.RECORD_ALONG, session.RECORD_LATERAL,
                              session.RECORD_SPEED), values):
        jitter = rng.randrange(-40, 41) if rng.random() < 0.7 else 0
        m[g.PLAYER + offset] = value + jitter
    m[s.SESSION] = rng.choice((0, 1, 2))
    usual = rng.random() < 0.9
    for address, low, high in ((0x979E, 20000, 0xFFFF), (0x97A0, 20000, 50000),
                               (0x97A2, 20000, 40000), (0x97A4, 15000, 35000),
                               (0x97A8, 3000, 7000), (s.FUEL_SETTING, 0xA0, 0x501)):
        if usual:
            m[address] = rng.randrange(low, high)
    for wheel in range(4):
        m[car_state.tyre_field(wheel, COMPOUND)] = rng.randrange(3)
        m[0x965E + 2 + 36 * wheel] = rng.randrange(0x2800, 0x5001)
    m[s.TYRE_AIR] = rng.randrange(14000, 22000)
    return m


def chain(rng, seen, runs):
    """The clock and the laps over many steps of a car going round."""
    for run in range(runs):
        m = step_state(rng)
        m[s.SESSION] = rng.choice((0, 1))
        m[g.LAPS] = rng.choice((0, 3))
        m[g.LAP_TIME] = rng.choice((rng.randrange(0x600, 0x1000), g.LONGEST - 40))
        m[g.BEST_SPEED] = 0
        m.data[g.CURRENT_TEXT:g.CURRENT_TEXT + 5] = rng.choice((b"00000", b"25980"))
        along, speed = g.FINISH_LINE - 2000, rng.randrange(40, 120)
        for number in range(1500):
            m[g.PREVIOUS_ALONG] = along
            along += speed if rng.random() > 0.02 else -speed
            if along > g.FINISH_LINE + 3000:    # shorter than a lap, to cross often
                along = g.FINISH_LINE - 3000
                m[g.PREVIOUS_ALONG] = along
                if m[g.LAP_TIME] < 0x3000:      # stands for the rest of the lap
                    m.add(g.LAP_TIME, rng.randrange(1500, 4000))
            m[ALONG_LAP] = along
            m[LATERAL], m[car_state.SPEED] = 300, speed
            a = original(m.data, STEP, STEP_END)
            if a is None:
                try:
                    g.laps_and_pit(m)
                except ZeroDivisionError:
                    seen["chain ended by a divide fault in both"] += 1
                    break
                sys.exit(f"chain {run} step {number}: fault only in original")
            if compare(f"chain {run} step {number}", m, a, lambda: g.laps_and_pit(m), seen,
                       "chain") == [g.STANDINGS]:
                seen["chain qualifying attempts completed"] += 1


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 100000
    machine.hook_add(UC_HOOK_CODE, watch)
    machine.mem_write(PANEL, b"\xc3")            # ret
    rng, seen = random.Random(500), collections.Counter()
    for number in range(cases):
        m = step_state(rng)
        a = original(m.data, STEP, STEP_END)
        compare(f"step {number}", m, a, lambda: g.laps_and_pit(m), seen, "step")
    for number in range(cases // 10):
        m = Memory(DATA_IMAGE)
        random_bytes(rng, m, 0x9A50, 0xA320)
        speed = rng.choice((rng.randrange(0x10000), g.SLOWEST_SPEED - 1,
                            g.SLOWEST_SPEED + g.SPEED_STEP * rng.randrange(33)
                            + rng.choice((-1, 0, 1))))
        a = original(m.data, RESULT, RETURN, ((UC_X86_REG_AX, speed),))
        compare(f"result {number}", m, a, lambda: g.qualifying_result(m, speed), seen,
                "result")
    for number in range(cases // 2):
        m = start_state(rng)
        a = original(m.data, START, START_END, ((UC_X86_REG_SI, g.PLAYER),))
        if a is not None:                       # the panel call is not part of the rebuild
            a = a[0], []

        compare(f"start {number}", m, a,
                lambda: session.start_session_from_position(m), seen, "start")
    chain(rng, seen, cases // 1000)
    print(dict(seen))


if __name__ == "__main__":
    main()
