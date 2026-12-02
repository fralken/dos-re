"""Check the bitmap layout against every item of the user's archives.

Usage: python3 -m indy500.tests.test_bitmap

Counts the items that fit the layout of sim/bitmap.py; the counts are the ones found when the
layout was worked out (a change in them means the files are not the same version). Also checks
the decoder on a small made-up item. This test does not need Unicorn.
"""
import struct

from indy500.sim import archive, bitmap, gamefiles

EXPECTED = {"INDY.1": (27, 6), "INDY.2": (148, 12)}


def main():
    item = struct.pack("<4HH", 3, 2, 7, 1, 0) + b"\x12\x30" + b"\xaa" + b"\x45\x60" + b"\xaa"
    # the made-up item: two rows of three pixels (two bytes) and one tail byte each
    item = struct.pack("<4H", 3, 2, 7, 4) + b"\x12\x30\xaa" + b"\x45\x60\xbb"
    found = bitmap.decode(item)
    assert found.pixels == [[1, 2, 3], [4, 5, 6]] and found.tails == [b"\xaa", b"\xbb"], found.pixels
    assert bitmap.decode(item[:-1]) is None
    for name, (good, other) in EXPECTED.items():
        data = gamefiles.read(name)
        decoded = [bitmap.decode(archive.item(data, i)) for i in range(archive.count(data))]
        count = sum(1 for d in decoded if d)
        assert all(0 <= p <= 15 for d in decoded if d for row in d.pixels for p in row)
        assert (count, len(decoded) - count) == (good, other), (name, count, len(decoded) - count)
        print(f"{name}: {count} bitmaps, {len(decoded) - count} other items")


if __name__ == "__main__":
    main()
