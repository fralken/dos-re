"""Fills: the polygon fill (28h), the fill styles and the textured fill (3Dh, 46h) and the pattern fill (40h, 43h)."""
from .common import FIRST_ROW, LAST_ROW, LEFT_MASKS, LEFT_TABLE, ORIGIN, RIGHT_MASKS, RIGHT_TABLE, ROW_BYTES, TEXTURE_BASE, TEXTURE_OFFSET, _mask_register, _paint, set_colour
from indy500.core.fixed_math import SIGN, WORD
from indy500.hardware.ega import GRAPHICS_ADDRESS


def _rows(m):
    """The rows FIRST_ROW..LAST_ROW between the two edge tables: for each, (its number, the address of its first byte, the left column,
    the right column); none if LAST_ROW is above FIRST_ROW."""
    if (m[LAST_ROW] - m[FIRST_ROW]) & SIGN:
        return
    first = m[FIRST_ROW]
    left, right = m[LEFT_TABLE] + 2 * first, m[RIGHT_TABLE] + 2 * first
    address = (first * ROW_BYTES + ORIGIN) & WORD
    for index in range(((m[LAST_ROW] - first) & WORD) + 1):
        a, b = m[left + 2 * index], m[right + 2 * index]
        yield first + index, address, min(a, b), max(a, b)
        address = (address + ROW_BYTES) & WORD


def _span(address, left, right):
    """The span of a row from column `left` to `right`: the address of its first byte, how many bytes after it, the masks of the two ends."""
    return (address + ((left >> 3) & 0xFF)) & WORD, ((right >> 3) - (left >> 3)) & 0xFF, LEFT_MASKS[left & 7], RIGHT_MASKS[right & 7]


def fill_polygon(ega, m):
    """Entry 28h (A3A): fill the rows FIRST_ROW..LAST_ROW between the two edge tables."""
    for _, address, left, right in _rows(m):
        at, count, left_mask, right_mask = _span(address, left, right)
        if count == 0:
            _mask_register(ega, right_mask & left_mask)
            _paint(ega, at)
            continue
        _mask_register(ega, left_mask)
        _paint(ega, at)
        if count > 1:
            _mask_register(ega, 0xFF)
            ega.fill((at + 1) & WORD, count - 1)                 # rep stosb stores al
        _mask_register(ega, right_mask)
        _paint(ega, (at + count) & WORD)


STYLE_SKY, STYLE_GREY, STYLE_OTHER = 0x236, 0x234, 0x232    # off-screen part of the planes (A600)


PATTERN = 0x223                                  # the dither of the row: 55h or AAh


STYLE_BASE = 0x230                               # the shift of the crowd textures (timer.TEXTURE_SHIFT), moved by the timer; the bases of the styles follow it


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
    ega.out(GRAPHICS_ADDRESS, 2, style.first)
    _mask_register(ega, mask & pattern)
    _paint(ega, address)
    ega.out(GRAPHICS_ADDRESS, 2, style.second)


def fill_textured(ega, m, style):
    """Entry 46h (F2E): fill the rows between the edge tables with the texture (copied through the latches from the texture page) and
    dithered edges (AAh on the even rows, 55h on the odd)."""
    for row, address, left, right in _rows(m):
        pattern = 0x55 if row & 1 else 0xAA

        def source(at):                                          # the byte of the texture for the screen byte `at`
            return (TEXTURE_BASE + (address & 0xFF) + m[TEXTURE_OFFSET] + at - address) & WORD

        at, count, left_mask, right_mask = _span(address, left, right)
        if count == 0:
            mask = left_mask & right_mask
        else:
            if left_mask != 0xFF:
                _dithered_edge(ega, style, at, left_mask, pattern)
                at += 1
                count -= 1
            if count:
                _mask_register(ega, 0)
                _copy_bytes(ega, source(at), at, count)
                at += count
            mask = right_mask
        if mask == 0xFF:
            _mask_register(ega, 0)
            _copy_bytes(ega, source(at), at, 1)
        else:
            _dithered_edge(ega, style, at & WORD, mask, pattern)


def fill_pattern(ega, m, pattern_word=0x55AA):
    """Entries 40h and 43h (E6E): fill the rows between the edge tables with the current colour on a pattern of bytes:
    the low byte of AX on the even rows, the high byte on the odd (entry 40h gives 55AAh, a checkerboard): the pixels of the pattern only."""
    even, odd = pattern_word & 0xFF, pattern_word >> 8
    for row, address, left, right in _rows(m):
        pattern = odd if row & 1 else even
        at, count, left_mask, right_mask = _span(address, left, right)
        left_mask, right_mask = left_mask & pattern, right_mask & pattern
        if count == 0:
            _mask_register(ega, left_mask & right_mask)
            _paint(ega, at)
            continue
        _mask_register(ega, left_mask)
        _paint(ega, at)
        if count > 1:
            _mask_register(ega, pattern)
            for k in range(1, count):
                _paint(ega, (at + k) & WORD)
        _mask_register(ega, right_mask)
        _paint(ega, (at + count) & WORD)
