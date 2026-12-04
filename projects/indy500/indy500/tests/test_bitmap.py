"""Check the bitmap layout against every item of the user's archives.

Usage: python3 -m indy500.tests.test_bitmap

Counts the items that fit the layout of sim/bitmap.py; the counts are the ones found when the
layout was worked out (a change in them means the files are not the same version). Also checks
the decoder on a small made-up item. This test does not need Unicorn.
"""
import struct

from indy500.core import archive, bitmap, gamefiles
from indy500.drivers import palette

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
    data = gamefiles.read("INDY.2")
    for number, rows in bitmap.PLANAR_ITEMS.items():
        picture = bitmap.planar(archive.item(data, number), rows)
        assert len(picture) == rows and all(len(row) == 320 for row in picture)
    print("planar: 5 pictures of 320 pixels")
    palettes = palette.load()
    assert len(palettes) == 3 and all(len(colours) == 24 for _, _, colours in palettes)
    ramp = [colour[0] for colour in palettes[2][2][:16]]
    six_bit = (0, 4, 8, 12, 17, 21, 25, 29, 34, 38, 42, 46, 51, 55, 59, 63)
    assert ramp == [round(value * 255 / 63) for value in six_bit], ramp
    assert all(colour[0] == colour[1] == colour[2] for colour in palettes[2][2][:16])
    print("palettes: three, the last a ramp of 16 grey levels")
    tyres = bitmap.split(archive.item(data, 12))
    assert len(tyres) == 30 and sum(8 + 2 * sprite.size for sprite in tyres) == len(archive.item(data, 12))
    print("tyres: 30 bitmaps in INDY.2 item 12")


if __name__ == "__main__":
    main()
