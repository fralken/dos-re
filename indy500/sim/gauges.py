"""The needles of the dashboard (driver entry 58h, 348A, with the updater of the game C693): a record of 11 gauges of
12 bytes each (type, new value, old value, then the box that the last drawing used: row, x as words, width in bytes and
height in rows as bytes), the type chosen by the car (`348Ah`: 0 red, 1 blue, 2 yellow) as 2 * the index of the routine
(`4B9Ah`).

Only what is drawn with lines is rebuilt: the needles of the red car (5 gauges) and of the blue car (3). The lamps,
the numbers and the bars of the other gauges are pictures that the driver makes at start-up in the off-screen planes;
the yellow car has a digital display. For these the gauge is not drawn (its box is the one-byte dummy of the original).

A gauge whose value changed is first erased (34B6: the box is copied from the picture of the dashboard that the driver keeps,
latch copies) and drawn again; a needle is a thin parallelogram of two lines (3531) from the centre to a point of a table
(the driver's code segment) that the value chooses, and its box is kept for the erasing (3615).
"""
from indy500.sim import gfx_driver as g

RECORD, SECTION_BYTES, GAUGES = 0x3980, 12, 11
BLINKS = 0x3A8C
DASHBOARD_COPY = 0x43A                  # [4C68]: where the driver keeps the dashboard, in the off-screen planes
PICTURE_ROWS = 0x1720                   # the first byte of the picture on the screen: row 124 of the view
TYPE_BASE = (0, 0x16, 0x2C)
ROW_ADDRESSES = 0x4C74
NEEDLE_CENTRE, NEEDLE_WIDTH = (0x4C4E, 0x4C50), (0x4C52, 0x4C54)


def word(code, offset):
    offset &= 0xFFFF
    return code[offset] | code[(offset + 1) & 0xFFFF] << 8


def signed(value):
    return value - 0x10000 if value & 0x8000 else value


def initialise(m):
    """C619: the types of the 11 gauges for the car, the old values 'nothing drawn yet'."""
    base = TYPE_BASE[m.data[0x348A]] if m.data[0x348A] < 3 else 0
    for index in range(GAUGES):
        entry = RECORD + SECTION_BYTES * index
        m[entry] = base + 2 * index
        m[entry + 4] = 0xFFFF


def update(m):
    """C693: the values of the gauges from the car."""
    entry = lambda index: RECORD + SECTION_BYTES * index + 2
    m[entry(4)] = (m[0x978A] + 1) & 0xFFFF
    m[entry(5)] = ((m[0x9794] + 0x10) & 0xFFFF) >> 5
    m[entry(0)] = (m[0x977A] << 1) & 0xFFFF
    m[entry(2)] = ((m[0x978C] >> 5) - 0x1CB) & 0xFFFF
    m[entry(3)] = (m[0x977C] * 0x35) >> 16
    speed = m[0x9708]
    m[entry(1)] = 0 if speed & 0x8000 else (speed * 0x369) >> 16
    blink = 0
    if m[0x9794] <= 0xA0:
        counter = (m.data[BLINKS] - 1) & 0xFF or 8
        m.data[BLINKS] = counter
        blink = 0 if counter > 4 else 1
    m[entry(6)] = blink
    blink = 0
    if m.data[0x97B4] & 1:
        counter = (m.data[BLINKS + 1] - 1) & 0xFF or 8
        m.data[BLINKS + 1] = counter
        blink = 0 if counter > 4 else 1
    m[entry(10)] = blink


def erase(ega, m, code, page=0):
    """34B6: copy back from the picture of the dashboard the box of every gauge that changed."""
    ega.write_mode = 1
    for index in range(GAUGES):
        entry = RECORD + SECTION_BYTES * index
        new, old = m[entry + 2], m[entry + 4]
        if old == 0xFFFF or old == new:
            continue
        row, x = m[entry + 6], m[entry + 8]
        width, height = m.data[entry + 10], m.data[entry + 11]
        destination = (word(code, ROW_ADDRESSES + 2 * row) + (x >> 3)) & 0xFFFF
        source = (DASHBOARD_COPY + destination - PICTURE_ROWS) & 0xFFFF       # an offset of the segment A600h: it wraps
        for _ in range(height):
            for plane in ega.planes:
                start = g.TEXTURE_BASE + source
                data = plane[start:start + width] if start < 0x10000 else b""   # beyond the video memory the bus is empty
                data = bytes(data) + bytes(width - len(data))
                plane[page + destination:page + destination + width] = data
            source = (source + g.ROW_BYTES) & 0xFFFF
            destination += g.ROW_BYTES
    ega.write_mode = 0


def parallelogram(ega, m, code, table, centre, wide):
    """3531: two lines from the centre to the point of the table, and the same moved by (wide, tall)."""
    centre_x, centre_y = centre
    tip_x = (centre_x + word(code, table)) & 0xFFFF
    tip_y = (centre_y - word(code, table + 2)) & 0xFFFF
    across, down = wide
    g.move_to(m, centre_y & 0xFFFF, (centre_x - across) & 0xFFFF)
    g.line_to(ega, m, tip_y, tip_x)
    g.line_to(ega, m, centre_y, centre_x)
    g.move_to(m, (tip_y + down) & 0xFFFF, (tip_x + across) & 0xFFFF)
    g.line_to(ega, m, (centre_y + down) & 0xFFFF, (centre_x + across) & 0xFFFF)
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
    c = (((c - a) & 0xFFFF) >> 3) + 1
    d = (d - b) & 0xFFFF
    m[entry + 8] = a & 0xFFFF
    m[entry + 6] = b & 0xFFFF
    m.data[entry + 10] = c & 0xFF
    m.data[entry + 11] = d & 0xFF
    m[entry + 4] = m[entry + 2]


# the routines of the needles: each gives the table of the tip, the centre and the pair (AX, BX) of the original, which are the
# thickness in rows and in columns of the parallelogram ([4C54h], [4C52h])
def tach_red(value):                                   # 35AE
    ax = max(min(value, 0x2B1F), 0x3E8)
    table = 0x65A8 + ((ax >> 5) << 2)
    pair = (1, 0) if value <= 0x5DC else (0, 1) if value <= 0x1194 else (1, 0) if value <= 0x1D4C else (0, 1)
    return table, (0xC1, 0x92), pair


def mph_red(value):                                    # 3663
    ax = max(min(value, 0xEA) - 0x37, 0)
    table = 0x6B0C + (ax << 3)
    pair = (0, 1) if 0x4B <= value <= 0x7D or value > 0xAF else (1, 0)
    return table, (0x7F, 0x90), pair


def temperature_red(value):                            # 36B8
    ax = min((value - 0xAE) & 0xFFFF, 0x40)
    table = 0x64A4 + (ax << 2)
    rest = (value - 0xAE) & 0xFFFF
    pair = (1, 0) if rest > 0x30 else (0, 1) if rest > 0x10 else (1, 0)
    return table, (0xF9, 0x93), pair


def manifold(value, centre):                           # 3707 (red) and 3AB3 (blue)
    table = 0x70AC + (((value - 0xA) & 0xFFFF) << 4)
    pair = (0, 1) if 0x19 <= value <= 0x23 else (1, 0)
    return table, centre, pair


def pressure_red(value):                               # 37A8
    table = 0x6400 + ((value << 2) & 0xFFFF)
    pair = (1, 0) if value <= 0xA else (0, 1) if value <= 0x1E else (1, 0)
    return table, (0xF9, 0x99), pair


def tach_blue(value):                                  # 39F3
    ax = max(min(value, 0x32EF) - 0x7D0, 0)
    table = 0x65A8 + ((ax >> 5) << 2)
    pair = (1, 0) if value <= 0xDAC else (0, 1) if value <= 0x1964 else (1, 0) if value <= 0x251C else (0, 1)
    return table, (0x9F, 0x8C), pair


def temperature_blue(value):                           # 3A5C
    ax = min((value if value > 0xC8 else 0xC8) - 0xC8, 0x20)
    table = 0x7290 + (ax << 3)
    pair = (0, 1) if 0xD7 < value <= 0xE1 else (1, 0)
    return table, (0xDB, 0x94), pair


ROUTINES = {
    0: tach_red, 1: mph_red, 2: temperature_red, 3: lambda v: manifold(v, (0x44, 0x9A)), 5: pressure_red,
    11: tach_blue, 13: temperature_blue, 14: lambda v: manifold(v, (0x64, 0x94)),
}


def draw(ega, m, code, page=0):
    """348A: erase what changed, then draw the needles of the gauges whose value changed."""
    erase(ega, m, code, page)
    for index in range(GAUGES):
        entry = RECORD + SECTION_BYTES * index
        kind, new, old = m[entry], m[entry + 2], m[entry + 4]
        if new == old:
            continue
        routine = ROUTINES.get(kind // 2)
        if routine is None:                               # lamps, numbers, bars: not rebuilt
            continue
        table, centre, (ax, bx) = routine(new)
        tip = parallelogram(ega, m, code, table, centre, (bx, ax))
        remember(m, entry, centre, tip)
