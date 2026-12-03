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


def split(item):
    """The bitmaps stored one after the other in an item (INDY.2 item 12: the 30 pictures of the tyres of
    the cockpit): each has the header of a bitmap and `2 * size` bytes of rows."""
    result, position = [], 0
    while position + HEADER <= len(item):
        size = struct.unpack_from("<H", item, position + 6)[0]
        end = position + HEADER + 2 * size
        bitmap = decode(item[position:end])
        if bitmap is None or end > len(item):
            break
        result.append(bitmap)
        position = end
    return result


PLANAR_ROW_BYTES = 40
PLANAR_ITEMS = {4: 27, 8: 52, 9: 52, 10: 52, 11: 52}          # INDY.2 item: rows of 320 pixels


def planar(item, rows):
    """Rows of 0-15 of a picture stored as four bit planes one after the other (the EGA way), each
    plane `rows` rows of 40 bytes. INDY.2 item 4 (27 rows: the crowd, three textures of 9 rows),
    items 8, 9 and 10 (52 rows: the three dashboards) and 11 (the band "SPEEDWAY INDY CAM"). The
    colours are those of palette 1 of sim/palette.py."""
    size = rows * PLANAR_ROW_BYTES
    assert len(item) == 4 * size, (len(item), size)
    result = []
    for y in range(rows):
        row = []
        for x in range(PLANAR_ROW_BYTES * 8):
            address, bit = y * PLANAR_ROW_BYTES + x // 8, 7 - x % 8
            row.append(sum((item[number * size + address] >> bit & 1) << number for number in range(4)))
        result.append(row)
    return result
