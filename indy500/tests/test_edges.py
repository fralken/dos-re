"""Compare the edges of the polygons (0000:70B4 and the routines it dispatches to) with the rebuilt `sim/edges.py` in Unicorn.

Usage: uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_edges [cases]

Random point records (in view, out of view on any side, behind the camera: all the pairs of outcodes), random old values of the rows that the routines
keep, random tables: the two tables of columns, the first and last row and the three words that the routines keep must be identical.
"""
import collections
import random
import struct
import sys

from unicorn import UC_ARCH_X86, UC_HOOK_CODE, UC_MODE_16, Uc, UcError
from unicorn.x86_const import UC_X86_REG_CS, UC_X86_REG_DI, UC_X86_REG_DS, UC_X86_REG_ES, UC_X86_REG_SI, UC_X86_REG_SP, UC_X86_REG_SS

from indy500.sim import clip, edges
from indy500.sim import gfx_driver as g
from indy500.sim import wall_response as w
from indy500.sim.fixed_math import signed
from indy500.tests.machine import DATA, DATA_IMAGE, PRISTINE, STACK, STOP

ENTRY, RECORDS = 0x70B4, 0xB600
TABLES = (0x2C, 0x224)                       # the two tables of columns of 124 rows


def random_record(m, rng):
    kind = rng.random()
    scale = rng.choice((200, 1000, 4000, 20000))
    depth = rng.randrange(-scale // 4, scale) if kind < 0.8 else rng.randrange(-30000, 30000)
    side = rng.randrange(-2 * abs(depth) - 40, 2 * abs(depth) + 40) if rng.random() < 0.85 else rng.randrange(-30000, 30000)
    up = rng.randrange(-abs(depth) - 40, abs(depth) + 40) if rng.random() < 0.85 else rng.randrange(-30000, 30000)
    if rng.random() < 0.3:                                     # on or near a plane
        side = rng.choice((depth, -depth, depth + 1, -depth - 1)) if depth else side
    if rng.random() < 0.3:
        up = rng.choice((depth, -depth, depth + 1, -depth - 1)) if depth else up
    record = clip.Record(depth, side, up)
    record.outcode = clip.outcode_full(record)
    if not record.outcode:
        clip.screen_position(m, record)
    return record


def put(machine, address, record):
    machine.mem_write(DATA + address, struct.pack("<HHHHBBHH", 0, record.depth, record.side, record.up, record.outcode, 0, record.column, record.row))


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
    machine = Uc(UC_ARCH_X86, UC_MODE_16)
    machine.mem_map(0, 0xA0000)
    machine.mem_map(0xB0000, 0x50000)
    machine.mem_write(0, PRISTINE)
    stopped = []

    def watch(uc, address, size, data):
        if address == STOP:
            stopped.append(True)
            uc.emu_stop()

    machine.hook_add(UC_HOOK_CODE, watch)
    rng = random.Random(500)
    seen = collections.Counter()
    for case in range(cases):
        state = w.Memory(bytearray(DATA_IMAGE))
        g.initialise_memory(state)
        state[0xB330] = 0xB332 + 0x200
        for address in range(TABLES[0], TABLES[1], 2):
            state[address] = rng.randrange(0x10000)
        state[edges.FIRST_ROW], state[edges.LAST_ROW] = rng.choice((0x401, rng.randrange(0, 124))), rng.choice((0xFFFF, rng.randrange(0, 124)))
        state[edges.NEAR_POINT] = 0
        state[edges.LEFT_MARK] = rng.choice((0xFFFF, 0xFFFF, rng.randrange(0, 124), rng.choice((0, 123))))
        state[edges.RIGHT_MARK] = rng.choice((0xFFFF, 0xFFFF, rng.randrange(0, 124), rng.choice((0, 123))))
        first, second = random_record(state, rng), random_record(state, rng)
        machine.mem_write(DATA, bytes(state.data))
        put(machine, RECORDS, first)
        put(machine, RECORDS + 0x10, second)
        for register, value in ((UC_X86_REG_CS, 0), (UC_X86_REG_DS, DATA >> 4), (UC_X86_REG_ES, DATA >> 4), (UC_X86_REG_SS, STACK >> 4),
                                (UC_X86_REG_SP, 0xF000), (UC_X86_REG_DI, RECORDS), (UC_X86_REG_SI, RECORDS + 0x10)):
            machine.reg_write(register, value)
        machine.mem_write(STACK + 0xF000, struct.pack("<H", STOP))
        stopped.clear()
        try:
            machine.emu_start(ENTRY, 0, count=400000)
        except UcError:                                       # the divide error that the original raises on a degenerate edge (a plane of the view cut at a point)
            view = edges.Edges(state)
            try:
                view.edge(first, second)
            except ZeroDivisionError:
                seen["the original and the rebuild both fail"] += 1
                continue
            sys.exit(f"case {case}: the original failed but the rebuild did not ({first}, {second})")
        if not stopped:
            sys.exit(f"case {case}: the original did not return")
        expected = bytes(machine.mem_read(DATA, 0x10000))
        view = edges.Edges(state)
        try:
            view.edge(first, second)
        except (KeyError, ZeroDivisionError) as error:
            sys.exit(f"case {case}: the rebuild failed with {error!r} ({first}, {second})")
        watched = list(range(TABLES[0], TABLES[1])) + [edges.FIRST_ROW, edges.FIRST_ROW + 1, edges.LAST_ROW, edges.LAST_ROW + 1,
                                                       edges.LEFT_MARK, edges.LEFT_MARK + 1, edges.RIGHT_MARK, edges.RIGHT_MARK + 1]
        different = [i for i in watched if expected[i] != state.data[i]]
        near = (expected[edges.NEAR_POINT] | expected[edges.NEAR_POINT + 1]) != 0
        if different or near != bool(state[edges.NEAR_POINT]):
            sys.exit(f"case {case}: differs at {[(hex(i), expected[i], state.data[i]) for i in different[:10]]}\n{first}\n{second}")
        written = any(expected[i] != DATA_IMAGE[i] for i in range(TABLES[0], TABLES[1]))
        seen[("drawn" if written else "nothing") + f" {first.outcode:#x}/{second.outcode:#x}"[:0]] += 1
        seen[f"routine {state.data[edges.ROUTINES + 2 * (state.data[edges.CLASS_OF_FIRST + first.outcode] + state.data[edges.CLASS_OF_SECOND + second.outcode])]:02x}"
             f"{state.data[edges.ROUTINES + 1 + 2 * (state.data[edges.CLASS_OF_FIRST + first.outcode] + state.data[edges.CLASS_OF_SECOND + second.outcode])]:02x}"] += 1
    routines = {k for k in seen if k.startswith("routine")}
    print(f"{cases} cases identical ({seen['the original and the rebuild both fail']} where both fail); {len(routines)} routines met; {seen['drawn']} drew columns")


if __name__ == "__main__":
    main()
