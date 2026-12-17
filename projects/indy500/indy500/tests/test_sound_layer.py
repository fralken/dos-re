"""Compare the rebuilt sound layer of the game (indy500/sound/layer.py) with the original code.

Usage: uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_sound_layer [cases]

Each routine (C3A3 with the three values of the dispatch word, C4AF, C4C2, C4CD, C4DD, C4FD,
C52A, C540, C5B2, and the options of the sound: C32D with AX, C360 with the value it returns, C368) runs on random sound variables in Unicorn and
in Python (4F52, the messages, is the real one). The driver is a
stand-in in both: a call through the table at DS:3950 records its number and registers. The
calls, in order, and the whole data segment must be identical.
"""
import collections
import random
import sys

from unicorn import UC_HOOK_CODE
from unicorn.x86_const import (UC_X86_REG_AX, UC_X86_REG_BP, UC_X86_REG_BX, UC_X86_REG_CS,
                               UC_X86_REG_CX, UC_X86_REG_DI, UC_X86_REG_DS, UC_X86_REG_DX,
                               UC_X86_REG_SI, UC_X86_REG_SP, UC_X86_REG_SS)

from indy500.sound import layer as sound
from indy500.core.memory import Memory
from indy500.tests.generated import generated_states
from indy500.tests.machine import DATA, STACK, STOP, finished, header, image, machine, patch_code

TABLE = 0x3950
HOOKS = 0xE000                                # the stand-in driver: a retf at each of these
ENTRIES = {0: "tick", 1: "start music", 2: "stop", 3: "start engine", 4: "stop engine",
           5: "update", 6: "crash", 7: "effect 7", 8: "effect 8", 9: "effect 9", 10: "nothing",
           11: "reset"}
ROUTINES = {"timer": (0xC3A3, "timer"), "switch_to_music": (0xC4AF, "switch_to_music"),
            "stop_car_sounds_if_no_music": (0xC4C2, "stop_car_sounds_if_no_music"),
            "leave_music": (0xC4CD, "leave_music"), "start_music": (0xC4DD, "start_music"),
            "count_down_music": (0xC4FD, "count_down_music"), "stop_music": (0xC52A, "stop_music"),
            "start_car_sounds": (0xC540, "start_car_sounds"),
            "stop_car_sounds": (0xC5B2, "stop_car_sounds"), "sound_key": (0xC368, "sound_key"),
            "set_sound_option": (0xC32D, "set_sound_option"), "sound_option": (0xC360, "sound_option")}
recorded = []


def hook(uc, address, size, data):
    if HOOKS <= address < HOOKS + 16 * 12 and (address - HOOKS) % 16 == 0:
        number = (address - HOOKS) // 16
        registers = {name: uc.reg_read(register) for name, register in (
            ("di", UC_X86_REG_DI), ("si", UC_X86_REG_SI), ("bp", UC_X86_REG_BP),
            ("ax", UC_X86_REG_AX), ("bx", UC_X86_REG_BX), ("cx", UC_X86_REG_CX),
            ("dx", UC_X86_REG_DX))}
        used = {5: ("di", "si", "bp", "ax", "bx", "dx"), 1: ("cx",)}.get(number, ())
        arguments = {name: registers[name] for name in used}
        if number in (6, 7, 8, 9):
            arguments = {"dl": registers["dx"] & 0xFF}
        recorded.append((number, arguments))


class Recorder:
    """The stand-in driver of the rebuild: records the same things."""

    def __init__(self):
        self.calls = []

    def tick(self):
        self.calls.append((0, {}))

    def start_music(self, music, segment):
        self.calls.append((1, {"cx": segment}))

    def stop(self):
        self.calls.append((2, {}))

    def start_engine(self):
        self.calls.append((3, {}))

    def reset(self):
        self.calls.append((11, {}))

    def update(self, di, si, bp, ax, bl, bh, dl, dh):
        self.calls.append((5, {"di": di, "si": si, "bp": bp, "ax": ax, "bx": bh << 8 | bl,
                               "dx": dh << 8 | dl}))

    def start_effect(self, name, strength):
        number = next(key for key, value in ENTRIES.items() if value == name)
        self.calls.append((number, {"dl": strength}))


def run_original(state, entry, ax=0):
    machine.mem_write(DATA, state)
    stack_top = 0xF000
    machine.mem_write(STACK + stack_top - 2, STOP.to_bytes(2, "little"))
    for register, value in ((UC_X86_REG_CS, 0), (UC_X86_REG_DS, DATA >> 4),
                            (UC_X86_REG_SS, STACK >> 4), (UC_X86_REG_SP, stack_top - 2), (UC_X86_REG_AX, ax)):
        machine.reg_write(register, value)
    recorded.clear()
    finished.clear()
    machine.emu_start(entry, 0, count=20000)
    return bytes(machine.mem_read(DATA, 0x10000)), list(recorded), machine.reg_read(UC_X86_REG_AX)


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
    patch_code()
    machine.mem_write(0x4F52, image[header + 0x4F52:header + 0x4F53])   # the messages of the options (machine.py makes 4F52 a `ret`)
    for number in range(12):
        machine.mem_write(HOOKS + 16 * number, b"\xcb")
    machine.hook_add(UC_HOOK_CODE, hook)
    rng = random.Random(500)
    states = list(generated_states(30))
    seen = collections.Counter()
    for case in range(cases):
        name = rng.choice(sorted(ROUTINES))
        entry, method = ROUTINES[name]
        m = Memory(rng.choice(states))
        for address in range(0xA820, 0xA890):
            m.data[address] = rng.choice((0, 0, 1, 2, 0x7F, 0x80, 0xFF, rng.randrange(256)))
        m[sound.DISPATCH] = rng.choice((sound.IDLE, sound.MUSIC_TICK, sound.CAR_SOUND))
        m[sound.MUSIC_SEGMENT] = rng.choice((0, 0x2FC7, rng.randrange(0x10000)))
        for address in sound.POSITION + (sound.WANDER, sound.WANDER_BASE):
            if rng.random() < 0.7:
                m[address] = rng.randrange(0x10000) if rng.random() < 0.3 else rng.randrange(0x7000)
        m.data[sound.WANDER_COUNT] = rng.choice((1, 1, 2, rng.randrange(256)))
        m.data[sound.WAITING] = rng.choice((0, 1, 1, 2, rng.randrange(256)))
        for number in range(12):                 # the far pointers of the driver's entries
            m.data[TABLE + 4 * number:TABLE + 4 * number + 4] = (
                (HOOKS + 16 * number).to_bytes(2, "little") + bytes(2))
        before = bytes(m.data)
        option = rng.choice((0, 1, 2, 3, rng.randrange(0x10000)))
        expected = run_original(before, entry, option)
        driver = Recorder()
        layer = sound.SoundLayer(m, driver)
        result = layer.set_sound_option(option) if name == "set_sound_option" else getattr(layer, method)()
        returned = name != "sound_option" or result == expected[2] & 0xFFFF
        if bytes(m.data) != expected[0] or driver.calls != expected[1] or not returned:
            where = [f"{i:04X}: {expected[0][i]:02X} != {m.data[i]:02X}"
                     for i in range(0x10000) if expected[0][i] != m.data[i]]
            sys.exit(f"case {case} {name}: memory {where[:10]}\n{expected[1]}\n{driver.calls}")
        seen[name] += 1
        seen.update(f"call {ENTRIES[number]}" for number, _ in driver.calls)
    print(f"{cases} cases: {dict(seen)}")


if __name__ == "__main__":
    main()
