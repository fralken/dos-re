"""Compare the rebuilt AdLib driver with the original run in Unicorn.

Usage: uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_adlib [runs] [calls]

Random sequences of calls (reset, stop, start and stop of the engine, update of the engine sounds with arguments that often
repeat, the four one-shot effects) go to both, in odd runs with random effect scripts and instruments; after every call the writes to the chip ports
and the whole 3648-byte block of the driver must be identical.
"""
import collections
import random
import sys

from unicorn import x86_const

from indy500.drivers.adlib import AdlibDriver
from indy500.tests.adlib_oracle import AdlibDriver as Original

EFFECTS = ("crash", "effect 7", "effect 8", "effect 9")
ENTRY = {"crash": 0x12, "effect 7": 0x15, "effect 8": 0x18, "effect 9": 0x1B}


def random_script(rng):
    """A script of the effect language: skip (80h), notes (83h), repeats (81h, 82h), jump to
    the start (85h), end (84h). It always starts with a note, so a jump cannot loop for ever."""
    out = b""
    if rng.random() < 0.7:
        out += bytes((rng.choice((0x81, 0x82)), rng.randrange(0, 4)))
    out += bytes((0x83, rng.randrange(1, 6))) + rng.randbytes(4)
    for _ in range(rng.randrange(0, 3)):
        if rng.random() < 0.4:
            out += bytes((0x80, rng.randrange(0x100)))
        if rng.random() < 0.6:
            out += bytes((rng.choice((0x81, 0x82)), rng.randrange(0, 4)))
        if rng.random() < 0.5:
            out += bytes((0x83, rng.randrange(1, 6))) + rng.randbytes(4)
    return out[:10] + bytes((0x85 if rng.random() < 0.3 else 0x84,))


def perturb(rng, original, rebuilt):
    """The same random scripts and instruments in both drivers (the real data never use some of
    the opcodes or the high bits of the level byte)."""
    for address in (0x388, 0x393, 0x39E, 0x3A9):
        script = random_script(rng)
        original.poke(address, script)
        rebuilt.m[address:address + len(script)] = script
    for address in (0x28F, 0x29B, 0x2A7, 0x2B3, 0x2BF):
        data = rng.randbytes(12)
        original.poke(address, data)
        rebuilt.m[address:address + 12] = data


def main():
    runs = int(sys.argv[1]) if len(sys.argv) > 1 else 30
    calls = int(sys.argv[2]) if len(sys.argv) > 2 else 60
    rng = random.Random(500)
    seen = collections.Counter()
    for run in range(runs):
        original, rebuilt = Original(), AdlibDriver()
        if original.image() != bytes(rebuilt.m):
            sys.exit("the image in the rebuild differs from the one in the original")
        if run % 2:
            perturb(rng, original, rebuilt)
        previous = dict(di=0, si=0, bp=0, ax=0, bl=0, bh=0, dl=0, dh=0)
        for index in range(calls):
            kind = rng.choice(("reset", "stop", "start_engine", "stop_engine", "update", "update", "update",
                               "update", "effect"))
            before = len(rebuilt.writes)
            if kind == "update":
                arguments = dict(previous)
                for name in rng.sample(sorted(arguments), rng.randrange(1, 5)):
                    arguments[name] = (rng.randrange(0x10000) if name in ("di", "si", "bp", "ax")
                                       else rng.randrange(0x100))
                if rng.random() < 0.2:
                    arguments["ax"] = rng.randrange(0x2000)
                previous = arguments
                original.call("update", **arguments)
                rebuilt.update(**arguments)
            elif kind == "effect":
                name, strength = rng.choice(EFFECTS), rng.randrange(0x100)
                original.call(ENTRY[name], dl=strength)
                rebuilt.start_effect(name, strength)
            else:
                original.call({"reset": 0x21, "stop": 0x06, "start_engine": 0x09,
                               "stop_engine": 0x0C}[kind])
                getattr(rebuilt, kind)()
            expected = [(port, value) for _, port, value in original.last]
            if expected != rebuilt.writes[before:]:
                sys.exit(f"run {run} call {index} {kind}: writes differ\n{expected}\n"
                         f"{rebuilt.writes[before:]}")
            if original.image() != bytes(rebuilt.m):
                where = [hex(i) for i, (a, b) in enumerate(zip(original.image(), rebuilt.m))
                         if a != b]
                sys.exit(f"run {run} call {index} {kind}: block differs at {where[:12]}")
            seen[kind] += 1
            seen["writes"] += len(expected)
    print(f"{runs} runs of {calls} calls: {dict(seen)}")


if __name__ == "__main__":
    main()
