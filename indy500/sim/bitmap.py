"""The bitmaps of the game's archives (INDY.1 and INDY.2), as far as they are understood.

An item that is a bitmap starts with four words: width, height, a number that differs from
bitmap to bitmap (not understood yet) and a size (about half of the data). The rows follow, each
`(width + 1) // 2` bytes of 4-bit pixels, high nibble first, then one to three bytes the same
for every row of a bitmap (not understood: a mask, or the border of a sprite). The pixel is a
grey level in the photographs (0 black, 15 white), so it is an index into a palette that the
driver sets for the video adapter; the palette itself is not read yet.

175 of the 193 items fit this layout (see `tests/test_bitmap.py`); the others are code, data or
another kind of picture.
"""
import struct

HEADER = 8
MAX_WIDTH, MAX_HEIGHT, MAX_TAIL = 640, 400, 3


class Bitmap:
    def __init__(self, width, height, number, size, pixels, tails):
        self.width, self.height, self.number, self.size = width, height, number, size
        self.pixels, self.tails = pixels, tails       # rows of 0-15; the bytes after each row


def decode(item):
    """The bitmap in an item (bytes), or None if the item does not have that layout."""
    if len(item) <= HEADER:
        return None
    width, height, number, size = struct.unpack_from("<4H", item, 0)
    if not (0 < width <= MAX_WIDTH and 0 < height <= MAX_HEIGHT):
        return None
    body = item[HEADER:]
    stride, remainder = divmod(len(body), height)
    packed = (width + 1) // 2
    if remainder or not 0 <= stride - packed <= MAX_TAIL:
        return None
    pixels, tails = [], []
    for y in range(height):
        line = body[y * stride:(y + 1) * stride]
        row = []
        for byte in line[:packed]:
            row += (byte >> 4, byte & 15)
        pixels.append(row[:width])
        tails.append(bytes(line[packed:]))
    return Bitmap(width, height, number, size, pixels, tails)


DASHBOARD_ITEMS, DASHBOARD_WIDTH, DASHBOARD_ROWS = (8, 9, 10, 11), 40, 208      # INDY.2
DASHBOARD_BANDS = 4


def monochrome(item):
    """Rows of 0 and 1 of a 1-bit picture of 320x208: INDY.2 items 8-11. Each is a picture of its
    own (round gauges, other round gauges, flat gauges, the name and flags), in four bands of 52
    rows. They are not the planes of one picture: put on top of one another they overlap. How the
    game combines them and with which colours is not understood."""
    return [[item[y * DASHBOARD_WIDTH + x // 8] >> (7 - x % 8) & 1
             for x in range(DASHBOARD_WIDTH * 8)] for y in range(DASHBOARD_ROWS)]
