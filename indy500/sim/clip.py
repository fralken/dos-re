"""The lines of the scene as the original draws them (0000:6AFF with 62EF/62C9, the clipper 6620 and its four plane routines 6640, 66D9, 6770, 6807).

A point record has the depth (+2), the side (+4) and the up (+6) in the camera, the outcode (+8: 10h below, 8 left, 4 above, 2 right, 1 behind) and, for a
point in view, the column (+0Ah) and the row (+0Ch) on the screen. A line with an end out of view is cut at the planes of the view with 16-bit fixed
point arithmetic: the new point is `si + (di - si) * t` for a fraction `t` of 16 bits, and the screen position is the division of the side or the
up by the depth, truncated toward zero: all of it as the original does it, not with floating point.
"""
from indy500.core.fixed_math import signed

CENTRE_COLUMN, CENTRE_ROW, RIGHT_COLUMN, BOTTOM_ROW = 0x20, 0x1A, 0x22, 0x1C
MATRIX = {"depth": (0x993C, 0x9942, 0x9948), "side": (0x993E, 0x9944, 0x994A), "up": (0x9940, 0x9946, 0x994C)}
CAMERA = (0x9924, 0x9926, 0x9928)


class Record:
    def __init__(self, depth, side, up):
        self.depth, self.side, self.up = depth & 0xFFFF, side & 0xFFFF, up & 0xFFFF
        self.outcode, self.column, self.row = 0, 0, 0

    def __repr__(self):
        return f"Record(depth={signed(self.depth)}, side={signed(self.side)}, up={signed(self.up)}, outcode={self.outcode:#x}, column={self.column}, row={self.row})"


def divide(number, divisor):
    """`idiv`: the quotient truncated toward zero."""
    quotient = abs(number) // abs(divisor)
    return -quotient if (number < 0) != (divisor < 0) else quotient


def outcode_full(record):
    """63A... of 62EF: all five bits (the carry of the shift at the end is the bit of the depth that is negative)."""
    depth, side, up = signed(record.depth), signed(record.side), signed(record.up)
    negative = signed((-depth) & 0xFFFF)
    code = 0
    if not negative < up:
        code += 0x10
    if negative > side:
        code += 8
    if depth < up:
        code += 4
    if depth <= side:
        code += 2
    if record.depth & 0x8000:
        code += 1
    return code


def screen_position(m, record):
    """63C7-63E6: the column and the row of a point in view."""
    depth = signed(record.depth)
    record.column = (m[CENTRE_COLUMN] + divide(signed(record.side) * signed(m[CENTRE_COLUMN]), depth)) & 0xFFFF
    record.row = (m[CENTRE_ROW] - divide(signed(record.up) * signed(m[CENTRE_ROW]), depth)) & 0xFFFF


def transform(m, x, y, z, translate=True):
    """62EF (62C9 without the translation): the record of a point; the position on the screen if it is in view."""
    if translate:
        cx, di, si = signed(x - m[CAMERA[0]]), signed(y - m[CAMERA[1]]), signed(z - m[CAMERA[2]])
    else:
        cx, di, si = signed(x), signed(y), signed(z)

    def combine(names, shift):
        total = sum(signed(m[address]) * value for address, value in zip(MATRIX[names], (cx, di, si)))
        return ((total << shift) & 0xFFFFFFFF) >> 16

    record = Record(combine("depth", 2), combine("side", 2), combine("up", 3))
    record.outcode = outcode_full(record)
    if not record.outcode:
        screen_position(m, record)
    return record


def interpolate(far, near, fraction):
    """`(far - near) * fraction`, doubled, high word, plus `near`: the point at `fraction` (15 bits) of the way."""
    product = signed((far - near) & 0xFFFF) * fraction
    return ((((product & 0xFFFFFFFF) << 1) >> 16) + near) & 0xFFFF


def fraction(dx, cx):
    """`xor ax,ax; cmp cx,dx; jna ...; div cx`: dx:0 divided by cx (16 bits); equal gives the whole segment, less is a case the game never meets."""
    dx, cx = dx & 0xFFFF, cx & 0xFFFF
    if cx > dx:
        return ((dx << 16) // cx) >> 1
    if cx == dx:
        return 0xFFFF >> 1
    raise ZeroDivisionError("the original raises the divide error here")


def _right(m, si, di):                                          # 6640: the plane depth = side
    dx = (si.depth - si.side) & 0xFFFF
    t = fraction(dx, dx + di.side - di.depth)
    new = Record(0, 0, interpolate(di.up, si.up, t))
    new.side = interpolate(di.depth, si.depth, t)
    new.depth = (new.side + 1) & 0xFFFF
    depth, side, up = signed(new.depth), signed(new.side), signed(new.up)
    negative, code = signed((-depth) & 0xFFFF), 0
    if not negative < up:
        code += 0x10
    if negative > side:
        code += 8
    if depth < up:
        code += 4
    if new.depth & 0x8000:
        code += 1
    new.outcode = code
    if not code:
        new.column = m[RIGHT_COLUMN]
        new.row = (m[CENTRE_ROW] - divide(up * signed(m[CENTRE_ROW]), depth)) & 0xFFFF
    return new


def _left(m, si, di):                                           # 66D9: the plane depth = -side
    dx = (si.depth + si.side) & 0xFFFF
    t = fraction(dx, dx - di.side - di.depth)
    new = Record(0, 0, interpolate(di.up, si.up, t))
    new.depth = interpolate(di.depth, si.depth, t)
    new.side = (-new.depth) & 0xFFFF
    depth, side, up = signed(new.depth), signed(new.side), signed(new.up)
    code = 0
    if not signed((-depth) & 0xFFFF) < up:
        code += 0x10
    if depth < up:
        code += 4
    if depth <= side:
        code += 2
    if new.depth & 0x8000:
        code += 1
    new.outcode = code
    if not code:
        new.column = 0
        new.row = (m[CENTRE_ROW] - divide(up * signed(m[CENTRE_ROW]), depth)) & 0xFFFF
    return new


def _above(m, si, di):                                          # 6770: the plane depth = up
    dx = (si.depth - si.up) & 0xFFFF
    t = fraction(dx, dx + di.up - di.depth)
    new = Record(0, interpolate(di.side, si.side, t), 0)
    new.depth = interpolate(di.depth, si.depth, t)
    new.up = new.depth
    depth, side, up = signed(new.depth), signed(new.side), signed(new.up)
    negative, code = signed((-depth) & 0xFFFF), 0
    if not negative < up:
        code += 0x10
    if negative > side:
        code += 8
    if depth <= side:
        code += 2
    if new.depth & 0x8000:
        code += 1
    new.outcode = code
    if not code:
        new.row = 0
        new.column = (m[CENTRE_COLUMN] + divide(side * signed(m[CENTRE_COLUMN]), depth)) & 0xFFFF
    return new


def _below(m, si, di):                                          # 6807: the plane depth = -up
    dx = (si.depth + si.up) & 0xFFFF
    t = fraction(dx, dx - di.up - di.depth)
    new = Record(0, interpolate(di.side, si.side, t), 0)
    on_plane = interpolate(di.depth, si.depth, t)
    new.up = (-on_plane) & 0xFFFF
    new.depth = (on_plane + 1) & 0xFFFF
    depth, side, up = signed(new.depth), signed(new.side), signed(new.up)
    code = 0
    if signed((-depth) & 0xFFFF) > side:
        code += 8
    if depth < up:
        code += 4
    if depth <= side:
        code += 2
    if new.depth & 0x8000:
        code += 1
    new.outcode = code
    if not code:
        new.row = m[BOTTOM_ROW]
        new.column = (m[CENTRE_COLUMN] + divide(side * signed(m[CENTRE_COLUMN]), depth)) & 0xFFFF
    return new


def near(m, si, di):                                            # 68A4: the near plane, depth = 0
    dx = si.depth
    t = fraction(dx, dx - di.depth)
    new = Record(0, interpolate(di.side, si.side, t), interpolate(di.up, si.up, t))
    side, up, code = signed(new.side), signed(new.up), 0
    if not 0 < up:
        code += 0x10
    if 0 > side:
        code += 8
    if 0 < up:
        code += 4
    if 0 <= side:
        code += 2
    new.outcode = code
    return new


# The table of 32 stubs at 0600 (4 bytes each, the outcode of the point being cut is the index): which routine cuts what is outside.
PLANE_OF = {2: _right, 4: _above, 6: _right, 7: _right, 8: _left, 12: _left, 13: _left, 15: _above, 16: _below, 18: _right, 19: _right,
            23: _right, 24: _left, 25: _left, 27: _below, 29: _left, 31: _right}


def cut(m, di, si):
    """6620: cut the point `di` (out of view) toward `si` until it is in view or the segment is out; returns the new record, or None."""
    while True:
        new = PLANE_OF[di.outcode](m, si, di)
        if not new.outcode:
            return new
        if new.outcode & si.outcode:
            return None
        di = new


def segment(m, g, ega, first, second):
    """6AFF for one pair of records: moves the pen and draws the line like the original, reversed when a point is cut."""
    def move(record):
        g.move_to(m, record.row, record.column)

    def line(record):
        g.line_to(ega, m, record.row, record.column)

    if not first.outcode:
        move(first)
        if not second.outcode:
            line(second)
            return
        new = cut(m, second, first)
        if new is not None:
            move(new)
            line(first)
        return
    if not second.outcode:
        new = cut(m, first, second)
        if new is not None:
            move(new)
            line(second)
        return
    if first.outcode & second.outcode:
        return
    new = cut(m, first, second)
    if new is None:
        return
    move(new)
    other = cut(m, second, new)
    if other is not None:
        line(other)


def polyline(m, g, ega, records):
    """6912 and 69E7 for one polyline of records: the pen goes on from point to point, so a line is only moved to when an end was out of view. A
    point out of view is cut toward the one before (or the one after) it; two points that are both out of view are cut at the planes, if the line
    crosses the view at all."""
    def move(record):
        g.move_to(m, record.row, record.column)

    def line(record):
        g.line_to(ega, m, record.row, record.column)

    previous = records[0]
    if not previous.outcode:
        move(previous)
    for current in records[1:]:
        if not previous.outcode:
            if not current.outcode:
                line(current)
            else:
                line(cut(m, current, previous))
        elif not current.outcode:
            move(cut(m, previous, current))
            line(current)
        elif not current.outcode & previous.outcode:
            new = cut(m, current, previous)
            if new is not None:
                move(new)
                line(cut(m, previous, new))
        previous = current
