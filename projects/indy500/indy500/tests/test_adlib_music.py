"""Compare the rebuilt sequencer of the AdLib driver with the original run in Unicorn.

Usage: uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_adlib_music [runs] [ticks]

First the music of the game (item 0 of INDY.1), started and ticked; then random music: a header
(which channel each of the 9 voices plays), random messages (notes, off, program change, pitch
bend, messages the driver ignores, running status, waits, the end and the loop) and random
instruments. After every tick the writes to the chip and the whole block of the driver must be
identical.
"""
import collections
import random
import sys

from indy500.drivers.adlib import AdlibDriver
from indy500.core import archive, gamefiles
from indy500.tests.adlib_oracle import MUSIC, AdlibDriver as Original


def random_music(rng):
    voices = bytes(rng.choice((0, 1, 2, 3, 9)) for _ in range(9))
    out = bytearray(0x30)
    out[0:2] = (0x30).to_bytes(2, "little")
    out[0x22:0x2B] = voices
    channels = sorted(set(voices)) + [rng.randrange(16)]
    status = None
    for _ in range(rng.randrange(20, 120)):
        channel = rng.choice(channels)
        kind = rng.choice(("on", "on", "on", "off", "off", "program", "bend", "other", "run"))
        note = rng.randrange(20, 100) if rng.random() < 0.8 else rng.randrange(128)
        if kind == "on":
            out += bytes((0x90 | channel, note, rng.choice((0, 40, 90, 127))))
            status = 0x90
        elif kind == "off":
            out += bytes((0x80 | channel, note, 64))
            status = 0x80
        elif kind == "program":
            out += bytes((0xC0 | channel, rng.randrange(0, 12)))
            status = 0xC0
        elif kind == "bend":
            out += bytes((0xE0 | channel, rng.randrange(128), rng.randrange(128)))
            status = 0xE0
        elif kind == "other":
            out += bytes((rng.choice((0xA0, 0xB0, 0xD0)) | channel, 7, rng.randrange(128)))
            status = 0xB0
        elif status in (0x80, 0x90):
            out += bytes((note, rng.choice((0, 50, 100))))
        else:
            continue
        out.append(rng.choice((0, 0, 1, 2, 5)))
    out += b"\xfc\x80" if rng.random() < 0.7 else b"\xfc\x00"
    return bytes(out)


def main():
    runs = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    ticks = int(sys.argv[2]) if len(sys.argv) > 2 else 400
    rng = random.Random(500)
    seen = collections.Counter()
    real = archive.item(gamefiles.read("INDY.1"), 0)
    for run in range(runs + 1):
        original, rebuilt = Original(), AdlibDriver()
        music = real if run == 0 else random_music(rng)
        if run:
            original.load_music(music)
            for address in (0x180, 0x18C, 0x198, 0x1A4, 0x1B0, 0x1BC, 0x1C8, 0x1E0):
                data = rng.randbytes(12)
                original.poke(address, data)
                rebuilt.m[address:address + 12] = data
        original.call("start music", cx=MUSIC)
        rebuilt.start_music(music, MUSIC)
        total = ticks * (10 if run == 0 else 1)
        for tick in range(total + 1):
            if tick:
                original.call("tick")
                before = len(rebuilt.writes)
                rebuilt.tick()
            else:
                before = 0
            expected = [(port, value) for _, port, value in original.last]
            got = rebuilt.writes[before:] if tick else rebuilt.writes
            if expected != got:
                sys.exit(f"run {run} tick {tick}: writes differ\n{expected[:20]}\n{got[:20]}")
            if original.image() != bytes(rebuilt.m):
                where = [hex(i) for i, (a, b) in enumerate(zip(original.image(), rebuilt.m)) if a != b]
                sys.exit(f"run {run} tick {tick}: block differs at {where[:12]}")
            seen["ticks"] += 1
            seen["writes"] += len(expected)
    print(f"the music of the game and {runs} random ones: {dict(seen)}")


if __name__ == "__main__":
    main()
