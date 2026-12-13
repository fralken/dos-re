"""The function keys (3B89): the item they select and the first place of the standings, compared with the original in Unicorn.

    uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_function_key [cases]
"""
import collections, random, sys

from indy500.core.memory import Memory
from indy500.race import settings as s
from indy500.tests.machine import DATA_IMAGE
from indy500.tests.test_settings import original

ENTRY = 0x3B89


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
    rng, counts = random.Random(5), collections.Counter()
    for _ in range(cases):
        m = Memory(DATA_IMAGE)
        m[s.SESSION] = rng.randrange(3)
        for address in (s.RACE_PLACE, s.QUALIFYING_PLACE, s.SELECTED, s.FIRST_PLACE):
            m[address] = rng.choice((0, 1, 2, 32, 33, 34, rng.randrange(1, 34), rng.randrange(0x10000)))
        scan = rng.randrange(s.F1, s.PIT_BOARD_KEY + 1)
        expected = original(m.data, ENTRY, scan)
        s.function_key(m, scan)
        if expected is None or bytes(m.data) != expected:
            print("different:", hex(scan), "session", m[s.SESSION], "places", m[s.RACE_PLACE], m[s.QUALIFYING_PLACE],
                  "item", m[s.SELECTED], "first", m[s.FIRST_PLACE], "original", expected and
                  (Memory(bytearray(expected))[s.SELECTED], Memory(bytearray(expected))[s.FIRST_PLACE]))
            sys.exit(1)
        counts["identical"] += 1
        counts[f"item {m[s.SELECTED]}"] += 1
    print(f"{cases} cases: {dict(counts)}")


if __name__ == "__main__":
    main()
