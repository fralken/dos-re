"""The line that rolls down at the end of the replay tape (entry 64h)."""
from .cars import ROW_ADDRESSES
from .fill import _copy_bytes
from indy500.core.fixed_math import WORD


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
    end = (offset + WIPE_BYTES) & WORD
    if end < WIPE_LIMIT:
        ega.out(0x3CE, 2, 0xFF08)
        ega.fill(display_page + end, WIPE_BYTES)
