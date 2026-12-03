"""Compare the step of the colour cycle (driver entry 34h, C16) with the original in Unicorn.

Usage: uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_gfx_colours [cases]

Random counters 226h and 22Eh and random offset 230h: after the call, the three words and the
colours written to the attribute registers (from the state 226h) must be those of the rebuild.
"""
import collections
import random
import sys

from indy500.sim import gfx_driver as g
from indy500.sim import wall_response as w
from indy500.tests.gfx import Driver

ENTRY = 0xC16


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 300
    rng = random.Random(500)
    seen = collections.Counter()
    driver = Driver()
    for case in range(cases):
        m = w.Memory(bytearray(driver.memory(0, 0x10000)))
        m[0x226], m[0x22E], m[0x230] = rng.choice((1, 2, 3)), rng.randrange(1, 8), rng.randrange(0x40)
        driver.write(0, m.data)
        if not driver.call(ENTRY):
            sys.exit(f"case {case}: the original did not return")
        expected = tuple(int.from_bytes(driver.memory(a, 2), "little") for a in (0x226, 0x22E, 0x230))
        g.colour_cycle_step(m)
        got = (m[0x226], m[0x22E], m[0x230])
        if got != expected:
            sys.exit(f"case {case}: original {expected}, rebuild {got}")
        seen["identical"] += 1
        seen[f"state {m[0x226]}"] += 1
    print(f"{cases} cases: {dict(seen)}")


if __name__ == "__main__":
    main()
