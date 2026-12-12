"""Fills: the polygon fill (28h), the fill styles and the textured fill (3Dh, 46h) and the pattern fill (40h, 43h)."""
from .common import FIRST_ROW, LAST_ROW, LEFT_MASKS, LEFT_TABLE, ORIGIN, RIGHT_MASKS, RIGHT_TABLE, ROW_BYTES, TEXTURE_BASE, TEXTURE_OFFSET, _mask_register, _paint, set_colour
from indy500.core.fixed_math import SIGN, WORD


def fill_polygon(ega, m):
    """Entry 28h (A3A): fill the rows FIRST_ROW..LAST_ROW between the two edge tables."""
    rows = (m[LAST_ROW] - m[FIRST_ROW]) & WORD
    if rows & SIGN:
        return
    rows += 1
    first = m[FIRST_ROW]
    left, right = m[LEFT_TABLE] + 2 * first, m[RIGHT_TABLE] + 2 * first
    address = (first * ROW_BYTES + ORIGIN) & WORD
    for _ in range(rows):
        a, b = m[left], m[right]
        left, right = left + 2, right + 2
        if a > b:
            a, b = b, a
        left_mask, right_mask = LEFT_MASKS[a & 7], RIGHT_MASKS[b & 7]
        di = ((address + ((a >> 3) & 0xFF)) & WORD)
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
                ega.fill(di & WORD, count)                       # rep stosb stores al
                di += count
            _mask_register(ega, right_mask)
            _paint(ega, di & WORD)
        address = (address + ROW_BYTES) & WORD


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
        ega.write(destination & WORD, ega.read(source & WORD))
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
    rows = (m[LAST_ROW] - m[FIRST_ROW]) & WORD
    if rows & SIGN:
        return
    rows += 1
    first = m[FIRST_ROW]
    left, right = m[LEFT_TABLE] + 2 * first, m[RIGHT_TABLE] + 2 * first
    base = (first * ROW_BYTES + ORIGIN) & WORD
    pattern = 0x55 ^ (0xFF if first & 1 else 0)
    for _ in range(rows):
        pattern ^= 0xFF
        a, b = m[left], m[right]
        left, right = left + 2, right + 2
        if a > b:
            a, b = b, a
        left_mask, right_mask = LEFT_MASKS[a & 7], RIGHT_MASKS[b & 7]
        di = (base + ((a >> 3) & 0xFF)) & WORD
        count = ((b >> 3) - (a >> 3)) & 0xFF
        source = lambda address: (TEXTURE_BASE + (base & 0xFF) + m[TEXTURE_OFFSET] + address - base) & WORD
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
            _dithered_edge(ega, style, di & WORD, mask, pattern)
        base = (base + ROW_BYTES) & WORD


def fill_pattern(ega, m, pattern_word=0x55AA):
    """Entries 40h and 43h (E6E): fill the rows between the edge tables with the current colour on a pattern of bytes:
    the low byte of AX on the even rows, the high byte on the odd (entry 40h gives 55AAh, a checkerboard): the pixels of the pattern only."""
    rows = (m[LAST_ROW] - m[FIRST_ROW]) & WORD
    if rows & SIGN:
        return
    rows += 1
    first = m[FIRST_ROW]
    left, right = m[LEFT_TABLE] + 2 * first, m[RIGHT_TABLE] + 2 * first
    base = (first * ROW_BYTES + ORIGIN) & WORD
    even, odd = pattern_word & 0xFF, pattern_word >> 8
    for index in range(rows):
        pattern = even if not (first + index) & 1 else odd
        a, b = m[left], m[right]
        left, right = left + 2, right + 2
        if a > b:
            a, b = b, a
        left_mask, right_mask = LEFT_MASKS[a & 7] & pattern, RIGHT_MASKS[b & 7] & pattern
        di = (base + ((a >> 3) & 0xFF)) & WORD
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
                    _paint(ega, di & WORD)
                    di += 1
            _mask_register(ega, right_mask)
            _paint(ega, di & WORD)
        base = (base + ROW_BYTES) & WORD
