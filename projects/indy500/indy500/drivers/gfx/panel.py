"""The pictures and the indicators of the setting views of the status bar: driver entries 5Bh (AX = 0 to 8) and 5Eh (AX = 0 to 4).

At start-up the driver converts some items of INDY.2 into the off-screen planes (the pointers `cs:4BF0`-`cs:4BFE`); the entries copy them to the page with the
latches and draw over them with single bytes and with the pen. `page` is the offset of the page to draw on (0 for A000). `tests/test_setup_bar.py` compares
what the game's own code draws through these entries with the rebuild."""
from .common import ROW_BYTES, TEXTURE_BASE, cell, set_colour
from .lines import line_to, move_to
from indy500.core.fixed_math import SIGN, WORD
from indy500.hardware.ega import BIT_MASK, GRAPHICS_ADDRESS, GRAPHICS_MODE, register

# the pieces in the off-screen planes: name -> (item of INDY.2, offset, columns of 8 pixels, rows, recoloured at start-up)
PIECES = {
    "positions": (21, 0x1D4C, 11, 23, True),         # 4BF0
    "little_car": (20, 0x20FE, 5, 6, True),          # 4BF2
    "side_car": (18, 0x1F81, 16, 23, True),          # 4BF4
    "left_tyres": (17, 0x1F11, 6, 17, True),         # 4BF6
    "pit": (15, 0x147A, 23, 96, True),               # 4BF8
    "front_car": (16, 0x1EA1, 6, 17, True),          # 4BFA
    "shock": (19, 0x1E56, 3, 21, False),             # 4BFC
    "board": (14, 0x2121, 27, 23, False),            # 4BFE
}
CAR_COLOUR = 9                                       # what the colours 12 and 13 of the cars become at start-up (cs:4C4A, 4C4B): the blue car
BODY, TRIM = 12, 13                                  # the two colours of a car picture that stand for the livery
LITTLE_CAR_ROWS = {0: cell(0, 24), 1: cell(8, 24), 2: cell(16, 24)}      # where the three cars of the standings go
LITTLE_CAR_ELSEWHERE = cell(16, 14)
FRONT_WING_LOW, FRONT_WING_STEP, REAR_WING_LOW, REAR_WING_STEP = 7672, 383, 12280, 795   # the settings at the top of the scales, and a row of them
SHOCK_LOW = 2047
PARTIAL_BYTES = (0, 0x06 << 8, 0x07 << 8 | 0x80, 0x07 << 8 | 0xE0, 0x07 << 8 | 0xF8)   # cs:4BE6: the end of the pit board's bar


def load_pieces(ega, bitmaps, car_colour=CAR_COLOUR):
    """The start-up conversion (2EFB) of the pieces; `bitmaps` maps an item number to its decoded bitmap. The running game shows the car of the pit board in the
    colour of the team chosen (seen in Spice86 with the yellow and the red car), so the pieces are converted again with `car_colour` (red 12, blue 9, yellow 14)."""
    for item, offset, columns, rows, recoloured in PIECES.values():
        picture = bitmaps[item]
        for y in range(rows):
            for column in range(columns):
                bits = [0, 0, 0, 0]
                for x in range(8 * column, min(8 * column + 8, picture.width)):
                    value = picture.pixels[y][x]
                    if recoloured and value in (BODY, TRIM):
                        value = car_colour
                    for plane in range(4):
                        if value >> plane & 1:
                            bits[plane] |= 0x80 >> (x & 7)
                for plane in range(4):
                    ega.planes[plane][TEXTURE_BASE + offset + y * columns + column] = bits[plane]


def copy(ega, name, destination, page):
    """2ED0: the piece `name` to `destination` of the page, by the latches."""
    _, offset, columns, rows, _ = PIECES[name]
    source = TEXTURE_BASE + offset
    for row in range(rows):
        start = page + destination + row * ROW_BYTES
        for plane in ega.planes:
            plane[start:start + columns] = plane[source:source + columns]
        source += columns


def _put(ega, address, mask):
    """`out` the mask, `cmp al,[es:di]` (the latches), `mov [es:di],al`."""
    ega.graphics_index, ega.bit_mask = BIT_MASK, mask & 0xFF
    address &= WORD
    ega.read(address)
    ega.write(address, mask & 0xFF)


def _column(ega, address, step, mask, count):
    """`count` bytes of the same mask, `step` bytes apart; return the address after them."""
    for _ in range(count):
        _put(ega, address, mask)
        address += step
    return address


def positions(ega, page=0):                                  # AX = 0
    copy(ega, "positions", cell(0, 13), page)


def little_car(ega, bitmap, row, body, trim, page=0):        # AX = 1
    """The car of a line of the standings (item 20, `bitmap`), painted from the picture with the colours of the car."""
    address = page + LITTLE_CAR_ROWS.get(row, LITTLE_CAR_ELSEWHERE)
    ega.out(GRAPHICS_ADDRESS, 2, register(GRAPHICS_MODE, 2))
    ega.graphics_index = BIT_MASK
    columns = (bitmap.width + 7) // 8
    for y in range(bitmap.height):
        for column in range(columns):
            for bit in range(8):
                x = 8 * column + bit
                value = bitmap.pixels[y][x] if x < bitmap.width else 0
                value = body if value == BODY else value      # one replacement after the other, as the driver: a body of
                value = trim if value == TRIM else value      # colour 13 becomes the trim colour too
                ega.bit_mask = 0x80 >> bit
                ega.read(address & WORD)
                ega.write(address & WORD, value)
            address += 1
        address += ROW_BYTES - columns
    ega.out(GRAPHICS_ADDRESS, 2, register(GRAPHICS_MODE, 0))
    ega.out(GRAPHICS_ADDRESS, 2, register(BIT_MASK, 0xFF))


def side_car(ega, page=0):                                   # AX = 2
    copy(ega, "side_car", cell(0, 19), page)


def front_tyres(ega, side, second, first, rows_first, rows_second, page=0):   # AX = 3: the car from the front and two bars
    """`first` is the compound of the bar on the left (the DX of the entry, `rows_first` its BP), `second` that of the bar on the right (CX, SI)."""
    copy(ega, "front_car", cell(4, 19) if side else cell(4, 13), page)
    _bars(ega, page + (cell(20, 19) if side else cell(20, 13)), first, second, rows_first, rows_second)


def _bar(ega, address, rows):
    """A bar three bytes tall and one byte wide with rounded ends: the cap, `rows` bytes upwards and the other cap."""
    _put(ega, address, 0x7E)
    address = _column(ega, address - ROW_BYTES, -ROW_BYTES, 0xFF, rows)
    _put(ega, address, 0x7E)


def _bars(ega, address, left, right, rows_left, rows_right):  # 317A
    """The two bars of a pair of tyres: colour grey for compound 0, dark grey for 1, none for any other."""
    for number, (compound, rows) in enumerate(((left, rows_left), (right, rows_right))):
        if compound in (0, 1):
            set_colour(ega, (7 if compound == 0 else 8) << 8)
            _bar(ega, address + 5 * number, rows)
    ega.graphics_index, ega.bit_mask = BIT_MASK, 0xFF


def rear_tyres(ega, side, left, right, rows_left, rows_right, page=0):    # AX = 4: the car from behind and two tyres
    """320E: the two tyres of an end of the car, each a block as tall as its wear: grey or dark grey solid for compound 0 or 1, dotted else."""
    copy(ega, "left_tyres", cell(4, 19) if side else cell(4, 13), page)
    base = page + (cell(20, 19) if side else cell(20, 13))
    if left in (0, 1):
        set_colour(ega, (7 if left == 0 else 8) << 8)
        _put(ega, base, 0x7F)
        end = _column(ega, base - ROW_BYTES, -ROW_BYTES, 0xFF, rows_left)
        _put(ega, end, 0x7F)
        _put(ega, base + 1, 0xC0)
        end = _column(ega, base + 1 - ROW_BYTES, -ROW_BYTES, 0xE0, rows_left)
        _put(ega, end, 0xC0)
    else:
        _dotted(ega, base, rows_left, (0x7F, 0xAA, 0xD5), (0xC0, 0xA0, 0x60))
    base += 5
    if right in (0, 1):
        set_colour(ega, (7 if right == 0 else 8) << 8)
        _put(ega, base, 0xFE)
        end = _column(ega, base - ROW_BYTES, -ROW_BYTES, 0xFF, rows_right)
        _put(ega, end, 0xFE)
        _put(ega, base - 1, 0x03)
        end = _column(ega, base - 1 - ROW_BYTES, -ROW_BYTES, 0x07, rows_right)
        _put(ega, end, 0x03)
    else:
        _dotted(ega, base, rows_right, (0xFE, 0xAB, 0x55), (0x03, 0x06, 0x05), -1)
    ega.graphics_index, ega.bit_mask = BIT_MASK, 0xFF


def _dotted(ega, base, rows, inner, edge, side=1):
    """The dotted tyre of 3249 / 336A: every other row in two phases, with the caps; `inner` are the masks of the main byte (cap, even rows, odd rows),
    `edge` those of the byte beside it (`side` +1 to the right, -1 to the left)."""
    set_colour(ega, 8 << 8)

    def every_other(address, mask, left):
        while True:
            _put(ega, address, mask)
            address -= 2 * ROW_BYTES
            left -= 2
            if left <= 0:
                return address, left

    cap, even, odd = inner
    _put(ega, base, cap)
    every_other(base - ROW_BYTES, even, rows)
    address, left = every_other(base - 2 * ROW_BYTES, odd, rows - 1)
    _put(ega, address + (ROW_BYTES if left else 0), cap)
    cap, even, odd = edge
    beside = base + side
    _put(ega, beside, cap)
    every_other(beside - ROW_BYTES, even, rows)
    address, left = every_other(beside - 2 * ROW_BYTES, odd, rows - 1)
    _put(ega, address + (ROW_BYTES if left else 0), cap)


def compounds_key(ega, page=0):                              # AX = 5
    """The three little squares of the legend of the compounds: grey, dark grey, dotted dark grey."""
    for address, colour, mask in ((cell(0, 37), 7, 0xFF), (cell(8, 37), 8, 0xFF), (cell(16, 37), 8, 0xAA)):
        set_colour(ega, colour << 8)
        ega.graphics_index = BIT_MASK
        ega.latch = [0, 0, 0, 0]                              # the latches of a black byte off the screen (cs:7394)
        for row in range(7):
            ega.bit_mask = mask
            mask = (mask >> 1 | mask << 7) & 0xFF
            for column in range(3):
                ega.write((page + address + row * ROW_BYTES + column) & WORD, 0)
        set_colour(ega, 0)
        ega.bit_mask = 0xFF


def board(ega, page=0):                                     # AX = 8
    copy(ega, "board", cell(0, 13), page)


def shock(ega, page=0):                                      # AX = 6
    copy(ega, "shock", cell(1, 36), page)


# AX = 7, the pit board: the picture, a frame round the part chosen, the fuel bar and the marks of the tyres
FRAMES = {23: (74, 88, 47, 60), 24: (96, 109, 19, 36), 25: (93, 109, 71, 89), 26: (55, 71, 71, 89),     # by view: x0, x1, y0, y1
          27: (55, 67, 19, 36)}


def pit_board(ega, m, view, front, rear, fuel, page=0):
    """`front` and `rear` are the CX and DX of the entry (a byte of rows for each of four tyres), `fuel` its BP."""
    copy(ega, "pit", cell(30, 3), page)
    set_colour(ega, 0x0F00)
    if view in FRAMES:
        x0, x1, y0, y1 = FRAMES[view]
        move_to(m, y0, x0)
        for y, x in ((y0, x1), (y1, x1), (y1, x0), (y0, x0)):
            line_to(ega, m, y, x)
    _wear(ega, front, rear, page)
    _fuel(ega, fuel, page)


def _wear(ega, first, second, page):                          # 30EA
    set_colour(ega, 8 << 8)
    high, low = first >> 8 & 0xFF, first & 0xFF
    for row in range(high):
        _put(ega, page + cell(46 + row, 7), 0x3F)
    for row in range(low):
        _put(ega, page + cell(46 + row, 12), 0x1F)
        _put(ega, page + cell(46 + row, 13), 0x80)
    high, low = second >> 8 & 0xFF, second & 0xFF
    for row in range(high):
        _put(ega, page + cell(98 + row, 7), 0x3F)
        _put(ega, page + cell(98 + row, 8), 0xE0)
    for row in range(low):
        _put(ega, page + cell(98 + row, 12), 0xFF)
        _put(ega, page + cell(98 + row, 13), 0x80)


def _fuel(ega, value, page):                                  # 3044
    set_colour(ega, 0x0E00)
    whole, rest = divmod(((value + 16) & WORD) >> 5, 5)          # gallons (32 units each), rounded
    address = page + cell(81, 9)
    for _ in range(whole):
        _put(ega, address, 0x07)
        _put(ega, address + 1, 0xFC)
        address -= ROW_BYTES
    if rest:
        word = PARTIAL_BYTES[rest]
        _put(ega, address, word >> 8)
        _put(ega, address + 1, word & 0xFF)


# --- entry 5Eh: the indicators --------------------------------------------------------------------------------------
def _quotient(value, base, step):
    return ((value - base) & WORD) // step


def _pointer(ega, address, mask):
    """A byte read for the latches and written (`cmp al,[es:di]; mov [es:di],al`): the data does not matter, the mask is the one set."""
    address &= WORD
    ega.bit_mask = mask
    ega.read(address)
    ega.write(address, 0x08)


def wing(ega, which, value, other, page=0):                   # 5Eh, AX = 0 and 1
    """The pointer on the scale of the front wing (`which` 0, a row for each 383 above 7672) or of the rear one (1, 795 above 12280); grey if `other`."""
    if which == 0:
        address = page + cell(2 + _quotient(value, FRONT_WING_LOW, FRONT_WING_STEP), 19)
        head, middle = 0x1E, 0x1F
    else:
        address = page + cell(2 + _quotient(value, REAR_WING_LOW, REAR_WING_STEP), 34)
        head, middle = 0x78, 0xF8
    set_colour(ega, (7 if other else 0xF) << 8)
    ega.graphics_index = BIT_MASK
    _pointer(ega, address, head)
    _pointer(ega, address + 2 * ROW_BYTES, head)
    _pointer(ega, address + ROW_BYTES, middle)
    if which == 0:
        stop, top = address - 1, page + cell(1, 18)
    else:
        stop, top = address + 1, page + cell(1, 35)
    for target in range(top, stop, ROW_BYTES):                # the line from the top of the scale down to the pointer
        _pointer(ega, target, 0x38)
    _pointer(ega, stop, 0xFE)
    _pointer(ega, stop + ROW_BYTES, 0x7C)
    _pointer(ega, stop + 2 * ROW_BYTES, 0x38)
    _pointer(ega, stop + 3 * ROW_BYTES, 0x10)


def aerofoils(ega, m, front, rear, page=0):                    # 5Eh, AX = 2
    """The two wings of the car from the side, tilted as set, and the arrow of the drag."""
    set_colour(ega, 0x0F00)
    steps_front = _quotient(front, FRONT_WING_LOW, FRONT_WING_STEP) * ROW_BYTES
    steps_rear = _quotient(rear, REAR_WING_LOW, REAR_WING_STEP) * ROW_BYTES
    tilt = ((steps_front - steps_rear) & WORD)
    tilt = (tilt - 0x10000 if tilt >= SIGN else tilt) >> 5
    tilt = max(-10, min(10, tilt))
    for row in (-13, -12):
        move_to(m, (row + tilt) & WORD, 168)
        line_to(ega, m, (row - tilt) & WORD, 264)
    set_colour(ega, 0x0E00)
    drag = ((front - FRONT_WING_LOW + rear - REAR_WING_LOW) & WORD) >> 9
    for row, x0, x1 in ((-22, 216, 220), (-21, 216, 221), (-20, 216, 220)):
        move_to(m, row & WORD, x0)
        line_to(ega, m, row & WORD, x1 + drag)
    for x, y0, y1 in ((218 + drag, -18, -24), (219 + drag, -23, -19)):
        move_to(m, y0 & WORD, x)
        line_to(ega, m, y1 & WORD, x)


def shock_mark(ega, value, page=0):                            # 5Eh, AX = 3
    set_colour(ega, 0x0F00)
    steps = ((((value - SHOCK_LOW) & WORD) >> 8) + 1) & 0xFF
    address = page + cell(2 * steps, 36)
    ega.graphics_index = BIT_MASK
    _pointer(ega, address, 0x1E)
    _pointer(ega, address + 2 * ROW_BYTES, 0x1E)
    _pointer(ega, address + ROW_BYTES, 0x1F)


def camber_mark(ega, m, side, value, page=0):                  # 5Eh, AX = 4
    """The wheel of one side seen from the front, leaning by `value`, and the line of its axis."""
    set_colour(ega, 0x0F00)
    x, address = (156, cell(0, 18)) if side else (148, cell(0, 17))
    lean = value if not side else (-value) & WORD
    lean = (lean - 0x10000 if lean >= SIGN else lean) >> 1
    ega.graphics_index = BIT_MASK
    masks = (((0x13, 0xFF, 0xE0), (0x3A, 0xAA, 0xAE), (0x12, 0x00, 0x20)) if side
             else ((0x03, 0xFF, 0xE4), (0x3A, 0xAA, 0xAE), (0x02, 0x00, 0x24)))
    for row, three in enumerate(masks):
        for column, mask in enumerate(three):
            target = (page + address + row * ROW_BYTES + column) & WORD
            ega.bit_mask = mask
            ega.read(target)
            ega.write(target, mask)
    ega.bit_mask = 0xFF
    move_to(m, -4 & WORD, x)
    line_to(ega, m, -19 & WORD, (x + lean) & WORD)
