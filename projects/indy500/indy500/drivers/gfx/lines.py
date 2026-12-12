"""Lines: entries 22h (move the pen) and 25h (line to)."""
from .common import BIT_MASK_INDEX, LEFT_MASKS, ORIGIN, PEN_ADDRESS, PEN_MASK, PEN_X, PEN_Y, PIXEL_MASKS, RIGHT_MASKS, ROW_BYTES, _mask_register, _paint
from indy500.core.fixed_math import SIGN, WORD


def move_to(m, y, x):
    """Entry 22h (685): put the pen at row `y`, column `x`."""
    m[PEN_X], m[PEN_Y] = x, y
    m[PEN_ADDRESS] = (y * ROW_BYTES + (x >> 3) + ORIGIN) & WORD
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
    dy, dx = (y - y0) & WORD, (x - x0) & WORD
    step_y = ROW_BYTES
    if dy & SIGN:
        dy, step_y = (-dy) & WORD, -ROW_BYTES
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
                ega.write(position & WORD, BIT_MASK_INDEX)     # rep stosb: no read, the old latches
            else:
                _paint(ega, position & WORD)
        m[PEN_X] = x
        m[PEN_ADDRESS] = masks[-1][0] & WORD
        m.data[PEN_MASK] = PIXEL_MASKS[x & 7]
        return
    left = dx & SIGN
    adx = (-dx) & WORD if left else dx
    if adx == 0:                                             # a column: one write for each row
        _mask_register(ega, mask)
        for _ in range(dy + 1):
            _paint(ega, address & WORD)
            address += step_y
        address -= step_y
        m[PEN_Y] = y
        m[PEN_ADDRESS] = address & WORD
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
    _runs(ega, [(a & WORD, k) for a, k in pixels])
    m[PEN_X], m[PEN_Y] = x, y
    m[PEN_ADDRESS] = address & WORD
    m.data[PEN_MASK] = mask
