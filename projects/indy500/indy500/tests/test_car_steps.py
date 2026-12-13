"""Compare the steps that draw the cars (0000:81CB-82C7 and the loop 82D7-8328) with the original in Unicorn: which cars of the
far and the near list each condition takes, in which order, and the byte PIT_STRETCH (A51E) when each is drawn (8498 reads it to
leave the cars on the stretch of the pits out of the mirrors). The drawing (83B3) is replaced by a `ret`.

    uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_car_steps [cases]
"""
import collections, random, struct, sys

from unicorn import UC_HOOK_CODE, UcError
from unicorn.x86_const import UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_SI, UC_X86_REG_SP, UC_X86_REG_SS

from indy500.core.memory import Memory
from indy500.field.special import PITS_END, PITS_START
from indy500.render3d import car_sprites
from indy500.tests.machine import DATA, DATA_IMAGE, STACK, STOP, finished, machine, patch_code

DRAW = 0x83B3
FAR_COUNT, FAR_LIST, NEAR_COUNT, NEAR_LIST = 0xA4EE, 0xA46A, 0xA4F0, 0xA4AC
ENTRIES = 0xA320                       # records of five words (distance, car, along, lateral, angle); the lists point at the second word
STEPS = ("81D6", "81EE", "8202", "8223", "8255", "826E", "82A0", "82AF", "82C7", "81CB")
drawn = []


def watch(uc, address, size, data):
    if address == DRAW:
        pointer = uc.reg_read(UC_X86_REG_SI)
        drawn.append((pointer, uc.mem_read(DATA + car_sprites.PIT_STRETCH, 1)[0]))


def place(rng):
    """A place on the lap near the limits that the conditions test, or anywhere."""
    limits = (PITS_START, PITS_END, car_sprites.START_ZONE, car_sprites.SECOND_ZONE)
    if rng.random() < 0.5:
        return (rng.choice(limits) + rng.randrange(-3, 3)) & 0xFFFF
    return rng.randrange(0x10000)


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
    patch_code()
    machine.mem_write(DRAW, b"\xc3")
    machine.hook_add(UC_HOOK_CODE, watch, begin=DRAW, end=DRAW)
    rng, seen = random.Random(82), collections.Counter()
    for case in range(cases):
        m = Memory(bytearray(DATA_IMAGE))
        m.data[car_sprites.PIT_STRETCH] = rng.choice((0, 0xFF, rng.randrange(256)))
        count = rng.randrange(12)
        entries = []
        for number in range(count):
            lateral = (car_sprites.FIRST_LATERAL + rng.randrange(-3, 3)) & 0xFFFF if rng.random() < 0.3 else rng.randrange(0x10000)
            entry = (rng.randrange(0x10000), 0x9A9E + 0x44 * number, place(rng), lateral, rng.randrange(0x10000))
            for k, value in enumerate(entry):
                m[ENTRIES + 10 * number + 2 * k] = value
            entries.append(entry)
        far, near = [], []
        for number in range(count):
            (far if rng.random() < 0.5 else near).append(number)
        lists = {}
        for count_address, list_address, numbers in ((FAR_COUNT, FAR_LIST, far), (NEAR_COUNT, NEAR_LIST, near)):
            slots = [ENTRIES + 10 * n + 2 for n in numbers]
            for _ in range(rng.randrange(3)):                        # cars already drawn at an earlier step
                slots.insert(rng.randrange(len(slots) + 1), 0)
            m[count_address] = len(slots)
            for k, pointer in enumerate(slots):
                m[list_address + 2 * k] = pointer
            lists[list_address] = len(slots)
        step = rng.choice(STEPS)
        machine.mem_write(DATA, bytes(m.data))
        machine.mem_write(STACK + 0xF000, struct.pack("<H", STOP))
        for register, value in ((UC_X86_REG_CS, 0), (UC_X86_REG_DS, DATA >> 4), (UC_X86_REG_SS, STACK >> 4), (UC_X86_REG_SP, 0xF000)):
            machine.reg_write(register, value)
        drawn.clear()
        finished.clear()
        try:
            machine.emu_start(int(step, 16), 0, count=20000)
        except UcError as error:
            sys.exit(f"case {case}: {error}")
        if not finished:
            sys.exit(f"case {case}: the original did not return")
        after = Memory(bytearray(machine.mem_read(DATA, 0x10000)))
        groups = ([entries[n] for n in far], [entries[n] for n in near])
        rebuilt = []
        for entry in car_sprites.select(m, step, groups):
            rebuilt.append((ENTRIES + 10 * entries.index(entry) + 2, m.data[car_sprites.PIT_STRETCH]))
        left = sorted(after[a + 2 * k] for a, n in lists.items() for k in range(n) if after[a + 2 * k])
        left_rebuilt = sorted(ENTRIES + 10 * entries.index(e) + 2 for group in groups for e in group)
        if rebuilt != drawn or left != left_rebuilt or after.data[car_sprites.PIT_STRETCH] != m.data[car_sprites.PIT_STRETCH]:
            print(f"case {case}, step {step}: original {[(hex(p), hex(b)) for p, b in drawn]}, rebuild {[(hex(p), hex(b)) for p, b in rebuilt]}")
            print("  left", [hex(p) for p in left], [hex(p) for p in left_rebuilt], "byte", after.data[car_sprites.PIT_STRETCH], m.data[car_sprites.PIT_STRETCH])
            sys.exit(1)
        seen["identical"] += 1
        seen[f"step {step}"] += 1
        seen["cars marked FFh"] += sum(1 for _, b in drawn if b == 0xFF)
    print(f"{cases} cases: {dict(seen)}")


if __name__ == "__main__":
    main()
