"""The sky disc (entry 37h): the horizon of a camera that looks about level."""
from .common import _word_at
from indy500.core.fixed_math import SIGN, WORD
from indy500.hardware.ega import BIT_MASK, GRAPHICS_ADDRESS, GRAPHICS_DATA, SET_RESET, register


# --- the sky disc (entry 37h, 0C96-0DD1): the horizon of a camera that looks about level -------------------------------------------------------
SKY_COLOUR, GROUND_COLOUR, SKY_ORIGIN = 0x0B, 0x07, 0x3C0


ROLL_TABLES, ROLL_ROWS, PITCH_ROWS = 0x5BB4, 0x5BEC, 0x5C60       # in the segment of the driver (cs:)
VIEW_ROWS = 0x18                  # in the data segment: the rows of the viewport (124; the sky, the tilted rows twice and the ground add up to it)


def sky_disc(ega, m, code, pitch, roll, page=0):
    """Entry 37h: the viewport is filled with the sky above the horizon and the ground below it. `pitch` and `roll` are the camera's angles in 64ths
    (+1Fh, arithmetic shift): the table at 5C60 gives the row of the horizon, the tables at 5BB4 and 5BEC the rows where it is tilted and what to
    draw on them: runs of whole bytes, one byte with a mask, and runs that are left as they were or copied from the latches. A roll to the right
    (positive) draws the ground, a roll to the left the sky, with the latches."""
    pitch, roll = pitch & WORD, roll & WORD
    address = SKY_ORIGIN

    def colour(value):
        ega.out(GRAPHICS_ADDRESS, 2, register(SET_RESET, value))            # set/reset: the colour of the bytes written

    def mask(value):
        ega.out(GRAPHICS_ADDRESS, 1, BIT_MASK)
        ega.out(GRAPHICS_DATA, 1, value & 0xFF)

    def fill(count):
        nonlocal address
        ega.fill(page + address, count)
        address = (address + count) & WORD

    def row(whole, edge, kept):
        """A tilted row: `whole` bytes of the colour, a byte of it under the mask `edge`, `kept` bytes as they were (or from the latches)."""
        nonlocal address
        mask(0xFF)
        fill(whole)
        mask(edge)
        ega.write(page + address, 0)
        address = (address + 1) & WORD
        mask(0)
        fill(kept)

    colour(SKY_COLOUR)
    turned_left = bool(roll & SIGN)
    index = ((-roll if turned_left else roll) * 2) & WORD
    first_record, tilted = _word_at(code, ROLL_TABLES + index), _word_at(code, ROLL_ROWS + index)
    # a record of four bytes for each tilted row: whole, edge, mirrored edge, kept; the second half of the rows reads them backwards, and one of
    # the halves reads them mirrored (kept, mirrored edge, whole)
    records = [[code[(first_record + 4 * k + j) & WORD] for j in range(4)] for k in range(tilted)]
    plain = [(whole, edge, kept) for whole, edge, _, kept in records]
    mirrored = [(kept, edge, whole) for whole, _, edge, kept in records]
    horizon = _word_at(code, PITCH_ROWS + ((pitch * 2) & WORD))
    rows_below = (m[VIEW_ROWS] - horizon - tilted) & WORD
    ega.out(GRAPHICS_ADDRESS, 2, register(BIT_MASK, 0xFF))                  # bit mask FFh
    fill((((horizon - tilted) * 20) & WORD) * 2)     # the sky above the tilted rows (20 words a row)
    colour(GROUND_COLOUR)
    if not turned_left:                              # the ground, over the sky in the latches
        ega.out(GRAPHICS_ADDRESS, 1, BIT_MASK)
        if tilted:
            for each in plain:
                ega.read(page + address - 1)         # the latches take the byte before
                row(*each)
            for each in reversed(mirrored):
                row(*each)
            mask(0xFF)
    else:                                            # the sky, over the ground in the latches
        ega.write(page + address, 0)                 # a byte of the ground, to load the latches with it
        ega.read(page + address)
        colour(SKY_COLOUR)
        ega.out(GRAPHICS_ADDRESS, 2, register(BIT_MASK, 0))                # bit mask 0
        for each in mirrored:
            row(*each)
        for each in reversed(plain):
            row(*each)
    fill(((rows_below * 20) & WORD) * 2)            # the ground below
