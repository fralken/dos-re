"""The sprites of the cars: the far set (entry 49h) and the mirrors (6Dh, 4Ch, 70h)."""
from .common import BIT_MASK_INDEX, ROW_BYTES, TEXTURE_BASE, _paint, _word, set_colour
from indy500.core.fixed_math import SIGN, WORD, signed
from indy500.hardware.ega import BIT_MASK, GRAPHICS_ADDRESS, GRAPHICS_DATA, register


# --- the sprites of the far cars (entry 49h, routines 1050 and 1152) ---------------------------------
ROW_ADDRESSES, RIGHT_MASK_TABLE, COLUMN_TABLE, LEFT_MASK_TABLE = 0x4C74, 0x574C, 0x4FCC, 0x538C


MAX_ROW = 0x7C


def _draw_spans(ega, code, stack, groups, colours, shift, sign, scales, place, tables, stride):
    """The loop of 49h and 4Ch: for each group of rows of one colour, its rows (one in `period` left out, at the scale) as spans of a byte
    with a left mask, whole bytes and a byte with a right mask. `place(first_row, rows)` gives (count, address before the first row) or None
    when the group is not in view; `tables` are the masks on the right, the columns and the masks on the left."""
    right_masks, columns, left_masks = tables
    colours = {0x0C: colours & 0xFF, 0x09: colours >> 8}       # the two colours of the car, in place of 0Ch and 09h
    period = stack[(scales - 1) & WORD]

    def column(byte):
        """The pixel column of a column byte of the shape, at the scale (mirrored: counted from the right)."""
        value = _word(stack, scales + 2 * byte)
        return (-value - 1) & WORD if sign & SIGN else value

    for colour, line, rows in groups:
        set_colour(ega, colours.get(colour, colour) << 8)
        ega.out(GRAPHICS_ADDRESS, 1, BIT_MASK_INDEX)
        left_out = stack[(scales + line - 0xFA) & WORD]
        placed = place(stack[(scales + line - 0x7D) & WORD], rows)
        if placed is None:
            continue
        count, address = placed
        for left, right in rows[:count]:
            left_out = (left_out - 1) & 0xFF
            if left_out == 0:                                    # a row left out
                left_out = period
                continue
            if sign & SIGN:
                last, first = column(left), column(right)
            else:
                last, first = column(right), column(left)
            right_mask = code[(shift + last + right_masks) & WORD]
            right_column = code[(shift + last + columns) & WORD]
            left_mask = code[(shift + first + left_masks) & WORD]
            left_column = code[(shift + first + columns) & WORD]
            span = (right_column - left_column) & WORD
            at = (address + left_column) & WORD
            if span:
                ega.out(GRAPHICS_DATA, 1, left_mask)
                _paint(ega, at, left_mask)
                ega.out(GRAPHICS_DATA, 1, 0xFF)
                for k in range(1, span):
                    ega.write((at + k) & WORD, 0xFF)
                at += span
                left_mask = 0xFF
            mask = left_mask & right_mask
            ega.out(GRAPHICS_DATA, 1, mask)
            _paint(ega, at & WORD, mask)
            address = (address + stride) & WORD


def draw_far_shape(ega, code, stack, groups, colours, shift, sign, scales, y_offset):
    """Entry 49h: draw the spans of a record (`shapes.parse_record`) for a car seen from afar.

    `code` is the driver's segment (its tables), `stack` the stack segment of the game (the scale
    tables at BP (`scales`): SS:BP-1 the period of the rows that are left out, SS:BP+di-FAh how many rows
    to leave out first, SS:BP+di-7Dh the first row, and a word per column byte at SS:BP+2*byte that
    maps it to a pixel column), `colours` (AL and AH) the two colours of the car, `shift` (BX) the column shift, `sign` (DX) the
    sign (negative: the mirror image) and `y_offset` the row shift (DI of the entry)."""
    def place(first_row, rows):
        y = signed(first_row + y_offset)
        if y < 0 or y > MAX_ROW - 1:
            return None
        return min(y + len(rows), MAX_ROW) - y, (_word(code, ROW_ADDRESSES + 2 * y) - 1) & WORD

    _draw_spans(ega, code, stack, groups, colours, shift, sign, scales, place, (RIGHT_MASK_TABLE, COLUMN_TABLE, LEFT_MASK_TABLE), ROW_BYTES)


# --- the mirrors: a buffer of 11 rows of 9 bytes in the off-screen planes (entries 6Dh, 4Ch and 70h) --------------
MIRROR_ROWS, MIRROR_STRIDE, MIRROR_BUFFER = 11, 9, TEXTURE_BASE + 0x4D70


MIRROR_ROW_ADDRESSES, MIRROR_COLUMNS, MIRROR_RIGHT_MASKS, MIRROR_LEFT_MASKS = 0x4DD4, 0x5998, 0x5B48, 0x5A70


MIRROR_SCREEN = 0x1810                     # the first row of the mirrors on the page: row 154, column 0


def clear_mirrors(ega):
    """Entry 6Dh (3FCD): the buffer of the mirrors is sky (colour 0Bh) for two rows and road (07h) for the rest."""
    address = MIRROR_BUFFER
    for colour, count in ((0x0B, 18), (0x07, 82)):
        set_colour(ega, colour << 8)
        ega.out(GRAPHICS_ADDRESS, 2, register(BIT_MASK, 0xFF))
        for _ in range(count):
            ega.write(address, 0)
            address += 1


def draw_mirror_shape(ega, code, stack, groups, colours, shift, sign, scales):
    """Entry 4Ch (1234): like 49h, the spans of a car behind the camera into the buffer of the mirrors (nine bytes a
    row, rows 0-10 from the row 3Ch of the shape) with the tables of the mirror (5998h, 5A70h, 5B48h)."""
    def place(first_row, rows):
        y = (first_row - 0x3C) & 0xFF
        if y & 0x80 or y > MIRROR_ROWS:
            return None
        return min(y + len(rows), MIRROR_ROWS) - y, (_word(code, MIRROR_ROW_ADDRESSES + 2 * y) + MIRROR_BUFFER - 1) & WORD

    _draw_spans(ega, code, stack, groups, colours, shift, sign, scales, place, (MIRROR_RIGHT_MASKS, MIRROR_COLUMNS, MIRROR_LEFT_MASKS), MIRROR_STRIDE)


def show_mirrors(ega, page=0):
    """Entry 70h (3FF9): copy the buffer to the two mirrors, five bytes on the left and five on the right of each
    of the 11 rows (the middle byte of the nine is in both)."""
    for plane in ega.planes:
        for row in range(MIRROR_ROWS):
            source = MIRROR_BUFFER + row * MIRROR_STRIDE
            destination = page + MIRROR_SCREEN + row * ROW_BYTES
            plane[destination:destination + 5] = plane[source:source + 5]
            plane[destination + 35:destination + 40] = plane[source + 4:source + 9]
