from indy500.core.fixed_math import WORD
from indy500.hardware.ega import BIT_MASK, GRAPHICS_ADDRESS, SET_RESET, register
"""The state and the helpers that the entries of the EGA driver share: the variables of the data segment, the masks, the colour."""


PAGE, FIRST_ROW, LAST_ROW, LEFT_TABLE, RIGHT_TABLE = 0x12, 0x24, 0x26, 0x28, 0x2A


PEN_X, PEN_Y, PEN_ADDRESS, PEN_MASK = 0x21C, 0x21E, 0x220, 0x222        # the current point of the pen


ORIGIN, ROW_BYTES = 0x3C0, 40


def cell(row, byte):
    """The offset in a page of a byte of the screen: `row` (a row of pixels from the top) and `byte` (a column of 8 pixels)."""
    return row * ROW_BYTES + byte


LEFT_MASKS = (0xFF, 0x7F, 0x3F, 0x1F, 0x0F, 0x07, 0x03, 0x01)       # at 60F6 in the segment


RIGHT_MASKS = (0x80, 0xC0, 0xE0, 0xF0, 0xF8, 0xFC, 0xFE, 0xFF)      # at 60FE


BIT_MASK_INDEX = BIT_MASK                 # also the AL that some routines write as data after the out


def _mask_register(ega, mask):
    ega.graphics_index, ega.bit_mask = BIT_MASK_INDEX, mask & 0xFF       # out dx,ax with dx = 3CEh: index 8, then the mask


def _paint(ega, address, value=BIT_MASK_INDEX):
    """`or [es:di],al`: read the byte (which loads the latches) and write it back ORed with al."""
    ega.write(address, ega.read(address) | value)


PIXEL_MASKS = (0x80, 0x40, 0x20, 0x10, 0x08, 0x04, 0x02, 0x01)     # at 60EE


def set_colour(ega, ax):
    """Entry 1Fh (67E): the colour is AH, in the set/reset register (index 0 of the controller)."""
    ega.out(GRAPHICS_ADDRESS, 2, register(SET_RESET, ax >> 8 & 0xFF))


# --- the fill styles and the textured fill (entries 3Dh and 46h) -----------------------------------
TEXTURE_OFFSET, TEXTURE_BASE = 0x238, 0x6000     # [238] is added to the row and column; textures are in the


def _word(data, offset):
    offset &= WORD
    return data[offset] | data[(offset + 1) & WORD] << 8


def initialise(ega):
    """The state of the graphics controller that the driver sets at start-up (entry 88h, 0182h):
    the colour comes from the set/reset registers on all planes, writes replace, all planes."""
    ega.enable_set_reset, ega.map_mask, ega.bit_mask = 0xF, 0xF, 0xFF
    ega.function, ega.rotate, ega.write_mode, ega.read_mode, ega.read_map = 0, 0, 0, 0, 0


def _word_at(code, address):
    address &= WORD
    return code[address] | code[(address + 1) & WORD] << 8
