"""Compare the messages of the events (0000:4F52 record, 4F84-5049 choose and print, 3811-383A the pause key, B526-B576 Ctrl+S in the key loop of the
menus: C368 and the marks of the Setup menu, up to the drawing of the items) with the original in Unicorn: the whole data segment, and for 4F84 the text
that it prints (5FDE is replaced by a `ret` that records SI; C5B2 and C540, the sound of the pause, too).

    uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_messages [cases]
"""
import collections, random, struct, sys

from unicorn import UC_HOOK_CODE, UcError
from unicorn.x86_const import UC_X86_REG_BX, UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_SI, UC_X86_REG_SP, UC_X86_REG_SS

from indy500.core import messages as e
from indy500.core.memory import Memory
from indy500.menus import menu, screens
from indy500.render3d import status_bar
from indy500.sound import layer as sound
from indy500.tests.machine import DATA, DATA_IMAGE, PRISTINE, STACK, STOP, finished, header, image, machine

POST, CHOOSE, PAUSE, PRINT, STOP_SOUNDS, START_SOUNDS = 0x4F52, 0x4F84, 0x3811, 0x5FDE, 0xC5B2, 0xC540
MENU_SOUND_KEY, DRAW_ITEMS, KEY_LOOP = 0xB526, 0xB577, 0xB4CB      # the menu's Ctrl+S ends at the drawing of the items or back in the loop
printed = []


def watch(uc, address, size, data):
    if address == PRINT:
        printed.append(uc.reg_read(UC_X86_REG_SI))
    elif address in (DRAW_ITEMS, KEY_LOOP):
        finished.append(address)
        uc.emu_stop()


class QuietLayer(sound.SoundLayer):
    """The layer with C5B2 and C540 as `ret`, as in the machine."""
    def stop_car_sounds(self):
        pass

    def start_car_sounds(self):
        pass


def original(m, entry, bx=0):
    machine.mem_write(DATA, bytes(m.data))
    machine.mem_write(STACK + 0xF000, struct.pack("<H", STOP))
    for register, value in ((UC_X86_REG_CS, 0), (UC_X86_REG_DS, DATA >> 4), (UC_X86_REG_SS, STACK >> 4), (UC_X86_REG_SP, 0xF000),
                            (UC_X86_REG_BX, bx)):
        machine.reg_write(register, value)
    printed.clear()
    finished.clear()
    try:
        machine.emu_start(entry, 0, count=5000)
    except UcError as error:
        sys.exit(f"{entry:X}: {error}")
    if not finished:
        sys.exit(f"{entry:X}: the original did not return")
    return Memory(bytearray(machine.mem_read(DATA, 0x10000)))


def random_state(rng):
    m = Memory(bytearray(DATA_IMAGE))
    busy = rng.random()                                       # how many timers run: few, so that every path is met
    for event in range(0, e.OTHERS_END, 4):
        if rng.random() < busy * 0.4:
            m[e.TABLE + event] = rng.choice((1, rng.randrange(1, 400), rng.randrange(0x10000)))
        else:
            m[e.TABLE + event] = 0
    m[e.CURRENT] = rng.choice((0, rng.randrange(0, e.OTHERS_END, 4)))
    m[e.TICKS] = rng.randrange(0x10000)
    m[e.LAST_TICKS] = (m[e.TICKS] - rng.choice((0, 1, 4, rng.randrange(-300, 300), rng.randrange(0x10000)))) & 0xFFFF
    m[e.BLANKS] = rng.choice((0, 0, 1, 2, rng.randrange(0x10000)))
    m.data[e.MENU_STATE] = rng.randrange(256)
    m[e.WHEEL_STATE] = rng.randrange(0x10000)
    return m


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
    machine.mem_write(0, PRISTINE)
    machine.mem_write(POST, image[header + POST:header + POST + 1])          # machine.py turns 4F52 into a `ret` for the other tests
    for address in (PRINT, STOP_SOUNDS, START_SOUNDS):
        machine.mem_write(address, b"\xc3")
    machine.hook_add(UC_HOOK_CODE, watch, begin=PRINT, end=PRINT)
    for address in (DRAW_ITEMS, KEY_LOOP):
        machine.hook_add(UC_HOOK_CODE, watch, begin=address, end=address)
    rng, seen = random.Random(4), collections.Counter()
    for case in range(cases):
        m = random_state(rng)
        kind = rng.choice(("post", "choose", "choose", "pause", "menu key"))
        if kind == "post":
            event = rng.randrange(0, e.OTHERS_END, 4)
            expected, text = original(m, POST, event), None
            e.post(m, event)
            got = None
        elif kind == "choose":
            expected = original(m, CHOOSE)
            text = printed[0] if printed else None
            got = status_bar.message_text(m)
            seen[f"printed {'nothing' if text is None else 'blank' if text == e.BLANK_TEXT else hex(text)}"] += 1
        elif kind == "menu key":
            m.data[sound.FLAGS] = rng.randrange(256)
            m[menu.TITLE] = rng.choice((screens.SETUP["title"], screens.MAIN["title"], rng.randrange(0x10000)))
            m[menu.SELECTED] = rng.randrange(7)
            expected, text, got = original(m, MENU_SOUND_KEY), None, None
            layer = QuietLayer(m, None)
            layer.sound_key()
            drawn = screens.sound_key(m, layer.sound_option())
            if finished != [DRAW_ITEMS if drawn else KEY_LOOP]:
                sys.exit(f"case {case}: the original ended at {finished}, the rebuild draws: {drawn}")
            seen[f"menu key {'setup' if drawn else 'other'} {layer.sound_option()}"] += 1
        else:
            expected, text = original(m, PAUSE), None
            got = None
            seen[f"pause {'on' if e.pause(m) else 'off'}"] += 1
        if bytes(m.data) != bytes(expected.data) or got != text or len(printed) > 1:
            differ = [hex(a) for a in range(0x10000) if m.data[a] != expected.data[a]][:8]
            sys.exit(f"case {case}, {kind}: bytes differ at {differ}; printed {printed}, rebuild {got}")
        seen[f"{kind} identical"] += 1
    print(f"{cases} cases: {dict(sorted(seen.items()))}")


if __name__ == "__main__":
    main()
