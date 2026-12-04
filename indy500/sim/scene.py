"""The 3D scene of the cockpit view: the display lists of the game, drawn with its own driver routines.

The geometry is the game's: a tree of display lists in the data segment (see docs/indy500/notes.md),
points of 8 bytes (cache, x, y, z) in the stack segment and the transform of 62EF/62C9 with its exact arithmetic. What is
NOT a port of the original code is the clipping and the building of the edge tables: the original has
a table-driven clipper of about 60 cases (70B4); here a polygon is cut against the five planes of the
view in camera space and its edges are scanned with a simple digital line, then the original fill
(`gfx_driver.fill_polygon`, `fill_textured`) paints it. The results differ from the original by
about a pixel at the edges (measured in tests/frame_compare).
"""
import struct

from indy500.sim import clip, edges
from indy500.core import gamefiles
from indy500.drivers import gfx as g
from indy500.track import plane
from indy500.field.behaviour import distance

CACHE, X, Y, Z = 0, 2, 4, 6
CAMERA = (0x9924, 0x9926, 0x9928)
MATRIX = {"depth": (0x993C, 0x9942, 0x9948), "side": (0x993E, 0x9944, 0x994A),
          "up": (0x9940, 0x9946, 0x994C)}
CENTRE_COLUMN, CENTRE_ROW, ROWS, COLUMNS = 0x20, 0x1A, 0x7C, 0x140      # the driver's variables 20h and 1Ah
LEVEL, SECTION = 0x9562, 0x9560
SOLID, SOLID_IF_NOT_TV, TEXTURED_IN_CAR, TEXTURED, BACKDROP, PATTERN, POINT = (
    0x6D6D, 0x6DD5, 0x6DDE, 0x6DE7, 0x6E4F, 0x6EB7, 0x6F20)
LINES, BACKDROP_LINES, STRIPS = 0x6912, 0x69E7, 0x6B9B
DASHES, DEFER_OBJECT, DEFER_LIST, NOTHING = 0x6ABC, 0x8329, 0x8367, 0xCDF2


def signed(value, bits=16):
    value &= (1 << bits) - 1
    return value - (1 << bits) if value >> (bits - 1) else value


class Point:
    """A point seen from the camera: depth (the way it looks), side, up (twice the size of the others)."""
    def __init__(self, depth, side, up):
        self.depth, self.side, self.up = depth, side, up

    def outcode(self):
        """The five bits of 62EF: 10h below, 8 left, 4 above, 2 right, 1 behind."""
        code = 0
        z = self.depth
        if not -z < self.up:
            code += 0x10
        if not -z <= self.side:
            code += 8
        if not z >= self.up:
            code += 4
        if not z > self.side:
            code += 2
        if z < 0:
            code += 1
        return code


class Scene:
    def __init__(self, ega, m, stack):
        """`m` is the data segment (the display lists, the camera) and `stack` the stack segment
        (the points: the original reads `[bp+2]`, which is addressed through SS)."""
        self.ega, self.m, self.stack = ega, m, stack
        self.style = g.Style()
        self.cache = {}
        self.slots = {}                       # objects the game draws later (8329), by slot 0, 2, 4
        self.deferred = []                    # lists it draws later (8367)

    # --- points ----------------------------------------------------------------------------------
    def camera_point(self, x, y, z, translate=True):
        """The transform of 62EF (62C9 when `translate` is false: only the rotation)."""
        m = self.m
        if translate:
            cx = signed(x - m[CAMERA[0]])
            di = signed(y - m[CAMERA[1]])
            si = signed(z - m[CAMERA[2]])
        else:
            cx, di, si = signed(x), signed(y), signed(z)

        def combine(names, shift):
            total = sum(signed(m[address]) * value for address, value in zip(MATRIX[names], (cx, di, si)))
            return signed(total >> shift)

        return Point(combine("depth", 14), combine("side", 14), combine("up", 13))

    def point(self, address, translate=True):
        key = (address, translate)
        if key not in self.cache:
            s = self.stack
            self.cache[key] = self.camera_point(s[address + X], s[address + Y], s[address + Z], translate)
        return self.cache[key]

    # --- clipping and projection -----------------------------------------------------------------------
    def project(self, point):
        m = self.m
        column = m[CENTRE_COLUMN] + int(point.side * m[CENTRE_COLUMN] / point.depth)
        row = m[CENTRE_ROW] - int(point.up * m[CENTRE_ROW] / point.depth)
        return min(max(column, 0), COLUMNS - 1), min(max(row, 0), ROWS - 1)

    # --- polygons ---------------------------------------------------------------------------------------------------
    def paint(self, addresses, translate, textured, fill=None):
        """One polygon as 6D6D and the others do: the edges into the tables (`sim/edges.py`, the original's cutting and walking), then the fill."""
        records = [self.record(address, translate) for address in addresses]
        try:
            edges.Edges(self.m).polygon(records)
        except ZeroDivisionError:                       # the divide error of the original on a degenerate edge: that polygon is not drawn
            return
        if fill:
            fill(self.ega, self.m)
        elif textured:
            g.fill_textured(self.ega, self.m, self.style)
        else:
            g.fill_polygon(self.ega, self.m)

    def polygons(self, pointer, translate=True, textured=False, fill=None):
        """Read `colour|count` and the polygons that follow, as 6D6D and 6DE7 do; return the pointer after."""
        m = self.m
        word = m[pointer]
        pointer += 2
        count, colour = word & 0xFF, word >> 8
        if textured:
            g.set_fill_style(self.ega, m, self.style, word)
        else:
            g.set_colour(self.ega, word)
        for _ in range(count):
            n = m[pointer]
            addresses = [m[pointer + 2 + 2 * k] for k in range(n + 1)]
            pointer += 2 + 2 * (n + 1)
            self.paint(addresses, translate, textured, fill)
        return pointer

    def lines(self, pointer, translate):
        """6912 and 69E7: `colour|count`, then count lines of `n` and n + 1 point addresses."""
        m = self.m
        word = m[pointer]
        pointer += 2
        g.set_colour(self.ega, word)
        for _ in range(word & 0xFF):
            n = m[pointer]
            addresses = [m[pointer + 2 + 2 * k] for k in range(n + 1)]
            pointer += 2 + 2 * (n + 1)
            self.polyline(addresses, translate)

    def polyline(self, addresses, translate=True):
        """6912/69E7 for one polyline: the pen goes on from point to point (`sim/clip.py`)."""
        try:
            clip.polyline(self.m, g, self.ega, [self.record(address, translate) for address in addresses])
        except ZeroDivisionError:                       # (see `paint`)
            return

    def dashes(self, pointer):
        """6ABC: a window on a long array of lines (the dashes of the road): the part around the section."""
        m = self.m
        first = (m[0x9558] - m[pointer]) & 0xFFFF
        step = signed(m.data[pointer + 6], 8)
        start = (signed(first & 0xFF, 8) * step + pointer + 0xA) & 0xFFFF
        low = start
        if m.data[0x957C] & 1:
            low = (start - m[pointer + 4]) & 0xFFFF
        end = (start + m[pointer + 4]) & 0xFFFF
        if end > m[pointer + 2]:
            end = m[pointer + 2]
        array_start = (pointer + 0xA) & 0xFFFF
        if array_start > low:
            low = array_start
        span = (end - low) & 0xFFFF
        if end <= low or not span:
            return
        count = (span // m.data[pointer + 7]) & 0xFF
        colour = m.data[pointer + 9]
        g.set_colour(self.ega, colour << 8)
        for _ in range(count):
            n = m[low]
            addresses = [m[low + 2 + 2 * k] for k in range(n + 1)]
            low += 2 + 2 * (n + 1)
            self.polyline(addresses, True)

    def run_slot(self, slot):
        """8331, 8343, 8355: draw the object registered in a slot, once."""
        pointer = self.slots.pop(slot, 0)
        if pointer:
            self.draw_object(pointer)

    def run_deferred(self):
        """8377: draw the lists registered with 8367."""
        pending, self.deferred = self.deferred, []
        for pointer in pending:
            self.draw_list(pointer)

    def strips(self, pointer):
        """6B9B: `colour|count` and a pointer to a list of points; every quad shares an edge with the last."""
        m = self.m
        word = m[pointer]
        g.set_colour(self.ega, word)
        points = m[pointer + 2]
        for index in range(word & 0xFF):
            self.paint([m[points + 2 * (2 * index + k)] for k in range(4)], True, False)

    # --- display lists ---------------------------------------------------------------------------------------
    def draw_object(self, pointer):
        """`call ax` of 1046: the word at the pointer is the address of the processor."""
        m = self.m
        processor, pointer = m[pointer], pointer + 2
        if processor == SOLID:
            self.polygons(pointer)
        elif processor == BACKDROP:
            self.polygons(pointer, translate=False)
        elif processor == SOLID_IF_NOT_TV:
            self.polygons(pointer, textured=m[SECTION] != 0)
        elif processor == TEXTURED_IN_CAR:
            self.polygons(pointer, textured=m[SECTION] == 2)
        elif processor == TEXTURED:
            self.polygons(pointer, textured=True)
        elif processor == LINES:
            self.lines(pointer, True)
        elif processor == BACKDROP_LINES:
            self.lines(pointer, False)
        elif processor == STRIPS:
            self.strips(pointer)
        elif processor == PATTERN:
            self.polygons(pointer, fill=g.fill_pattern)
        elif processor == DASHES:
            self.dashes(pointer)
        elif processor == DEFER_OBJECT:
            self.slots[m[pointer]] = pointer + 2
        elif processor == DEFER_LIST:
            self.deferred.append(m[pointer])
        elif processor == POINT:
            self.point_object(pointer)

    # --- the discs of the effects (6F20) ---------------------------------------------------------------------
    def projected(self, address, parameter):
        """63EC: a point of the stack segment as (column, row, size) on the screen, or None if it is behind or too far to the side. The
        parameter (halved if bit 0 of 9922h) is scaled like the column: the size of the disc."""
        m = self.m
        if m[CAMERA_FLAGS] & 1:
            parameter >>= 1
        point = self.point(address)
        depth = point.depth
        if depth <= 4:
            return None
        limit = depth >> 2
        centre_column, centre_row = m[CENTRE_COLUMN], m[CENTRE_ROW]

        def scaled(value, factor):
            product = signed(value) * factor
            high = (product >> 16) >> 1
            if abs(high) >= limit:
                return None
            return divide_toward_zero(product, depth)

        column = scaled(point.side, centre_column)
        if column is None:
            return None
        size = scaled(parameter, centre_column)
        if size is None:
            return None
        up = scaled(point.up, centre_row)
        if up is None:
            return None
        return (column + centre_column) & 0xFFFF, (centre_row - up) & 0xFFFF, size & 0xFFFF

    def point_object(self, pointer):
        """6F20: a disc of the colour of the first word, of a size and a pattern of dots (the table at 220Ch, solid for the size 0 and
        sparser after) at the projection of a point: sparks that fade as they age."""
        m = self.m
        word, address, parameter = m[pointer], m[pointer + 2], m[pointer + 4]
        g.set_colour(self.ega, word & 0xFF00)
        found = self.projected(address, parameter)
        if found is None:
            return
        column, row, radius = found
        self.disc(m[(0x220C + 2 * (word & 0xFF)) & 0xFFFF], column, row, radius)

    def disc_edge(self, column, row, x, y):
        """6F49: the left edge of the rows around the centre for the offsets (x, y) of the circle."""
        m = self.m
        left_table, last = m[0x28], m[0x1C]
        for offset_x, offset_y in ((x, y), (y, x)):
            for sign in (1, -1):
                index = row + sign * offset_y
                if 0 <= index <= last:
                    m[left_table + 2 * index] = (column - offset_x) & 0xFFFF

    def disc(self, pattern, column, row, radius):
        """6FB5: the circle by the midpoint steps into the edge tables, the right edge the mirror of the left about the column, and the fill with
        the pattern (entry 43h)."""
        m = self.m
        m[0x997A] = pattern
        radius, row, column = signed(radius), signed(row), signed(column)
        if radius <= 0:
            return
        radius = min(radius, 0xC8)
        top = max(row - radius, 0)
        bottom = min(row + radius, signed(m[0x1C]))
        m[0x24], m[0x26] = top, bottom & 0xFFFF
        if bottom < top or column + radius < 0 or column - radius > signed(m[0x22]):
            return
        m[0x997C], m[0x997E] = column & 0xFFFF, row & 0xFFFF
        x, y, decision = 0, radius, 3 - 2 * radius
        while x < y:
            self.disc_edge(column, row, x, y)
            if decision < 0:
                decision += 4 * x + 5
            else:
                decision += 4 * (x - y) + 10
                y -= 1
            x += 1
        if x == y:
            self.disc_edge(column, row, x, y)
        middle = (column << 1) & 0xFFFF
        m[0x997C] = middle
        limit = m[0x22]
        left_table, right_table = m[0x28], m[0x2A]
        for index in range(top, bottom + 1):
            left = signed(m[left_table + 2 * index])
            stored = 0 if left < 0 else limit if left > signed(limit) else left
            m[left_table + 2 * index] = stored & 0xFFFF
            right = (-((left - middle) & 0xFFFF)) & 0xFFFF           # 16 bits: SUB, NEG
            right = 0 if right & 0x8000 else limit if right > signed(limit) else right
            m[right_table + 2 * index] = right & 0xFFFF
        g.fill_pattern(self.ega, m, pattern)

    def draw_effects(self):
        """C88D (via C8BE): the 8 particles of every used effect are objects at +0Ah, 18 bytes apart."""
        m = self.m
        if not m[0xA8A4]:
            return
        for index in range(0x12):
            slot = 0xA8A6 + 0x94 * index
            if m[slot]:
                for particle in range(8):
                    self.draw_object(slot + 0xA + 18 * particle)

    def draw_list(self, pointer):
        """1046: [n] then n pointers to objects."""
        m = self.m
        count = m.data[pointer]
        for index in range(count):
            self.draw_object(m[pointer + 1 + 2 * index])

    def draw_levels_absolute(self, pointer):
        """107B: like 105A but it skips the first entry and compares the absolute value of the threshold."""
        m = self.m
        count = m.data[pointer]
        for index in range(1, count):
            threshold, target = m[pointer + 1 + 4 * index], m[pointer + 3 + 4 * index]
            if abs(signed(threshold)) <= m[LEVEL]:
                self.draw_list(target)

    def draw_first_level(self, pointer):
        """10A6: the list of the first entry if its threshold is below the level."""
        m = self.m
        if m[pointer + 1] < m[LEVEL]:
            self.draw_list(m[pointer + 3])

    def draw_levels(self, pointer):
        """105A: [n] then n pairs (threshold, list): the lists whose threshold is not above the level."""
        m = self.m
        count = m.data[pointer]
        for index in range(count):
            threshold, target = m[pointer + 1 + 4 * index], m[pointer + 3 + 4 * index]
            if threshold <= m[LEVEL]:
                self.draw_list(target)


    # --- lines -------------------------------------------------------------------------------------------------
    def record(self, address, translate=True):
        """The record of a point as 62EF (62C9) makes it: integers, the outcode and the place on the screen (`sim/clip.py`)."""
        key = (address, translate, "record")
        if key not in self.cache:
            s = self.stack
            self.cache[key] = clip.transform(self.m, s[address + X], s[address + Y], s[address + Z], translate)
        return self.cache[key]

    def segment(self, first, second, translate=True):
        """6AFF for one pair of points: a line, cut by the planes of the view as the original does (`sim/clip.py`)."""
        try:
            clip.segment(self.m, g, self.ega, self.record(first, translate), self.record(second, translate))
        except ZeroDivisionError:                       # (see `paint`)
            return

    def polylines(self, pointer, count, colour_word=0):
        """6AFF: `count` segments, two point addresses each."""
        g.set_colour(self.ega, colour_word)
        for index in range(count):
            self.segment(self.m[pointer + 4 * index], self.m[pointer + 4 * index + 2])


# --- the cockpit view (the code of 0DD4-0E83) ---------------------------------------------------------------
LEVELS_BASE, PROJECTION_LISTS = 0x480E, 0x4840
SECTION_LENGTH, LOD_LENGTH = 0x14A, 0x7BC


def level_of_detail(m, si):
    """FFF: the two levels from the tables at 0814h and 0878h, by the mode `9568` and the index."""
    mode = m[0x9568]
    if mode == 2:
        m[0x956C] = m[0x956E] = 0x28
    else:
        m[0x956C] = m[(2 * mode + 4 * si + 0x814) & 0xFFFF]
        m[0x956E] = m[(2 * mode + 4 * si + 0x878) & 0xFFFF]


HIGH_CAMERA, ALONG_TABLES, OTHER_WAY_TABLES = 0xC8, (0x44D2, 0x4504), (0x4174, 0x41A6)


def draw_backward(scene, tables=OTHER_WAY_TABLES):
    """The scene when the car does not look along the track or the camera is high (the code of 0E86-0F4E): the same far lists and section, but
    with other lists (the tables `tables` = [955C] and [955E]: 4174h and 41A6h for the other way, 44D2h and 4504h for a camera above C8h) and
    the lines of 6035h."""
    m = scene.m
    m[0x955C], m[0x955E] = tables
    m.data[0x957C] = 0xFF
    section = m[0x954E] // SECTION_LENGTH
    m[0x9558] = section
    far = m[0x954E] // LOD_LENGTH
    if signed(far) <= 4 and signed(m[0x9550]) < 0x12C:
        far = (far - 5) & 0xFFFF
    far_index = (far << 1) & 0xFFFF
    m[0x955A] = far_index
    level_of_detail(m, far_index)
    first = m[(far_index + LEVELS_BASE) & 0xFFFF]
    m[LEVEL] = m[0x956C]
    scene.draw_first_level(first)
    m[LEVEL] = m[0x956E]
    scene.draw_levels(m[(far_index + 0x47AA) & 0xFFFF])
    m[LEVEL] = m[0x956C]
    scene.draw_levels_absolute(first)
    index = (section << 1) & 0xFFFF
    scene.polylines(index * 2 + 0x6035, 11)
    scene.draw_list(m[(m[0x955C] + far_index) & 0xFFFF])
    m[LEVEL] = m[0x956E]
    scene.draw_levels(m[(far_index + 0x47DC) & 0xFFFF])
    m[LEVEL] = m[0x956C]
    scene.draw_levels(m[(far_index + PROJECTION_LISTS) & 0xFFFF])
    scene.draw_list(m[(m[0x955E] + far_index) & 0xFFFF])


def draw_in_car(scene):
    """The scene of the in-car view: the far lists by level, the lines, the section and the near lists."""
    m = scene.m
    m.data[0x957C] = 0
    if signed(m[0x9546]) > HIGH_CAMERA:
        return draw_backward(scene, ALONG_TABLES)
    if (m[0x9548] - m[0x9552] + 0x2000) & 0xFFFF >= 0x4000:
        return draw_backward(scene)
    section = m[0x954E] // SECTION_LENGTH
    m[0x9558] = section
    far = m[0x954E] // LOD_LENGTH
    if signed(far) <= 4 and signed(m[0x9550]) < 0x12C:
        far = (far - 5) & 0xFFFF
    far_index = (far << 1) & 0xFFFF
    m[0x955A] = far_index
    level_of_detail(m, far_index)
    m[LEVEL] = m[0x956C]
    scene.draw_levels(m[(far_index + LEVELS_BASE) & 0xFFFF])
    index = (section << 1) & 0xFFFF
    scene.polylines(index * 2 + 0x604D, 5)
    base = 0x3ACE
    if signed(index) < 0x3C and signed(m[0x9550]) < 0x12C:
        base = 0x3A92
    scene.draw_list(m[(base + index) & 0xFFFF])
    scene.draw_levels(m[(m[0x955A] + PROJECTION_LISTS) & 0xFFFF])
    if signed(index) >= 0xE8:
        index -= 0xF0
    if signed(index) <= 0x3A:
        base = 0x3BC6 if signed(m[0x9550]) < 0x12C else 0x3C0A
        scene.draw_list(m[(base + index) & 0xFFFF])


# --- the camera (607C, with the sines and cosines of 4955) -----------------------------------------------
SINE_TABLE, VIDEO_MODE, EGA_MODE = 0xBE6, 0x264, 0x0D
CAMERA_FLAGS = 0x9922
OTHER_SCALE, EGA_SCALE = 0x5AC7, 0x44D1
WIDE_ANGLE = 0xD48


def sine_cosine(m, angle):
    """4955: (the value at the angle, the value a quarter turn on), 16384 for 1, 32 units a step."""
    index = (((angle + 0x1F) & 0xFFFF) >> 5) & 0xFFFE
    first = signed(m[SINE_TABLE + index])
    second = signed(m[SINE_TABLE + ((index + 0x600) & 0x7FF)])
    return first, second


def product(a, b):
    """imul then two shifts of the pair: the product divided by 16384, as a 16-bit number."""
    return signed((signed(a) * signed(b)) >> 14)


def set_camera(m, x, y, z, heading, pitch, roll):
    """607C: the position and the matrix from three angles (the arguments pushed at 0D5E-0D84)."""
    m[0x9924], m[0x9926], m[0x9928] = x, y, z
    m[0x9922] = m[0x992C] = pitch & 0xFFFF
    m[0x992E] = roll & 0xFFFF
    m[0x992A], m[0x9930] = sine_cosine(m, -heading & 0xFFFF)
    m[0x992E], m[0x9932] = sine_cosine(m, m[0x992E])
    m[0x992C], m[0x9948] = sine_cosine(m, m[0x992C])
    s = lambda address: signed(m[address])
    negative = -s(0x9948)
    first = product(negative, s(0x9932))
    m[0x9934] = product(first, s(0x992A))
    m[0x9936] = product(first, s(0x9930))
    second = product(negative, s(0x992E))
    m[0x9938] = product(second, s(0x992A))
    m[0x993A] = product(second, s(0x9930))
    m[0x993C] = product(s(0x992A), s(0x992C))
    m[0x9942] = product(s(0x9930), s(0x992C))
    m[0x993E] = signed(-product(s(0x9930), s(0x992E)) + s(0x9934))
    m[0x9944] = signed(product(s(0x992A), s(0x992E)) + s(0x9936))
    m[0x994A] = product(s(0x992C), s(0x9932))

    def scaled(value):
        """The value times 44D1h in the first copy, and in the second times 44D1h or 5AC7h by the mode."""
        copy = product(value, EGA_SCALE)
        return copy, copy if m.data[VIDEO_MODE] == EGA_MODE else product(value, OTHER_SCALE)

    value = signed(product(s(0x9930), s(0x9932)) + s(0x9938))
    m[0x994E], m[0x9940] = scaled(value)
    value = signed(-product(s(0x992A), s(0x9932)) + s(0x993A))
    m[0x9950], m[0x9946] = scaled(value)
    value = product(s(0x992C), s(0x992E))
    m[0x9952], m[0x994C] = scaled(value)
    old_pitch = signed(pitch)
    m[0x9922] = 0
    if abs(old_pitch) >= WIDE_ANGLE:
        m[0x9922] = 0xFFFF
        for address in (0x993C, 0x993E, 0x9940, 0x994E, 0x9942, 0x9944, 0x9946, 0x9950, 0x9948,
                        0x994A, 0x994C, 0x9952):
            m[address] = signed(m[address]) >> 1


# --- the other cars (7F8B builds the list, 83B3 and 8440 draw one car) -----------------------------------------
CARS_PREVIOUS, CARS_NEXT, PLAYER = 0x02, 0x00, 0x9A5A
CAR_ALONG, CAR_LATERAL, CAR_ANGLE, CAR_COLOURS = 0x06, 0x08, 0x0A, 0x19
CAMERA_HEADING, CAMERA_REFERENCE = 0x9548, 0x9552
DEPTH_THRESHOLDS, HEADING_THRESHOLDS, SCALE_POINTERS, COLUMN_ANGLES = 0x2527, 0x2553, 0x2513, 0x2865
RANGE = 0x7D0


def visible_cars(m):
    """7F8B: the cars ahead (by the list of the previous ones) and behind, as (distance, car, along,
    lateral, angle), the farthest first in each group, as the game keeps them at A31E."""
    ahead_limit, behind_limit = (8, 4) if signed(m[CAMERA_HEADING] - m[CAMERA_REFERENCE] + 0x4000) >= 0 else (7, 7)
    ahead, behind = [], []
    car = PLAYER
    while len(ahead) < ahead_limit:
        car = m[car + CARS_PREVIOUS]
        if car == PLAYER:
            break
        d = distance(m, PLAYER, car)
        if d >= RANGE:
            break
        ahead.append((d, car))
    car = PLAYER
    while len(behind) < behind_limit:
        car = m[car + CARS_NEXT]
        if car == PLAYER:
            break
        d = (distance(m, PLAYER, car) - 1) & 0xFFFF
        if d < 0xF830:
            break
        behind.append((d, car))
    entries = []
    for d, car in reversed(ahead):
        entries.append((d, car, m[car + CAR_ALONG], m[car + CAR_LATERAL], m[car + CAR_ANGLE]))
    for d, car in reversed(behind):
        entries.append((d, car, m[car + CAR_ALONG], m[car + CAR_LATERAL], m[car + CAR_ANGLE]))
    return entries


def listed_cars(m):
    """The cars as a list at A31E that something else made (the replay's AFBF): (distance, car, along, lateral, angle), the farthest first."""
    count, address, entries = m[0xA31E], 0xA320, []
    for _ in range(count):
        entries.append(tuple(m[address + 2 * k] for k in range(5)))
        address += 10
    return entries


class CarPoint:
    """The record of 64F3: depth, and the offsets of the sprite from the centre of the view."""
    def __init__(self, depth, column, row):
        self.depth, self.column, self.row = depth, column, row


def divide_toward_zero(number, divisor):
    quotient = abs(number) // abs(divisor)
    return -quotient if (number < 0) != (divisor < 0) else quotient


def _camera_numbers(m, x, y, z):
    """The side, the height and the depth of a point of the plane in the camera (64F3-658E)."""
    cx, di, si = signed(x - m[0x9924]), signed(y - m[0x9926]), signed(z - m[0x9928])

    def combine(addresses, shift):
        total = sum(signed(m[a]) * v for a, v in zip(addresses, (cx, di, si)))
        return signed(total >> shift)

    return (combine((0x993E, 0x9944, 0x994A), 14), combine((0x994E, 0x9950, 0x9952), 13),
            combine((0x993C, 0x9942, 0x9948), 14))


def car_point(m, x, y, z):
    """64F3: a point of the plane seen from the camera, with the matrix of 994E-9952 for the height;
    None if it is behind or too far to the side (the car is not in view)."""
    side, up, depth = _camera_numbers(m, x, y, z)
    if depth <= 0 or signed(depth << 1) <= abs(side) or signed(depth + 0x3E) <= abs(side):
        return None
    column = divide_toward_zero(side * 0xA0, depth)
    row = -divide_toward_zero(up * 0x3E, depth)
    if m[0x9922] & 1:
        depth = signed(depth << 1)
    return CarPoint(depth, column, row)


def mirror_point(m, x, y, z):
    """65DD-661F: a point behind the camera as the mirror sees it: the same test with half the side, the column
    scaled by 36 instead of 160, the row 0. None if the point is not behind or not in the mirror."""
    side, _, depth = _camera_numbers(m, x, y, z)
    if depth >= 0:
        return None
    depth = -depth
    side >>= 1
    if depth == 0 or signed(depth << 1) <= abs(side) or signed(depth + 0x3E) <= abs(side):
        return None
    column = divide_toward_zero(side * 0x24, depth)
    if m[0x9922] & 1:
        depth = signed(depth << 1)
    return CarPoint(depth, column, 0)


class MirrorSprite(tuple):
    """What to draw in a mirror: (groups, colours, column, mirror, scales)."""


MIRROR_DEPTHS, MIRROR_COLUMN_ANGLES, MIRROR_LIMIT = 0x25CF, 0x2B75, 0x320


def mirror_sprite(m, directory, car, angle, point):
    """8498-8552: the sprite of a car behind the camera for the mirrors, or None."""
    if not m.data[0x957B] & 1 or m.data[0xA51E] & 1:
        return None
    depth = point.depth
    if depth >= MIRROR_LIMIT:
        return None
    cx, address = 0, MIRROR_DEPTHS
    while True:
        value = signed(m[address])
        address += 2
        if value <= depth:
            break
        cx += 4
    if value == 0:                               # the end of the table
        cx, value, depth = 0x24, 0x33, 0x33
        address -= 2
    address -= 4
    upper = (m[address] - value) & 0xFFFF
    fraction = ((0x10 * ((depth - value) & 0xFFFF)) // upper if upper else 0) & 0xFE
    scales = m[SCALE_POINTERS + fraction]
    correction = signed(m[(MIRROR_COLUMN_ANGLES + 2 * point.column) & 0xFFFF])
    heading = ((((-(angle - m[CAMERA_HEADING])) + 0x8000) & 0xFFFF) >> 6) - correction & 0x3FF
    mirror = 0
    if heading >= 0x200:
        heading = 0x400 - heading
        mirror = 0xFFFF
    step, address = 0x3C, HEADING_THRESHOLDS
    while True:
        threshold = signed(m[address])
        address += 2
        if threshold <= heading:
            break
        step -= 4
    index = (0x10 * cx + step) // 4
    return MirrorSprite((directory[index], m[car + CAR_COLOURS], point.column, mirror, scales))


def car_sprite(m, directory, entry, mirrors=False):
    """83B3 and 8440-8497: what to draw for one car, as (groups, colours, column, row, mirror, scales),
    or None when the car is not in view. With `mirrors`, a car behind the camera gives a `MirrorSprite`."""
    _, car, along, lateral, angle = entry
    if signed(lateral) <= signed(0xDCD8):
        return None
    colours = m[car + CAR_COLOURS]
    plane.track_to_plane(m, along, lateral)
    angle = (angle + m[plane.DIRECTION]) & 0xFFFF
    point = car_point(m, m[plane.X], m[plane.Y], m[plane.HEIGHT])
    if point is None and mirrors:
        behind = mirror_point(m, m[plane.X], m[plane.Y], m[plane.HEIGHT])
        return mirror_sprite(m, directory, car, angle, behind) if behind else None
    if point is None or point.depth >= 0xFA0:
        return None
    depth = point.depth
    cx, address = 0, DEPTH_THRESHOLDS
    while True:                                  # the first threshold not above the depth
        threshold = signed(m[address])
        address += 2
        if threshold <= depth:
            break
        cx += 4
    if cx > 0x50:
        cx, threshold, depth = 0x50, 0x41, 0x41
        address -= 2
    address -= 4
    upper = (m[address] - threshold) & 0xFFFF
    fraction = ((0x10 * ((depth - threshold) & 0xFFFF)) // upper if upper else 0) & 0xFE
    scales = m[SCALE_POINTERS + fraction]
    correction = signed(m[(COLUMN_ANGLES + 2 * point.column) & 0xFFFF])
    heading = (((angle - m[CAMERA_HEADING]) & 0xFFFF) >> 6) - correction & 0x3FF
    mirror = 0
    if heading >= 0x200:
        heading = 0x400 - heading
        mirror = 0xFFFF
    step, address = 0x3C, HEADING_THRESHOLDS
    while True:
        threshold = signed(m[address])
        address += 2
        if threshold <= heading:
            break
        step -= 4
    index = (0x10 * cx + step) // 4
    return directory[index], colours, point.column, point.row, mirror, scales


FAR_DEPTHS, FAR_HEADINGS_TABLE = 0x2575, 0x258D


def far_sprite(m, directory, entry):
    """8553: what to draw for one car when the camera is high (the far set of sprites): (groups, colours, column, row, mirror, scales), or None.
    Like `car_sprite` but with 11 sizes of 32 headings, and the heading is corrected for the camera looking down (85DC-85FC)."""
    _, car, along, lateral, angle = entry
    if signed(lateral) <= signed(0xDCD8):
        return None
    colours = m[car + CAR_COLOURS]
    plane.track_to_plane(m, along, lateral)
    angle = (angle + m[plane.DIRECTION]) & 0xFFFF
    point = car_point(m, m[plane.X], m[plane.Y], m[plane.HEIGHT])
    if point is None or point.depth >= 0xFA0:
        return None
    depth, cx, address = point.depth, 0, FAR_DEPTHS
    while True:
        threshold = signed(m[address])
        address += 2
        if threshold <= depth:
            break
        cx += 4
    if cx > 0x28:
        cx, threshold, depth = 0x28, 0x19F, 0x19F
        address -= 2
    address -= 4
    upper = (m[address] - threshold) & 0xFFFF
    fraction = ((0x10 * ((depth - threshold) & 0xFFFF)) // upper if upper else 0) & 0xFE
    scales = m[SCALE_POINTERS + fraction]
    correction = signed(m[(COLUMN_ANGLES + 2 * point.column) & 0xFFFF])
    looking_down = 0 if signed(m[0x954A]) > 0 else min((-m[0x954A]) & 0xFFFF, 0x3FFF)
    scaled = (((0x3FFF - looking_down) * correction) << 2 & 0xFFFFFFFF) >> 16
    heading = (((angle - m[CAMERA_HEADING]) & 0xFFFF) >> 6) - scaled & 0x3FF
    mirror = 0
    if heading >= 0x200:
        heading = 0x400 - heading
        mirror = 0xFFFF
    step, address = 0x7C, FAR_HEADINGS_TABLE
    while True:
        threshold = signed(m[address])
        address += 2
        if threshold <= heading:
            break
        step -= 4
    return directory[cx * 8 + step // 4], colours, point.column, point.row, mirror, scales


START_ZONE, SECOND_ZONE, FIRST_LATERAL = 0x100E, 0x9074, 0x12C0
FAR_LATERAL, PIT_ALONG = 0x91AA, 0x2008
NEAR_DISTANCE = 0xC8


def car_zone(entry):
    return entry[2], signed(entry[3])


def always(entry):
    return True


def predicate(name):
    """The conditions 81D6-82C7 that choose which cars to draw at a step of the order."""
    def lateral_low(entry):
        return car_zone(entry)[1] < FIRST_LATERAL
    table = {
        "81D6": lambda e: lateral_low(e) and e[2] < START_ZONE,
        "81EE": lateral_low,
        "8202": lambda e: lateral_low(e) and START_ZONE <= e[2] < SECOND_ZONE,
        "8223": lateral_low,
        "8255": lambda e: lateral_low(e) and SECOND_ZONE < e[2],
        "826E": lambda e: not lateral_low(e),
        "82A0": lambda e: e[2] < START_ZONE,
        "82AF": lambda e: START_ZONE <= e[2] < SECOND_ZONE,
        "82C7": lambda e: SECOND_ZONE < e[2],
        "81CB": always,
    }
    return table[name]


def sort_cars(m, entries):
    """801F-80E9: the cars farther than C8h (ahead or behind) in one group, the near ones in the other,
    the near ones with the farthest first by the distance plus half the lateral difference."""
    far, near = [], []
    for entry in entries:
        d = signed(entry[0])
        (far if d > NEAR_DISTANCE or d < -NEAR_DISTANCE else near).append(entry)
    def key(entry):
        lateral = (signed(entry[3]) >> 4) - signed(m[0x9550])
        return abs(signed(entry[0])) + (abs(lateral) >> 1)
    near.sort(key=key, reverse=True)
    return far, near


def draw_sections_and_cars(scene, directory, code, stack_bytes):
    """801F-81CB: the deferred parts of the scene and the cars, in the order the game uses by the
    position along the lap (`954E`) and the lateral position (`9550`)."""
    m = scene.m
    far, near = sort_cars(m, listed_cars(m) if getattr(scene, 'replay', False) else visible_cars(m))
    along, lateral = m[0x954E], signed(m[0x9550])

    def cars(name):
        condition = predicate(name)
        for group in (far, near):
            for entry in list(group):
                if condition(entry):
                    group.remove(entry)
                    sprite = car_sprite(m, directory, entry, mirrors=True)
                    if isinstance(sprite, MirrorSprite):
                        groups, colours, column, mirror, scales = sprite
                        g.draw_mirror_shape(scene.ega, code, stack_bytes, groups, colours,
                                            column & 0xFFFF, mirror, scales)
                    elif sprite:
                        groups, colours, column, row, mirror, scales = sprite
                        g.draw_far_shape(scene.ega, code, stack_bytes, groups, colours,
                                         column & 0xFFFF, mirror, scales, row & 0xFFFF)

    first, second, third, lists = (lambda: scene.run_slot(0), lambda: scene.run_slot(2),
                                   lambda: scene.run_slot(4), scene.run_deferred)
    if along >= 0x26AC:
        order = [lists, third, second, first, "81CB"]
    elif lateral >= 0x12C:
        if along < 0xB04:
            order = ["81D6", first, "81EE", third, lists, second, "81CB"]
        elif along < 0x254E:
            order = ["8202", first, "8223"] + ([third] if along < PIT_ALONG else []) + [lists, third, second, "81CB"]
        else:
            order = ["8255", first, lists, third, second, "81CB"]
    else:
        order = ["826E"]
        if along < 0xB04:
            order += [second, third, lists, "82A0", first, "81CB"]
        elif along < 0x254E:
            order += ["82AF", second]
            if lateral < 0xE6:
                order += ([third] if along < PIT_ALONG else []) + [lists, third, first, "81CB"]
            else:
                order += [first, "81CB"] + ([third] if along < PIT_ALONG else []) + [lists, third]
        else:
            order += [second, lists, third, "82C7", first, "81CB"]
    for step in order:
        if isinstance(step, str):
            cars(step)
        else:
            step()
    for entries in (far, near):                  # whatever is left (the game draws it at the next frame)
        entries.clear()


# --- the camera of the player's car and the frame of the cockpit view -------------------------------------------
STACK_SEGMENT, LOAD_SEGMENT = 0x25A5, 0x17D


def stack_segment():
    """The stack segment of the game (the points of the scene live there), from the executable."""
    image = gamefiles.read("INDYU.EXE")
    header = struct.unpack_from("<H", image, 8)[0] * 16
    start = header + (STACK_SEGMENT - LOAD_SEGMENT) * 16
    return image[start:start + 0x10000].ljust(0x10000, b"\0")


def camera_record(m):
    """3030-3148 (the part for play): the record of the camera at 9586-9596 from the car, and the
    first words of the block 9540 that the frame uses (copied from it by the game at 0CC9)."""
    along, lateral = m[0x9592], m[0x9594]
    x, y, height, direction = m[0x95F9], m[0x95FC], m[0x95C8], m[0x95CA]
    heading = m[0x9606]
    cosine, sine = sine_cosine(m, (heading - direction) & 0xFFFF)
    sine = signed(-sine)
    across, slope = signed(m[0x95CE]), signed(m[0x95CC])
    roll = (product(across, cosine) + product(-slope, sine) + signed(m[0x960E])) & 0xFFFF
    pitch = (product(slope, cosine) + product(across, sine) + signed(m[0x960C])) & 0xFFFF
    record = {0x9586: x, 0x9588: y, 0x958A: height, 0x958C: heading, 0x958E: pitch, 0x9590: roll,
              0x9592: along, 0x9594: lateral, 0x9596: direction}
    for address, value in record.items():
        m[address] = value
        m[address - 0x44] = value               # the block 9540 as the frame copies it
    return record


def draw_far_cars(scene, far_directory, code, stack_bytes):
    """8391: the objects and the cars when the camera is high (above C8h): the slot 0, the deferred lists, the slot 2, the cars of the list at A31E in
    their order with the far set of sprites (`far_sprite`, 8553), the slot 4."""
    m = scene.m
    scene.run_slot(0)
    scene.run_deferred()
    scene.run_slot(2)
    for entry in listed_cars(m):
        sprite = far_sprite(m, far_directory, entry)
        if sprite:
            groups, colours, column, row, mirror, scales = sprite
            g.draw_far_shape(scene.ega, code, stack_bytes, groups, colours, column & 0xFFFF, mirror, scales, row & 0xFFFF)
    scene.run_slot(4)


def draw_sky(scene, code, pitch, roll):
    """0D87-0DC4: while the camera looks about level (pitch within 780h, roll within 6C0h) the sky is the disc of the driver (entry 37h, in 64ths of the
    angles); beyond that it is the two backdrop objects."""
    pitch, roll = signed(pitch & 0xFFFF), signed(roll & 0xFFFF)
    if -0x6C0 <= roll <= 0x6C0 and -0x780 <= pitch <= 0x780:
        g.sky_disc(scene.ega, scene.m, code, (pitch + 0x1F) >> 6, (roll + 0x1F) >> 6)
        return
    for backdrop in (0x6011, 0x5FED):
        scene.draw_object(backdrop)


def draw_cockpit(scene, directory, code, stack_bytes):
    """The scene of the cockpit view from the state of the car: the camera, the backdrop, the lists, the
    cars. The dashboard and the bonnet are drawn by the caller (they are not part of the scene)."""
    m = scene.m
    camera_record(m)
    m[0x9568], m.data[0x957C] = 2, 0                            # the levels of detail (the session, 9560h, is the game's own)
    m.data[0x957B] |= 1                                         # the cockpit: the mirrors are drawn
    m[0x954E], m[0x9550], m[0x9552] = m[0x9592], m[0x9594], m[0x9596]
    scene.cache.clear()
    scene.slots.clear()
    scene.deferred.clear()
    set_camera(m, m[0x9542], m[0x9544], (m[0x9546] + m[0x9570]) & 0xFFFF, m[0x9548],
               (m[0x954A] - m[0x9574]) & 0xFFFF, m[0x954C])
    draw_sky(scene, code, m[0x954A] - m[0x9574], m[0x954C])
    draw_in_car(scene)
    g.clear_mirrors(scene.ega)
    draw_sections_and_cars(scene, directory, code, stack_bytes)
    g.show_mirrors(scene.ega)
    scene.draw_effects()


def draw_replay(scene, directory, code, stack_bytes, prepared=False, far_directory=None):
    """The scene of the Instant Replay: the camera of the replay (copied from 2E78 to 9540 as 9F9C does) and the cars of its list. The bonnet and the
    dashboard of the view from the car are the caller's."""
    m = scene.m
    scene.replay = True
    if not prepared:                                            # (a state taken after 9F9C has them)
        m[0x2E78], m[0x9584] = m[0x9584], 0                      # 9F9C: the camera record to the camera block, then AFBF
        for k in range(10):
            m[0x9540 + 2 * k] = m[0x2E78 + 2 * k]
        from indy500.sim import replay_cars
        replay_cars.visible(m)
    m[0x9568], m.data[0x957C] = 2, 0
    m.data[0x957B] &= ~1
    scene.cache.clear()
    scene.slots.clear()
    scene.deferred.clear()
    set_camera(m, m[0x9542], m[0x9544], m[0x9546], m[0x9548], m[0x954A], m[0x954C])
    draw_sky(scene, code, m[0x954A], m[0x954C])
    draw_in_car(scene)
    if signed(m[0x9546]) > HIGH_CAMERA:                          # 0F94: a high camera draws the cars with the far set
        draw_far_cars(scene, far_directory, code, stack_bytes)
    else:
        draw_sections_and_cars(scene, directory, code, stack_bytes)
    scene.draw_effects()
