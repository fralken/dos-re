"""The EGA graphics driver of the game (the second code segment, entries at 0Dh-7Eh), rebuilt.

The driver paints on the planar memory of `sim/ega.Ega` through the graphics controller, as
the original does: the colour is the set/reset register, the edges of a span use the bit mask, and
the body of a span is filled with `rep stosb`. The state is in the data segment of the game
(a `Memory`): 12h the segment of the page that is drawn on, 24h and 26h the first and last
row of the polygon, 28h and 2Ah the addresses of the tables of the left and the right edge (one
word per row), as the main code fills them. The screen starts 24 rows down (offset 3C0h) and a
row is 40 bytes.
"""
from indy500.sim import palette

PAGE, FIRST_ROW, LAST_ROW, LEFT_TABLE, RIGHT_TABLE = 0x12, 0x24, 0x26, 0x28, 0x2A
PEN_X, PEN_Y, PEN_ADDRESS, PEN_MASK = 0x21C, 0x21E, 0x220, 0x222        # the current point of the pen
ORIGIN, ROW_BYTES = 0x3C0, 40
LEFT_MASKS = (0xFF, 0x7F, 0x3F, 0x1F, 0x0F, 0x07, 0x03, 0x01)       # at 60F6 in the segment
RIGHT_MASKS = (0x80, 0xC0, 0xE0, 0xF0, 0xF8, 0xFC, 0xFE, 0xFF)      # at 60FE
BIT_MASK_INDEX = 8


def _mask_register(ega, mask):
    ega.out(0x3CE, 2, mask << 8 | BIT_MASK_INDEX)                 # out dx,ax with dx = 3CEh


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
                for _ in range(count):
                    ega.write(di & 0xFFFF, BIT_MASK_INDEX)         # rep stosb stores al
                    di += 1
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
