"""The needles of the dashboard (driver entry 58h, 348A, with the updater of the game C693): a record of 11 gauges of
12 bytes each (type, new value, old value, then the box that the last drawing used: row, x as words, width in bytes and
height in rows as bytes), the type chosen by the car (`348Ah`: 0 red, 1 blue, 2 yellow) as 2 * the index of the routine
(`4B9Ah`).

Rebuilt: the needles of the red car (5 gauges) and of the blue car (3), and the gauges that copy a picture: the gear
(`374A`), the two bars (`3859`, `38F0`), the lamps and the small digit. The pictures are made at start-up by the driver
(2545-28C5) in the off-screen planes from the bitmaps of INDY.2: `load_pieces` puts them at the same offsets. The yellow car has a digital display
(3C7C, 3D08, 3D16, 3D8D, 3D99, 3DA6): numbers of 7-segment-like glyphs and a bar of lines for the revolutions.

A gauge whose value changed is first erased (34B6: the box is copied from the picture of the dashboard that the driver keeps,
latch copies) and drawn again; a needle is a thin parallelogram of two lines (3531) from the centre to a point of a table
(the driver's code segment) that the value chooses, and its box is kept for the erasing (3615).
"""
from indy500.drivers import gfx as g
from indy500.core import archive, bitmap
from indy500.core.fixed_math import SIGN, WORD

# variables of the data segment used here
CAR = 0x348A
REAR_AVERAGE = 0x9708
RPM = 0x977A
MIXTURE = 0x977C
GEAR = 0x978A
TEMPERATURE = 0x978C
FUEL_LEFT = 0x9794
WARNING = 0x97B4
FRONT_BAR = 0x9805
REAR_BAR = 0x9811
BOOST = 0x984B
LOWEST_BOOST = 49151                    # the boost of the setting 1; each setting adds 2048 (race/settings.py)

RECORD, SECTION_BYTES, GAUGES = 0x3980, 12, 11
# an entry of the record: the kind (the routine, even), the new and the old value (FFFFh: nothing drawn yet), and the box to erase: row, x,
# width in bytes, height in rows
KIND, NEW, OLD, BOX_ROW, BOX_X, BOX_WIDTH, BOX_HEIGHT = 0x00, 0x02, 0x04, 0x06, 0x08, 0x0A, 0x0B
BLINKS = 0x3A8C
DASHBOARD_COPY = 0x43A                  # [4C68]: where the driver keeps the dashboard, in the off-screen planes
PICTURE_ROWS = 0x1720                   # the first byte of the picture on the screen: row 124 of the view
TYPE_BASE = (0, 0x16, 0x2C)
ROW_ADDRESSES = 0x4C74
NEEDLE_CENTRE, NEEDLE_WIDTH = (0x4C4E, 0x4C50), (0x4C52, 0x4C54)

# the pictures that the driver converts to planes, from `4C0Eh` on (the offsets in the off-screen planes, +56h or +3Eh each,
# as the live driver has them) and the items of INDY.2 they come from
PIECE_TABLE, PIECE_BASE = 0x4C0E, 0x2C03
PIECE_SIZES = [0x56] * 6 + [0x3E] * 18 + [0x1D, 0x2A, 0x64, 0x1D, 0x2A, 0x2F]
PIECE_ITEMS = list(range(46, 52)) + list(range(28, 46)) + list(range(52, 58))
PIECE_OFFSETS = [PIECE_BASE + sum(PIECE_SIZES[:k]) for k in range(len(PIECE_SIZES))]
# the six flags of the status bar (items 22-27, 24x17) at 4C02h-4C0Ch, 3Dh bytes each, before the others
FLAG_ITEMS = [23, 22, 26, 24, 25, 27]               # in the order of 4C02h-4C0Ch (the driver loads them out of order)
FLAG_OFFSETS = [PIECE_BASE - 6 * 0x3D + 0x3D * k for k in range(6)]
FLAG_PICTURE, FLAG_ROWS = g.cell(4, 0), 17
GLYPHS, GLYPH_ROWS = 0x4943, 5                       # the digits of the small display: 5 bytes each, in the driver's code


def word(code, offset):
    offset &= WORD
    return code[offset] | code[(offset + 1) & WORD] << 8


def initialise(m):
    """C619: the types of the 11 gauges for the car, the old values 'nothing drawn yet'."""
    base = TYPE_BASE[m.data[CAR]] if m.data[CAR] < 3 else 0
    for index in range(GAUGES):
        entry = RECORD + SECTION_BYTES * index
        m[entry + KIND] = base + 2 * index
        m[entry + OLD] = WORD


def update(m):
    """C693: the values of the gauges from the car."""
    entry = lambda index: RECORD + SECTION_BYTES * index + NEW
    m[entry(4)] = m[GEAR] + 1
    m[entry(5)] = ((m[FUEL_LEFT] + 16) & WORD) >> 5
    m[entry(0)] = m[RPM] << 1
    m[entry(2)] = (m[TEMPERATURE] >> 5) - 459
    m[entry(3)] = (m[MIXTURE] * 53) >> 16
    speed = m[REAR_AVERAGE]
    m[entry(1)] = 0 if speed & SIGN else (speed * 873) >> 16
    blink = 0
    if m[FUEL_LEFT] <= 160:                                # five gallons
        counter = (m.data[BLINKS] - 1) & 0xFF or 8
        m.data[BLINKS] = counter
        blink = 0 if counter > 4 else 1
    m[entry(6)] = blink
    blink = 0
    if m.data[WARNING] & 1:
        counter = (m.data[BLINKS + 1] - 1) & 0xFF or 8
        m.data[BLINKS + 1] = counter
        blink = 0 if counter > 4 else 1
    m[entry(10)] = blink
    m[entry(7)] = m[FRONT_BAR]                              # C661: the settings of the car
    m[entry(8)] = m[REAR_BAR]
    m[entry(9)] = ((((m[BOOST] - LOWEST_BOOST) & WORD) >> 8) >> 3) + 1


def erase(ega, m, code, page=0):
    """34B6: copy back from the picture of the dashboard the box of every gauge that changed."""
    ega.write_mode = 1
    for index in range(GAUGES):
        entry = RECORD + SECTION_BYTES * index
        new, old = m[entry + NEW], m[entry + OLD]
        if old == WORD or old == new:
            continue
        row, x = m[entry + BOX_ROW], m[entry + BOX_X]
        width, height = m.data[entry + BOX_WIDTH], m.data[entry + BOX_HEIGHT]
        destination = (word(code, ROW_ADDRESSES + 2 * row) + (x >> 3)) & WORD
        source = (DASHBOARD_COPY + destination - PICTURE_ROWS) & WORD       # an offset of the segment A600h: it wraps
        for _ in range(height):
            for plane in ega.planes:
                start = g.TEXTURE_BASE + source
                data = plane[start:start + width] if start < 0x10000 else b""   # beyond the video memory the bus is empty
                data = bytes(data) + bytes(width - len(data))
                plane[page + destination:page + destination + width] = data
            source = (source + g.ROW_BYTES) & WORD
            destination += g.ROW_BYTES
    ega.write_mode = 0


def parallelogram(ega, m, code, table, centre, wide):
    """3531: two lines from the centre to the point of the table, and the same moved by (wide, tall)."""
    centre_x, centre_y = centre
    tip_x = (centre_x + word(code, table)) & WORD
    tip_y = (centre_y - word(code, table + 2)) & WORD
    across, down = wide
    g.move_to(m, centre_y & WORD, (centre_x - across) & WORD)
    g.line_to(ega, m, tip_y, tip_x)
    g.line_to(ega, m, centre_y, centre_x)
    g.move_to(m, (tip_y + down) & WORD, (tip_x + across) & WORD)
    g.line_to(ega, m, (centre_y + down) & WORD, (centre_x + across) & WORD)
    return tip_x, tip_y


def remember(m, entry, centre, tip):
    """3615: the box of the needle for the erasing."""
    (centre_x, centre_y), (tip_x, tip_y) = centre, tip
    a, b = tip_x, tip_y
    c, d = centre_x, centre_y
    if a >= c:
        a, c = c, a
    if b >= d:
        b, d = d, b
    c += 1
    a -= 1
    d += 2
    b -= 2
    c &= 0xFFF8
    a &= 0xFFF8
    c = (((c - a) & WORD) >> 3) + 1
    d = (d - b) & WORD
    m[entry + BOX_X] = a & WORD
    m[entry + BOX_ROW] = b & WORD
    m.data[entry + BOX_WIDTH] = c & 0xFF
    m.data[entry + BOX_HEIGHT] = d & 0xFF
    m[entry + OLD] = m[entry + NEW]


# the routines of the needles: each gives the table of the tip, the centre and the pair (AX, BX) of the original, which are the
# thickness in rows and in columns of the parallelogram ([4C54h], [4C52h])
TACH_TIPS, MPH_TIPS, TEMPERATURE_TIPS = 0x65A8, 0x6B0C, 0x64A4          # the tables of the tips in the code segment, by the value shown
MANIFOLD_TIPS, PRESSURE_TIPS, BLUE_TEMPERATURE_TIPS = 0x70AC, 0x6400, 0x7290
def tach_red(value):                                   # 35AE
    ax = max(min(value, 11039), 1000)
    table = TACH_TIPS + ((ax >> 5) << 2)
    pair = (1, 0) if value <= 1500 else (0, 1) if value <= 4500 else (1, 0) if value <= 7500 else (0, 1)
    return table, (193, 146), pair


def mph_red(value):                                    # 3663
    ax = max(min(value, 234) - 55, 0)
    table = MPH_TIPS + (ax << 3)
    pair = (0, 1) if 75 <= value <= 125 or value > 175 else (1, 0)
    return table, (127, 144), pair


def temperature_red(value):                            # 36B8
    ax = min((value - 174) & WORD, 64)
    table = TEMPERATURE_TIPS + (ax << 2)
    rest = (value - 174) & WORD
    pair = (1, 0) if rest > 48 else (0, 1) if rest > 16 else (1, 0)
    return table, (249, 147), pair


def manifold(value, centre):                           # 3707 (red) and 3AB3 (blue)
    table = MANIFOLD_TIPS + (((value - 10) & WORD) << 4)
    pair = (0, 1) if 25 <= value <= 35 else (1, 0)
    return table, centre, pair


def pressure_red(value):                               # 37A8
    table = PRESSURE_TIPS + ((value << 2) & WORD)
    pair = (1, 0) if value <= 10 else (0, 1) if value <= 30 else (1, 0)
    return table, (249, 153), pair


def tach_blue(value):                                  # 39F3
    ax = max(min(value, 13039) - 2000, 0)
    table = TACH_TIPS + ((ax >> 5) << 2)
    pair = (1, 0) if value <= 3500 else (0, 1) if value <= 6500 else (1, 0) if value <= 9500 else (0, 1)
    return table, (159, 140), pair


def temperature_blue(value):                           # 3A5C
    ax = min((value if value > 200 else 200) - 200, 32)
    table = BLUE_TEMPERATURE_TIPS + (ax << 3)
    pair = (0, 1) if 215 < value <= 225 else (1, 0)
    return table, (219, 148), pair


ROUTINES = {
    0: tach_red, 1: mph_red, 2: temperature_red, 3: lambda v: manifold(v, (68, 154)), 5: pressure_red,
    11: tach_blue, 13: temperature_blue, 14: lambda v: manifold(v, (100, 148)),
}


def draw(ega, m, code, page=0):
    """348A: erase what changed, then draw the gauges whose value changed: the needles, the pictures."""
    erase(ega, m, code, page)
    for index in range(GAUGES):
        entry = RECORD + SECTION_BYTES * index
        kind, new, old = m[entry + KIND], m[entry + NEW], m[entry + OLD]
        if new == old:
            continue
        routine = ROUTINES.get(kind // 2)
        if routine is not None:
            table, centre, (ax, bx) = routine(new)
            tip = parallelogram(ega, m, code, table, centre, (bx, ax))
            remember(m, entry, centre, tip)
        elif kind // 2 in PICTURES:
            PICTURES[kind // 2](ega, m, code, entry, new, page)


# --- the pictures ------------------------------------------------------------------------------------------------
def load_pieces(ega, data):
    """The conversion of 2EFB: each bitmap of INDY.2 as bytes of four planes, rows of `(width + 7) // 8` bytes one after the
    other, at the offsets of the driver."""
    for item, offset in zip(PIECE_ITEMS + FLAG_ITEMS, PIECE_OFFSETS + FLAG_OFFSETS):
        picture = bitmap.decode(archive.item(data, item))
        stride = (picture.width + 7) // 8
        for y, row in enumerate(picture.pixels):
            for b in range(stride):
                bits = [0, 0, 0, 0]
                for x in range(8 * b, min(8 * b + 8, picture.width)):
                    for plane in range(4):
                        if row[x] >> plane & 1:
                            bits[plane] |= 0x80 >> (x & 7)
                for plane in range(4):
                    ega.planes[plane][g.TEXTURE_BASE + offset + y * stride + b] = bits[plane]


def piece(number):
    """The offset of the picture `number` of the table 4C0Eh."""
    return PIECE_OFFSETS[number]


def blit(ega, source, destination, columns, rows, page=0):
    """2ED0: copy rows of bytes from the off-screen planes to the page by latches."""
    for _ in range(rows):
        for plane in ega.planes:
            start = g.TEXTURE_BASE + source
            plane[page + destination:page + destination + columns] = plane[start:start + columns]
        source += columns
        destination += g.ROW_BYTES


def digit(ega, code, value, destination, page=0):
    """3987 and 3B60: a digit of five rows with the bit mask equal to the glyph, over the black of the latches."""
    glyph = GLYPHS + 5 * (value - 1)
    for row in range(GLYPH_ROWS):
        ega.bit_mask = code[(glyph + row) & WORD]
        ega.latch = [0, 0, 0, 0]
        ega.write((page + destination + row * g.ROW_BYTES) & WORD, 0)
    ega.bit_mask = 0xFF


def box(m, entry, x, row, columns, rows):
    """The box of a drawing, for the erasing, and the value it shows."""
    m[entry + BOX_X], m[entry + BOX_ROW] = x, row
    m.data[entry + BOX_WIDTH], m.data[entry + BOX_HEIGHT] = columns, rows
    m[entry + OLD] = m[entry + NEW]


GEAR_CELL = g.cell(176, 36)                             # on the screen page


def gear(ega, m, code, entry, value, page):             # 374A
    box(m, entry, 0, 128, 1, 1)
    if 1 <= value <= 4:
        blit(ega, piece(value - 1), GEAR_CELL, 3, 24, page)


BAR_LIMITS = (1024, 1920, 2816, 3712, 4608, 5504, 6400, 7296)      # of an anti-roll bar: a picture each


def bar(first, destination):                            # 3859 and 38F0
    def routine(ega, m, code, entry, value, page):
        box(m, entry, 0, 128, 1, 1)
        index = next((k for k, limit in enumerate(BAR_LIMITS) if value <= limit), 8)
        blit(ega, piece(first + index), destination, 2, 24, page)
    return routine


def lamp(x, row, number, destination, rows, columns=2):   # 3AF6, 3B2B, 37EF, 3824, 3E27, 3E5C
    def routine(ega, m, code, entry, value, page):
        box(m, entry, x, row, columns, rows)
        if value == 1:
            blit(ega, piece(number), destination, columns, rows, page)
    return routine


def small_digit(x, row, rows, destination):             # 3987 and 3B60
    def routine(ega, m, code, entry, value, page):
        box(m, entry, x, row, 1, rows)
        digit(ega, code, value, destination, page)
    return routine


# --- the digital display of the yellow car --------------------------------------------------------------------------
DISPLAY_FOREGROUND, DISPLAY_BACKGROUND = 8, 7           # colours of the glyphs and of the display; the latches are loaded with the background
BAR_TABLE = 0x4A16                                      # the revolutions bar: (threshold, rows) a word each, a column per entry
BAR_FIRST_COLUMN, BAR_LAST_LIMIT = 106, 1900


def _background(ega):
    ega.latch = [0xFF if DISPLAY_BACKGROUND >> plane & 1 else 0 for plane in range(4)]


def glyph_digits(ega, code, value, destination, count, base, stride, rows, page, cleanup):
    """3C7C-3CF5 (stride 8, 7 rows) and 3D16-3D7F (stride 5, 5 rows): `count` digits of `value`, the least significant at
    `destination` and the next ones one byte to the left, glyph pixels over the background of the display."""
    g.set_colour(ega, DISPLAY_FOREGROUND << 8)
    di = destination
    for _ in range(count):
        digit = value % 10
        value //= 10
        glyph = base + stride * digit
        for row in range(rows):
            ega.bit_mask = code[glyph + row]
            _background(ega)
            ega.write((page + di + row * g.ROW_BYTES) & WORD, 0)
        di -= 1
    ega.bit_mask = 0xFF
    if cleanup:
        g.set_colour(ega, 0x0F00)


def revolutions_bar(ega, m, code, entry, new, page):
    """3BCC: the bar of the revolutions, a vertical line a column for each threshold, drawn lit (colour 8) or erased
    (colour 7) between the old and the new value."""
    old = m[entry + OLD]
    box(m, entry, 0, 0x80, 1, 1)
    low, high = new, new
    pointer, column = BAR_TABLE, BAR_FIRST_COLUMN
    if old != WORD:
        if old <= new:
            low, high, colour = old, new, DISPLAY_FOREGROUND
        else:
            low, high, colour = new, old, DISPLAY_BACKGROUND
        g.set_colour(ega, colour << 8)
        while word(code, pointer) <= low and pointer < BAR_TABLE + 0x400:
            column += 1
            pointer += 4
    while word(code, pointer) <= high and pointer < BAR_TABLE + 0x400:
        rows = word(code, pointer + 2)
        if rows != WORD:
            g.move_to(m, rows >> 8, column)
            g.line_to(ega, m, rows & 0xFF, column)
        column += 1
        pointer += 4
    g.set_colour(ega, 0x0F00)


BIG_DIGITS, SMALL_DIGITS, BOOST_GLYPHS = 0x49A2, 0x4970, 0x49F2      # glyphs in the code segment: 8 bytes apart (7 rows), 5 apart (5 rows), 4 apart (4 rows)
REVOLUTIONS_DIGITS, SPEED_DIGITS, BOOST_CELL = g.cell(178, 26), g.cell(178, 20), g.cell(185, 9)     # on the screen page: the last digit of the numbers, the boost setting


def digital_revolutions(ega, m, code, entry, value, page):          # 3C7C
    glyph_digits(ega, code, value, REVOLUTIONS_DIGITS, 5, BIG_DIGITS, 8, 7, page, cleanup=False)
    if value < BAR_LAST_LIMIT:
        g.set_colour(ega, 0x0F00)
    else:
        revolutions_bar(ega, m, code, entry, value, page)


def digital_speed(ega, m, code, entry, value, page):                # 3D08
    glyph_digits(ega, code, value, SPEED_DIGITS, 3, BIG_DIGITS, 8, 7, page, cleanup=False)
    if value < BAR_LAST_LIMIT:
        g.set_colour(ega, 0x0F00)
    else:
        revolutions_bar(ega, m, code, entry, value, page)


def small_numbers(destination, count):                              # 3D16, 3D8D, 3D99
    def routine(ega, m, code, entry, value, page):
        glyph_digits(ega, code, value, destination, count, SMALL_DIGITS, 5, 5, page, cleanup=True)
    return routine


def boost_digit(ega, m, code, entry, value, page):                  # 3DA6
    """Three pixels of the display are cleared (mask 70h, colour 0), then the glyph of the setting `value` (4 rows from 49F2h)
    in colour 0Bh."""
    start = BOOST_CELL
    g.set_colour(ega, 0)
    ega.bit_mask = 0x70
    for row in range(4):
        ega.read((page + start + row * g.ROW_BYTES) & WORD)
        ega.write((page + start + row * g.ROW_BYTES) & WORD, 0x70)
    g.set_colour(ega, 0x0B00)
    glyph = BOOST_GLYPHS + 4 * ((value - 1) & WORD)
    for row in range(4):
        ega.bit_mask = code[(glyph + row) & WORD]
        ega.read((page + start + row * g.ROW_BYTES) & WORD)
        ega.write((page + start + row * g.ROW_BYTES) & WORD, code[(glyph + row) & WORD])
    ega.bit_mask = 0xFF
    g.set_colour(ega, 0x0F00)


YELLOW = {
    22: digital_revolutions, 23: digital_speed, 24: small_numbers(g.cell(189, 24), 3), 25: small_numbers(g.cell(189, 14), 2),
    26: gear, 27: small_numbers(g.cell(189, 19), 2), 28: lamp(232, 140, 26, g.cell(164, 29), 28, 3), 29: bar(6, g.cell(176, 0)), 30: bar(15, g.cell(176, 2)),
    31: boost_digit, 32: lamp(64, 137, 29, g.cell(161, 8), 13, 3),
}

PICTURES = {
    4: gear, 6: lamp(224, 165, 24, g.cell(189, 28), 11), 7: bar(6, g.cell(176, 0)), 8: bar(15, g.cell(176, 2)),
    9: small_digit(64, 164, 5, g.cell(188, 8)), 10: lamp(224, 124, 27, g.cell(148, 28), 11),
    15: gear, 17: lamp(248, 156, 25, g.cell(180, 31), 16), 18: bar(6, g.cell(176, 0)), 19: bar(15, g.cell(176, 2)),
    20: small_digit(96, 158, 1, g.cell(182, 12)), 21: lamp(56, 156, 28, g.cell(180, 7), 16),
    **YELLOW,
}


def draw_flag(ega, state, page=0):
    """Entry 5Bh with AX = 0Ah (2B5C): the flag of the status bar for the state 0-5 (`4C04h`, `4C02h`, `4C08h`, `4C06h`,
    `4C0Ah`, `4C0Ch`)."""
    picture = {0: 1, 1: 0, 2: 3, 3: 2, 4: 4}.get(state, 5)
    blit(ega, FLAG_OFFSETS[picture], FLAG_PICTURE, 3, FLAG_ROWS, page)
