"""The EGA graphics driver of the game (the second code segment, entries at 0Dh-7Eh), rebuilt.

The driver paints on the planar memory of `sim/ega.Ega` through the graphics controller, as
the original does: the colour is the set/reset register, the edges of a span use the bit mask, and
the body of a span is filled with `rep stosb`. The state is in the data segment of the game
(a `Memory`): 12h the segment of the page that is drawn on, 24h and 26h the first and last
row of the polygon, 28h and 2Ah the addresses of the tables of the left and the right edge (one
word per row), as the main code fills them. The screen starts 24 rows down (offset 3C0h) and a
row is 40 bytes.
"""
from indy500.core import palette

PAGE, FIRST_ROW, LAST_ROW, LEFT_TABLE, RIGHT_TABLE = 0x12, 0x24, 0x26, 0x28, 0x2A
PEN_X, PEN_Y, PEN_ADDRESS, PEN_MASK = 0x21C, 0x21E, 0x220, 0x222        # the current point of the pen
ORIGIN, ROW_BYTES = 0x3C0, 40
LEFT_MASKS = (0xFF, 0x7F, 0x3F, 0x1F, 0x0F, 0x07, 0x03, 0x01)       # at 60F6 in the segment
RIGHT_MASKS = (0x80, 0xC0, 0xE0, 0xF0, 0xF8, 0xFC, 0xFE, 0xFF)      # at 60FE
BIT_MASK_INDEX = 8


def _mask_register(ega, mask):
    ega.graphics_index, ega.bit_mask = BIT_MASK_INDEX, mask & 0xFF       # out dx,ax with dx = 3CEh: index 8, then the mask


def _paint(ega, address, value=BIT_MASK_INDEX):
    """`or [es:di],al`: read the byte (which loads the latches) and write it back ORed with al."""
    ega.write(address, ega.read(address) | value)


def fill_polygon(ega, m):
    """Entry 28h (A3A): fill the rows FIRST_ROW..LAST_ROW between the two edge tables."""
    rows = (m[LAST_ROW] - m[FIRST_ROW]) & 0xFFFF
    if rows & 0x8000:
        return
    rows += 1
    first = m[FIRST_ROW]
    left, right = m[LEFT_TABLE] + 2 * first, m[RIGHT_TABLE] + 2 * first
    address = (first * ROW_BYTES + ORIGIN) & 0xFFFF
    for _ in range(rows):
        a, b = m[left], m[right]
        left, right = left + 2, right + 2
        if a > b:
            a, b = b, a
        left_mask, right_mask = LEFT_MASKS[a & 7], RIGHT_MASKS[b & 7]
        di = ((address + ((a >> 3) & 0xFF)) & 0xFFFF)
        count = ((b >> 3) - (a >> 3)) & 0xFF
        if count == 0:
            _mask_register(ega, right_mask & left_mask)
            _paint(ega, di)
        else:
            _mask_register(ega, left_mask)
            _paint(ega, di)
            di += 1
            count -= 1
            if count:
                _mask_register(ega, 0xFF)
                ega.fill(di & 0xFFFF, count)                       # rep stosb stores al
                di += count
            _mask_register(ega, right_mask)
            _paint(ega, di & 0xFFFF)
        address = (address + ROW_BYTES) & 0xFFFF


PIXEL_MASKS = (0x80, 0x40, 0x20, 0x10, 0x08, 0x04, 0x02, 0x01)     # at 60EE


def set_colour(ega, ax):
    """Entry 1Fh (67E): the colour is AH, in the set/reset register (index 0 of the controller)."""
    ega.out(0x3CE, 2, ax & 0xFF00)


def move_to(m, y, x):
    """Entry 22h (685): put the pen at row `y`, column `x`."""
    m[PEN_X], m[PEN_Y] = x, y
    m[PEN_ADDRESS] = (y * ROW_BYTES + (x >> 3) + ORIGIN) & 0xFFFF
    m.data[PEN_MASK] = PIXEL_MASKS[x & 7]


def _runs(ega, pixels):
    """Write a list of (address, mask) the way the line routines do: the pixels that follow each other
    in the same byte are one write."""
    current, accumulated = None, 0
    for address, mask in pixels:
        if address == current:
            accumulated |= mask
            continue
        if current is not None:
            _mask_register(ega, accumulated)
            _paint(ega, current)
        current, accumulated = address, mask
    if current is not None:
        _mask_register(ega, accumulated)
        _paint(ega, current)


def line_to(ega, m, y, x):
    """Entry 25h (6B1): a line from the pen to row `y`, column `x`; the pen ends there."""
    x0, y0 = m[PEN_X], m[PEN_Y]
    dy, dx = (y - y0) & 0xFFFF, (x - x0) & 0xFFFF
    step_y = ROW_BYTES
    if dy & 0x8000:
        dy, step_y = (-dy) & 0xFFFF, -ROW_BYTES
    address, mask = m[PEN_ADDRESS], m.data[PEN_MASK]
    if dy == 0:                                              # a row: partial bytes at the ends
        first, last = x0 >> 3, x >> 3
        if x >= x0:
            masks = [(address + n, 0xFF) for n in range(last - first + 1)]
            masks[0] = (address, LEFT_MASKS[x0 & 7])
            masks[-1] = (address + last - first, RIGHT_MASKS[x & 7] if last != first
                         else RIGHT_MASKS[x & 7] & LEFT_MASKS[x0 & 7])
        else:
            masks = [(address - n, 0xFF) for n in range(first - last + 1)]
            masks[0] = (address, RIGHT_MASKS[x0 & 7])
            masks[-1] = (address - (first - last), LEFT_MASKS[x & 7] if last != first
                         else LEFT_MASKS[x & 7] & RIGHT_MASKS[x0 & 7])
        for number, (position, bits) in enumerate(masks):
            _mask_register(ega, bits)
            if 0 < number < len(masks) - 1:
                ega.write(position & 0xFFFF, BIT_MASK_INDEX)     # rep stosb: no read, the old latches
            else:
                _paint(ega, position & 0xFFFF)
        m[PEN_X] = x
        m[PEN_ADDRESS] = masks[-1][0] & 0xFFFF
        m.data[PEN_MASK] = PIXEL_MASKS[x & 7]
        return
    left = dx & 0x8000
    adx = (-dx) & 0xFFFF if left else dx
    if adx == 0:                                             # a column: one write for each row
        _mask_register(ega, mask)
        for _ in range(dy + 1):
            _paint(ega, address & 0xFFFF)
            address += step_y
        address -= step_y
        m[PEN_Y] = y
        m[PEN_ADDRESS] = address & 0xFFFF
        return
    pixels = [(address, mask)]
    def step_x():
        nonlocal address, mask
        if left:
            if mask == 0x80:
                address -= 1
            mask = ((mask << 1) | (mask >> 7)) & 0xFF
        else:
            if mask == 0x01:
                address += 1
            mask = ((mask >> 1) | (mask << 7)) & 0xFF
    if dy > adx:                                             # steep: a pixel for each row
        error = dy >> 1
        for _ in range(dy):
            address += step_y
            error -= adx
            if error < 0:
                error += dy
                step_x()
            pixels.append((address, mask))
    else:                                                    # flat: a pixel for each column
        error = adx >> 1
        for _ in range(adx):
            step_x()
            error -= dy
            if error < 0:
                address += step_y
                error += adx
            pixels.append((address, mask))
    _runs(ega, [(a & 0xFFFF, k) for a, k in pixels])
    m[PEN_X], m[PEN_Y] = x, y
    m[PEN_ADDRESS] = address & 0xFFFF
    m.data[PEN_MASK] = mask


# --- the fill styles and the textured fill (entries 3Dh and 46h) -----------------------------------
TEXTURE_OFFSET, TEXTURE_BASE = 0x238, 0x6000     # [238] is added to the row and column; textures are in the
STYLE_SKY, STYLE_GREY, STYLE_OTHER = 0x236, 0x234, 0x232    # off-screen part of the planes (A600)
PATTERN = 0x223                                  # the dither of the row: 55h or AAh
STYLE_BASE = 0x230


class Style:
    """The two colours of the dithered edges of a textured fill (kept by the driver in its code)."""
    def __init__(self):
        self.first = self.second = 0


def set_fill_style(ega, m, style, ax):
    """Entry 3Dh (E0C): AH chooses the style: 0, 8 or anything else."""
    ah = ax >> 8
    if ah == 0:
        source, style.first, style.second, colour = STYLE_SKY, 0x0000, 0x0800, 0x0800
    elif ah == 8:
        source, style.first, style.second, colour = STYLE_GREY, 0x0600, 0x0700, 0x0700
    else:
        source, style.first, style.second, colour = STYLE_OTHER, 0x0F00, 0x0800, 0x0800
    m[TEXTURE_OFFSET] = m[source] + m[STYLE_BASE]
    set_colour(ega, colour)


def _copy_bytes(ega, source, destination, count):
    """`rep movsb` from the texture page to the screen with the latches: read, then write."""
    for _ in range(count):
        ega.write(destination & 0xFFFF, ega.read(source & 0xFFFF))
        source += 1
        destination += 1


def _dithered_edge(ega, style, address, mask, pattern):
    """The partial byte at an edge: the second colour on the whole mask, the first on the dither."""
    _mask_register(ega, mask)
    _paint(ega, address)
    ega.out(0x3CE, 2, style.first)
    _mask_register(ega, mask & pattern)
    _paint(ega, address)
    ega.out(0x3CE, 2, style.second)


def fill_textured(ega, m, style):
    """Entry 46h (F2E): fill the rows between the edge tables with the texture and dithered edges."""
    rows = (m[LAST_ROW] - m[FIRST_ROW]) & 0xFFFF
    if rows & 0x8000:
        return
    rows += 1
    first = m[FIRST_ROW]
    left, right = m[LEFT_TABLE] + 2 * first, m[RIGHT_TABLE] + 2 * first
    base = (first * ROW_BYTES + ORIGIN) & 0xFFFF
    pattern = 0x55 ^ (0xFF if first & 1 else 0)
    for _ in range(rows):
        pattern ^= 0xFF
        a, b = m[left], m[right]
        left, right = left + 2, right + 2
        if a > b:
            a, b = b, a
        left_mask, right_mask = LEFT_MASKS[a & 7], RIGHT_MASKS[b & 7]
        di = (base + ((a >> 3) & 0xFF)) & 0xFFFF
        count = ((b >> 3) - (a >> 3)) & 0xFF
        source = lambda address: (TEXTURE_BASE + (base & 0xFF) + m[TEXTURE_OFFSET] + address - base) & 0xFFFF
        if count == 0:
            mask = left_mask & right_mask
        else:
            if left_mask != 0xFF:
                _dithered_edge(ega, style, di, left_mask, pattern)
                di += 1
                count -= 1
            if count:
                _mask_register(ega, 0)
                _copy_bytes(ega, source(di), di, count)
                di += count
            mask = right_mask
        if mask == 0xFF:
            _mask_register(ega, 0)
            _copy_bytes(ega, source(di), di, 1)
        else:
            _dithered_edge(ega, style, di & 0xFFFF, mask, pattern)
        base = (base + ROW_BYTES) & 0xFFFF


# --- the sprites of the far cars (entry 49h, routines 1050 and 1152) ---------------------------------
ROW_ADDRESSES, RIGHT_MASK_TABLE, COLUMN_TABLE, LEFT_MASK_TABLE = 0x4C74, 0x574C, 0x4FCC, 0x538C
MAX_ROW = 0x7C


def _word(data, offset):
    offset &= 0xFFFF
    return data[offset] | data[(offset + 1) & 0xFFFF] << 8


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


# --- the resources the driver keeps in the off-screen planes (start-up code 02A0-0440) ------------------
RESOURCES = ((4, 0x0000, 1080), (9, 0x043A, 2080), (11, 0x0C5A, 2080))      # INDY.2 item, offset, bytes a plane


def load_resources(ega, items):
    """Put the raw pictures where the driver does: each is four planes one after the other, written
    to the same offset of the four planes of the video memory at A600h. `items` maps the number of
    the item of INDY.2 (4: the crowd, three textures of 9 rows; 9: a dashboard; 11: the band of the
    TV view) to its bytes."""
    for number, offset, size in RESOURCES:
        for plane in range(4):
            ega.planes[plane][TEXTURE_BASE + offset:TEXTURE_BASE + offset + size] = \
                items[number][plane * size:(plane + 1) * size]


def initialise(ega):
    """The state of the graphics controller that the driver sets at start-up (entry 88h, 0182h):
    the colour comes from the set/reset registers on all planes, writes replace, all planes."""
    ega.enable_set_reset, ega.map_mask, ega.bit_mask = 0xF, 0xF, 0xFF
    ega.function, ega.rotate, ega.write_mode, ega.read_mode, ega.read_map = 0, 0, 0, 0, 0


def fill_pattern(ega, m, pattern_word=0x55AA):
    """Entries 40h and 43h (E6E): fill the rows between the edge tables with the current colour on a pattern of bytes:
    the low byte of AX on the even rows, the high byte on the odd (entry 40h gives 55AAh, a checkerboard): the pixels of the pattern only."""
    rows = (m[LAST_ROW] - m[FIRST_ROW]) & 0xFFFF
    if rows & 0x8000:
        return
    rows += 1
    first = m[FIRST_ROW]
    left, right = m[LEFT_TABLE] + 2 * first, m[RIGHT_TABLE] + 2 * first
    base = (first * ROW_BYTES + ORIGIN) & 0xFFFF
    even, odd = pattern_word & 0xFF, pattern_word >> 8
    for index in range(rows):
        pattern = even if not (first + index) & 1 else odd
        a, b = m[left], m[right]
        left, right = left + 2, right + 2
        if a > b:
            a, b = b, a
        left_mask, right_mask = LEFT_MASKS[a & 7] & pattern, RIGHT_MASKS[b & 7] & pattern
        di = (base + ((a >> 3) & 0xFF)) & 0xFFFF
        count = ((b >> 3) - (a >> 3)) & 0xFF
        if count == 0:
            _mask_register(ega, left_mask & right_mask)
            _paint(ega, di)
        else:
            _mask_register(ega, left_mask)
            _paint(ega, di)
            di += 1
            count -= 1
            if count:
                _mask_register(ega, pattern)
                for _ in range(count):
                    _paint(ega, di & 0xFFFF)
                    di += 1
            _mask_register(ega, right_mask)
            _paint(ega, di & 0xFFFF)
        base = (base + ROW_BYTES) & 0xFFFF


# --- the dashboard and the hood (entries 52h, 55h and 4Fh) ---------------------------------------------------
DASHBOARD_OFFSET, TV_BAND_OFFSET = 0x043A, 0x0C5A         # where load_resources puts items 9 and 11
SCREEN_COPY, SCREEN_COPY_BYTES = 0x1720, 0x820            # the last 52 rows of the page
HOOD = ((0x73, 0x00), (0x65, 0x4E), (0x5D, 0x91), (0x5D, 0xAF), (0x65, 0xF1), (0x73, 0x13F))     # (row, column)


def blit_picture(ega, offset, page=0):
    """Entries 52h (the dashboard) and 55h (the band of the TV view): copy a picture of the off-screen
    planes to the last 52 rows of the page."""
    for plane in ega.planes:
        source = TEXTURE_BASE + offset
        plane[page + SCREEN_COPY:page + SCREEN_COPY + SCREEN_COPY_BYTES] = plane[source:source + SCREEN_COPY_BYTES]


def draw_hood(ega, m):
    """The white line of the bonnet that entry 4Fh draws at the end of the cockpit view (14A2-14DB)."""
    set_colour(ega, 0x0F00)
    move_to(m, *HOOD[0])
    for row, column in HOOD[1:]:
        line_to(ega, m, row, column)


# --- the tyres and the upper edge of the dashboard (entry 4Fh, 140C-1499, and the blitter 427C) --------------
VIEW_BOTTOM = 0x1720                 # offset of row 148: what 427C does not draw on
BUMP_LEFT, BUMP_RIGHT = 0x1A, 0x1B   # the sprites of a tyre that is hit (and 1Ch, 1Dh the frame after)
FASCIA_FIRST = 30                    # sprites 30-32 are INDY.2 items 5-7 (red, blue, yellow)


def load_sprites(data):
    """The sprites that the driver compiles at start-up (0380-0525), from the bytes of INDY.2: 0-29 are the
    bitmaps of item 12 (tyres, a pair for each turn of the wheels, and the hit ones), 30-32 the items 5-7."""
    from indy500.core import archive, bitmap
    sprites = bitmap.split(archive.item(data, 12))
    sprites += [bitmap.decode(archive.item(data, number)) for number in (5, 6, 7)]
    return sprites


def _packed(sprite):
    """The sprite as bytes: for each row, a list of (byte column, mask, data of the four planes); kept on the sprite."""
    if hasattr(sprite, "packed"):
        return sprite.packed
    rows = []
    for pixels in sprite.pixels:
        cells = []
        for column in range((len(pixels) + 7) >> 3):
            mask, data = 0, [0, 0, 0, 0]
            for x in range(column * 8, min(column * 8 + 8, len(pixels))):
                value, bit = pixels[x], 0x80 >> (x & 7)
                if value != sprite.number:
                    mask |= bit
                    for plane in range(4):
                        if value >> plane & 1:
                            data[plane] |= bit
            if mask:
                cells.append((column, mask, data))
        rows.append(cells)
    sprite.packed = rows
    return rows


def blit_sprite(ega, sprite, column, row, page=0):
    """427C: draw a sprite with its transparent colour at the byte column column // 8 and the page row `row`;
    the rows from 148 down are not drawn."""
    first = column >> 3
    for y, cells in enumerate(_packed(sprite)):
        offset = ((row + y) * ROW_BYTES) & 0xFFFF
        if offset >= VIEW_BOTTOM:
            break
        for cell, mask, data in cells:
            if first + cell < ROW_BYTES:
                address = page + offset + first + cell
                for plane in range(4):
                    ega.planes[plane][address] = ega.planes[plane][address] & ~mask & 0xFF | data[plane]


def draw_tyres(ega, m, sprites, state, fascia=0, page=0):
    """Entry 4Fh (140C): the two tyres and the upper edge of the dashboard. The turn of the steering
    (9598) chooses the pair of sprites, the weight on each front wheel (959A, 959B) the row, and a hit
    tyre (bits 4 and 8 of 9853) shows the sprites 1Ah/1Bh the first frame and 1Ch/1Dh after.
    `state` keeps the two words the driver remembers (739A, 739C)."""
    turn = ((m[0x9598] + 0x80) >> 8) & 0xFF
    turn = turn - 256 if turn & 0x80 else turn
    index = 0x0C - (turn & ~1)
    rows = (m.data[0x959A] + 0x76) & 0xFF, (m.data[0x959B] + 0x76) & 0xFF
    flags = m.data[0x9853]
    for side, (column, hit_flag, remembered, first, second) in enumerate(
            ((0, 4, "left", 0x1A, 0x1C), (0x108, 8, "right", 0x1B, 0x1D))):
        number, row = index + side, rows[side]
        if flags & hit_flag:
            if not state.get(remembered):
                state[remembered] = number = first
                row += 1
            else:
                number, row = second, row + 10
        else:
            state[remembered] = 0
        if 0 <= number < len(sprites):
            blit_sprite(ega, sprites[number], column, row, page)
    blit_sprite(ega, sprites[FASCIA_FIRST + fascia], 0x40, 0x84, page)


VIEW_VARIABLES = {0x18: 0x7C, 0x1A: 0x3E, 0x1C: 0x7B, 0x1E: 0x140, 0x20: 0xA0, 0x22: 0x13F,
                  0x28: 0x2C, 0x2A: 0x124, 0x12: 0xA200, 0x14: 0xA000, 0x16: 0xA200,
                  0x230: 0, 0x232: 0, 0x234: 0x168, 0x236: 0x2D0}
TEXTURE_STEP, TEXTURE_PERIOD = 13, 0x3F


COUNTERS = {0x226: 3, 0x22E: 6, 0x13E8: 0x180}      # the counters of the colour cycle (C16 and the timer handler 110F)
CYCLES = {2: (1, 2, 3), 1: (3, 1, 2), 3: (2, 3, 1)}   # [226] after a step: the colours of the registers 1, 2, 3 (0C29-0C52)


def initialise_memory(m):
    """The variables that the driver sets in the data segment at start-up (0189-01E9): the size of the
    view (320 columns, 124 rows, the centre and the factors of the projection), the edge tables and
    the offsets of the textures; and the video mode 0Dh. A second call leaves the counters alone."""
    first = m.data[0x264] != 0x0D
    for address, value in VIEW_VARIABLES.items():
        if first or address not in (0x230, 0x232):
            m[address] = value
    if first:
        for address, value in COUNTERS.items():
            m[address] = value
    m.data[0x264] = 0x0D


def colour_cycle_step(m):
    """Entry 34h (C16): the colours 1-3 (the tread of the tyres and the stands) turn one step through the three
    permutations; every sixth step the textures of the crowd move by 13 bytes, modulo 64."""
    m[0x226] = (m[0x226] - 1) & 0xFFFF
    if m[0x226] == 0:
        m[0x226] = 3
    else:
        m[0x226] = 1 if m[0x226] == 1 else 2
        # 0C1D: a second decrement; zero gives state 2 (226 = 1), otherwise state 1 (226 = 2)
    m[0x22E] = (m[0x22E] - 1) & 0xFFFF
    if not 0 < m[0x22E] < 0x8000:
        m[0x22E] = 6
        m[0x230] = (m[0x230] + TEXTURE_STEP) & TEXTURE_PERIOD


def timer_tick(m):
    """One tick of the timer handler (110F-114A) for the wheels: the speed of the wheel (96FEh, at most the
    speed of the car unless it is going backwards, bit 2 of 986Dh) is taken from a counter and when it runs out
    (384 units) the colours turn a step, two for a wheel that turns the other way."""
    wheel = m[0x96FE]
    negative = bool(wheel & 0x8000)
    speed = (-wheel & 0xFFFF) if negative else wheel
    if not m.data[0x986D] & 2 and speed > m[0x9602]:
        speed = m[0x9602]
    counter = (m[0x13E8] - 0x10000 if m[0x13E8] & 0x8000 else m[0x13E8]) - speed
    if counter > 0:
        m[0x13E8] = counter & 0xFFFF
        return 0
    counter += 0x180
    m[0x13E8] = 0x180 if counter < 0 else counter
    calls = 2 if negative else 1
    for _ in range(calls):
        colour_cycle_step(m)
    return calls


def cycle_colours(m):
    """The colours of the registers 1-3 after the steps so far (the state is [226])."""
    return CYCLES.get(m[0x226], (1, 2, 3))


# --- the end of the replay tape: the line that rolls down (entry 64h, 3E91) ---------------------------------------
HIDDEN_PAGE, WIPE_BYTES, WIPE_LIMIT = 0x2000, 0x50, 0x1720


def wipe_line(ega, row, code, source_page=HIDDEN_PAGE, display_page=0):
    """Entry 64h: two scan lines of the row `row` (a word of the table at 4C74) copied with the latches from the hidden page to the displayed one, and
    the two lines below them filled with colour 15 (the white line) unless that would be in the last 52 rows."""
    offset = code[ROW_ADDRESSES + 2 * row] | code[ROW_ADDRESSES + 2 * row + 1] << 8
    ega.out(0x3CE, 2, 0x0105)
    _copy_bytes(ega, source_page + offset, display_page + offset, WIPE_BYTES)
    ega.out(0x3CE, 2, 0x0F00)
    ega.out(0x3CE, 2, 0x0005)
    end = (offset + WIPE_BYTES) & 0xFFFF
    if end < WIPE_LIMIT:
        ega.out(0x3CE, 2, 0xFF08)
        ega.fill(display_page + end, WIPE_BYTES)


# --- the sky disc (entry 37h, 0C96-0DD1): the horizon of a camera that looks about level -------------------------------------------------------
SKY_COLOUR, GROUND_COLOUR, SKY_ORIGIN = 0x0B, 0x07, 0x3C0
ROLL_TABLES, ROLL_ROWS, PITCH_ROWS = 0x5BB4, 0x5BEC, 0x5C60       # in the segment of the driver (cs:)


def _word_at(code, address):
    address &= 0xFFFF
    return code[address] | code[(address + 1) & 0xFFFF] << 8


def sky_disc(ega, m, code, pitch, roll, page=0):
    """Entry 37h: the viewport is filled with the sky above the horizon and the ground below it. `pitch` and `roll` are the camera's angles in 64ths
    (+1Fh, arithmetic shift): the table at 5C60 gives the row of the horizon, the tables at 5BB4 and 5BEC the rows where it is tilted and what to
    draw on them: runs of whole bytes, one byte with a mask, and runs that are left as they were or copied from the latches. A roll to the right
    (positive) draws the ground, a roll to the left the sky, with the latches."""
    pitch, roll = pitch & 0xFFFF, roll & 0xFFFF
    di = SKY_ORIGIN

    def colour(value):
        ega.out(0x3CE, 2, value << 8)

    def mask(value):
        ega.out(0x3CE, 1, 8)
        ega.out(0x3CF, 1, value & 0xFF)

    def words(count):
        nonlocal di
        count = (count & 0xFFFF) * 2
        ega.fill(page + di, count)
        di = (di + count) & 0xFFFF

    def bytes_(count):
        nonlocal di
        ega.fill(page + di, count & 0xFF)
        di = (di + (count & 0xFF)) & 0xFFFF

    def one():
        nonlocal di
        ega.write(page + di, 0)
        di = (di + 1) & 0xFFFF

    def rows_below_the_horizon(table_roll):
        index = (table_roll * 2) & 0xFFFF
        return _word_at(code, ROLL_TABLES + index), _word_at(code, ROLL_ROWS + index)

    colour(SKY_COLOUR)
    negative = bool(roll & 0x8000)
    if not negative:
        si, bp = rows_below_the_horizon(roll)
    else:
        si, bp = rows_below_the_horizon((-roll) & 0xFFFF)
    horizon = _word_at(code, PITCH_ROWS + ((pitch * 2) & 0xFFFF))
    below = (m[0x18] - horizon - bp) & 0xFFFF
    above = ((horizon - bp) * 20) & 0xFFFF
    ega.out(0x3CE, 2, 0xFF08)
    words(above)
    colour(GROUND_COLOUR)
    if not negative:
        ega.out(0x3CE, 1, 8)
        if bp:
            for _ in range(bp):
                ega.read(page + di - 1)
                count = code[si & 0xFFFF]; si += 1
                mask(0xFF)
                bytes_(count)
                mask(code[si & 0xFFFF]); si += 2
                one()
                count = code[si & 0xFFFF]; si += 1
                mask(0)
                bytes_(count)
            si -= 1
            for _ in range(bp):
                count = code[si & 0xFFFF]; si -= 1
                mask(0xFF)
                bytes_(count)
                mask(code[si & 0xFFFF]); si -= 2
                one()
                count = code[si & 0xFFFF]; si -= 1
                mask(0)
                bytes_(count)
            mask(0xFF)
    else:
        ega.write(page + di, 0)                      # a byte of the ground, to load the latches with it
        ega.read(page + di)
        colour(SKY_COLOUR)
        ega.out(0x3CE, 2, 0x0008)
        for _ in range(bp):
            count = code[(si + 3) & 0xFFFF]
            mask(0xFF)
            bytes_(count)
            mask(code[(si + 2) & 0xFFFF])
            one()
            count = code[si & 0xFFFF]; si += 4
            mask(0)
            bytes_(count)
        si -= 1
        for _ in range(bp):
            count = code[(si - 3) & 0xFFFF]
            mask(0xFF)
            bytes_(count)
            mask(code[(si - 2) & 0xFFFF])
            one()
            count = code[si & 0xFFFF]; si -= 4
            mask(0)
            bytes_(count)
    words((below * 20) & 0xFFFF)
