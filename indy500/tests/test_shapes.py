"""Check the layout of the car shapes against the user's INDY.2.

Usage: python3 -m indy500.tests.test_shapes

Every record of both sets must end exactly where the next one starts (or at the end of the
item), and the counts are those found when the layout was worked out. This test does not need
Unicorn.
"""
import struct

from indy500.core import archive, gamefiles, shapes


def main():
    data = gamefiles.read("INDY.2")
    for number, base, kind in ((3, shapes.FAR_BASE, "far"), (2, shapes.NEAR_BASE, "near")):
        directory, blob = archive.item(data, number), archive.item(data, 1 if number == 3 else 0)
        if number == 3:
            starts = [o - base for o in struct.unpack(f"<{len(directory) // 4}I", directory)]
        else:
            words = struct.unpack(f"<{len(directory) // 2}H", directory)
            starts = [words[2 * k + 1] * 16 + words[2 * k] - base for k in range(len(words) // 2)]
        order = sorted(starts)
        assert len(set(starts)) == len(starts)
        for position, start in enumerate(order):
            end = shapes.parse_record(blob, start)[1]
            assert end == (order[position + 1] if position + 1 < len(order) else len(blob)), (kind, start)
        print(f"{kind}: {len(starts)} records, each ends where the next begins")
    far = shapes.far_records()
    near_first, near_second = shapes.near_records()
    assert (len(far), len(near_first), len(near_second)) == (352, 168, 168)
    assert len(far) == shapes.FAR_SIZES * shapes.FAR_HEADINGS
    assert len(near_first) == shapes.NEAR_SIZES * shapes.NEAR_HEADINGS
    assert shapes.pixels(far[0]) and max(c for c, _ in shapes.pixels(far[-1])) > 5
    print("sets: 352 far records, 2 x 168 near records")


if __name__ == "__main__":
    main()
