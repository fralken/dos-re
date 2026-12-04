"""The sprites of the cars: the far set (entry 49h) and the mirrors (6Dh, 4Ch, 70h)."""
from .common import BIT_MASK_INDEX, ROW_BYTES, TEXTURE_BASE, _paint, _word, set_colour


# --- the sprites of the far cars (entry 49h, routines 1050 and 1152) ---------------------------------
ROW_ADDRESSES, RIGHT_MASK_TABLE, COLUMN_TABLE, LEFT_MASK_TABLE = 0x4C74, 0x574C, 0x4FCC, 0x538C


MAX_ROW = 0x7C


def draw_far_shape(ega, code, stack, groups, ax, bx, dx, bp, y_offset):
    """Entry 49h: draw the spans of a record (`shapes.parse_record`) for a car seen from afar.

    `code` is the driver's segment (its tables), `stack` the stack segment of the game (the scale
    tables at BP: SS:BP-1 the period of the rows that are left out, SS:BP+di-FAh how many rows
    to leave out first, SS:BP+di-7Dh the first row, and a word per column byte at SS:BP+2*byte that
    maps it to a pixel column), AL and AH the two colours of the car, BX the column shift, DX the
    sign (negative: the mirror image) and `y_offset` the row shift (DI of the entry)."""
    mirror = dx & 0x8000
    colours = {0x0C: ax & 0xFF, 0x09: ax >> 8}
    period = stack[(bp - 1) & 0xFFFF]
    for colour, line, rows in groups:
        colour = colours.get(colour, colour)
        set_colour(ega, colour << 8)
        ega.out(0x3CE, 1, BIT_MASK_INDEX)                       # the index of the bit mask
        counter = stack[(bp + line - 0xFA) & 0xFFFF]
        y = stack[(bp + line - 0x7D) & 0xFFFF] + y_offset
        y = ((y + 0x8000) & 0xFFFF) - 0x8000
        if y < 0 or y > 0x7B:
            continue
        count = min(y + len(rows), MAX_ROW) - y
        address = (_word(code, ROW_ADDRESSES + 2 * y) - 1) & 0xFFFF
        for index in range(count):
            counter = (counter - 1) & 0xFF
            if counter == 0:
                counter = period
                continue
            left, right = rows[index]
            if mirror:
                far, near = left, right
                first = (-_word(stack, bp + 2 * far) - 1) & 0xFFFF
                second = (-_word(stack, bp + 2 * near) - 1) & 0xFFFF
            else:
                first = _word(stack, bp + 2 * right)
                second = _word(stack, bp + 2 * left)
            right_mask = code[(bx + first + RIGHT_MASK_TABLE) & 0xFFFF]
            right_column = code[(bx + first + COLUMN_TABLE) & 0xFFFF]
            left_mask = code[(bx + second + LEFT_MASK_TABLE) & 0xFFFF]
            left_column = _word(code, bx + second + COLUMN_TABLE) & 0xFF
            span = (right_column - left_column) & 0xFFFF
            di = (address + left_column) & 0xFFFF
            if span:
                ega.out(0x3CF, 1, left_mask)
                _paint(ega, di, left_mask)
                di += 1
                span -= 1
                ega.out(0x3CF, 1, 0xFF)
                for _ in range(span):
                    ega.write(di & 0xFFFF, 0xFF)
                    di += 1
                last = 0xFF
            else:
                last = left_mask
            mask = last & right_mask
            ega.out(0x3CF, 1, mask)
            _paint(ega, di & 0xFFFF, mask)
            address = (address + ROW_BYTES) & 0xFFFF


# --- the mirrors: a buffer of 11 rows of 9 bytes in the off-screen planes (entries 6Dh, 4Ch and 70h) --------------
MIRROR_ROWS, MIRROR_STRIDE, MIRROR_BUFFER = 11, 9, TEXTURE_BASE + 0x1500


MIRROR_ROW_ADDRESSES, MIRROR_COLUMNS, MIRROR_RIGHT_MASKS, MIRROR_LEFT_MASKS = 0x4DD4, 0x5998, 0x5B48, 0x5A70


MIRROR_SCREEN = 0x1810                     # the first row of the mirrors on the page: row 154, column 0


def clear_mirrors(ega):
    """Entry 6Dh (3FCD): the buffer of the mirrors is sky (colour 0Bh) for two rows and road (07h) for the rest."""
    address = MIRROR_BUFFER
    for colour, count in ((0x0B, 18), (0x07, 82)):
        set_colour(ega, colour << 8)
        ega.out(0x3CE, 2, 0xFF08)
        for _ in range(count):
            ega.write(address, 0)
            address += 1


def draw_mirror_shape(ega, code, stack, groups, ax, bx, dx, bp):
    """Entry 4Ch (1234): like 49h, the spans of a car behind the camera into the buffer of the mirrors (nine bytes a
    row, rows 0-10 from the row 3Ch of the shape) with the tables of the mirror (5998h, 5A70h, 5B48h)."""
    mirror = dx & 0x8000
    colours = {0x0C: ax & 0xFF, 0x09: ax >> 8}
    period = stack[(bp - 1) & 0xFFFF]
    for colour, line, rows in groups:
        colour = colours.get(colour, colour)
        set_colour(ega, colour << 8)
        ega.out(0x3CE, 1, BIT_MASK_INDEX)
        counter = stack[(bp + line - 0xFA) & 0xFFFF]
        y = (stack[(bp + line - 0x7D) & 0xFFFF] - 0x3C) & 0xFF
        if y & 0x80 or y > MIRROR_ROWS:
            continue
        count = min(y + len(rows), MIRROR_ROWS) - y
        address = (_word(code, MIRROR_ROW_ADDRESSES + 2 * y) + MIRROR_BUFFER - 1) & 0xFFFF
        for index in range(count):
            counter = (counter - 1) & 0xFF
            if counter == 0:
                counter = period
                continue
            left, right = rows[index]
            if mirror:
                first = (-_word(stack, bp + 2 * left) - 1) & 0xFFFF
                second = (-_word(stack, bp + 2 * right) - 1) & 0xFFFF
            else:
                first = _word(stack, bp + 2 * right)
                second = _word(stack, bp + 2 * left)
            right_mask = code[(bx + first + MIRROR_RIGHT_MASKS) & 0xFFFF]
            right_column = code[(bx + first + MIRROR_COLUMNS) & 0xFFFF]
            left_mask = code[(bx + second + MIRROR_LEFT_MASKS) & 0xFFFF]
            left_column = _word(code, bx + second + MIRROR_COLUMNS) & 0xFF
            span = (right_column - left_column) & 0xFFFF
            di = (address + left_column) & 0xFFFF
            if span:
                ega.out(0x3CF, 1, left_mask)
                _paint(ega, di, left_mask)
                di += 1
                span -= 1
                ega.out(0x3CF, 1, 0xFF)
                for _ in range(span):
                    ega.write(di & 0xFFFF, 0xFF)
                    di += 1
                last = 0xFF
            else:
                last = left_mask
            mask = last & right_mask
            ega.out(0x3CF, 1, mask)
            _paint(ega, di & 0xFFFF, mask)
            address = (address + MIRROR_STRIDE) & 0xFFFF


def show_mirrors(ega, page=0):
    """Entry 70h (3FF9): copy the buffer to the two mirrors, five bytes on the left and five on the right of each
    of the 11 rows (the middle byte of the nine is in both)."""
    for plane in ega.planes:
        for row in range(MIRROR_ROWS):
            source = MIRROR_BUFFER + row * MIRROR_STRIDE
            destination = page + MIRROR_SCREEN + row * ROW_BYTES
            plane[destination:destination + 5] = plane[source:source + 5]
            plane[destination + 35:destination + 40] = plane[source + 4:source + 9]
