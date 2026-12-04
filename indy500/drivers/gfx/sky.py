"""The sky disc (entry 37h): the horizon of a camera that looks about level."""
from .common import _word_at


# --- the sky disc (entry 37h, 0C96-0DD1): the horizon of a camera that looks about level -------------------------------------------------------
SKY_COLOUR, GROUND_COLOUR, SKY_ORIGIN = 0x0B, 0x07, 0x3C0


ROLL_TABLES, ROLL_ROWS, PITCH_ROWS = 0x5BB4, 0x5BEC, 0x5C60       # in the segment of the driver (cs:)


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
