"""The 3D scene of the game: the display lists drawn by their own object processors (6D6D solid polygons, 6912 lines, 6F20 points, 6EB7 patterns, the strips of the road...), with the point records of `clip` and the edges of `edges`."""
from indy500.drivers import gfx as g
from indy500.render3d import clip, edges
from indy500.render3d.car_sprites import divide_toward_zero
from indy500.render3d.common import BACKDROP, BACKDROP_LINES, CAMERA, CAMERA_FLAGS, CENTRE_COLUMN, CENTRE_ROW, COLUMNS, DASHES, DEFER_LIST, DEFER_OBJECT, LEVEL, LINES, MATRIX, PATTERN, POINT, ROWS, SESSION, SOLID, STRIPS, TEXTURED, TEXTURED_IN_RACE, TEXTURED_UNLESS_PRACTICE, X, Y, Z
from indy500.core.fixed_math import SIGN, WORD, signed
from indy500.render3d.clip import BOTTOM_ROW, RIGHT_COLUMN

# variables of the data segment used here (the names that start with VAR_ are variables whose role is not studied)
DOT_PATTERNS = 0x220C                   # the patterns of a point by its size: solid (FFFFh), then sparser
CAMERA_SECTION = 0x9558                 # the section of the track the camera is in (render3d/views.py)
DRAW_FLAGS = 0x957C
# an object of dashes (6ABC): the first section, the end of its array, the bytes of the window, the bytes a section (signed byte), the bytes a
# polyline, the colour, then the array of polylines ([n] and n + 1 point addresses each)
DASH_SECTION, DASH_END, DASH_WINDOW, DASH_STEP, DASH_SIZE, DASH_COLOUR, DASH_ARRAY = 0x00, 0x02, 0x04, 0x06, 0x07, 0x09, 0x0A
DISC_PATTERN, DISC_COLUMN, DISC_ROW = 0x997A, 0x997C, 0x997E     # the disc being drawn (6FB5): its pattern and centre (the column doubled later)
EFFECTS_USED, EFFECT_POOL, EFFECT_BYTES, EFFECT_SLOTS = 0xA8A4, 0xA8A6, 0x94, 18   # the effects of the crashes (gameplay/effects.py)
PARTICLE_OBJECT, PARTICLE_BYTES, PARTICLES = 0x0A, 18, 8     # in a slot: the object of each particle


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
            offset = (signed(x - m[CAMERA[0]]), signed(y - m[CAMERA[1]]), signed(z - m[CAMERA[2]]))
        else:
            offset = (signed(x), signed(y), signed(z))

        def combine(names, shift):
            return signed(sum(signed(m[address]) * value for address, value in zip(MATRIX[names], offset)) >> shift)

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
        first = (m[CAMERA_SECTION] - m[pointer + DASH_SECTION]) & WORD
        step = signed(m.data[pointer + DASH_STEP], 8)
        start = (signed(first & 0xFF, 8) * step + pointer + DASH_ARRAY) & WORD
        low = start
        if m.data[DRAW_FLAGS] & 1:
            low = (start - m[pointer + DASH_WINDOW]) & WORD
        end = (start + m[pointer + DASH_WINDOW]) & WORD
        if end > m[pointer + DASH_END]:
            end = m[pointer + DASH_END]
        array_start = (pointer + DASH_ARRAY) & WORD
        if array_start > low:
            low = array_start
        span = (end - low) & WORD
        if end <= low or not span:
            return
        count = (span // m.data[pointer + DASH_SIZE]) & 0xFF
        colour = m.data[pointer + DASH_COLOUR]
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
        elif processor == TEXTURED_UNLESS_PRACTICE:
            self.polygons(pointer, textured=m[SESSION] != 0)
        elif processor == TEXTURED_IN_RACE:
            self.polygons(pointer, textured=m[SESSION] == 2)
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
        return (column + centre_column) & WORD, (centre_row - up) & WORD, size & WORD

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
        self.disc(m[(DOT_PATTERNS + 2 * (word & 0xFF)) & WORD], column, row, radius)

    def disc_edge(self, column, row, x, y):
        """6F49: the left edge of the rows around the centre for the offsets (x, y) of the circle."""
        m = self.m
        left_table, last = m[g.LEFT_TABLE], m[BOTTOM_ROW]
        for offset_x, offset_y in ((x, y), (y, x)):
            for sign in (1, -1):
                index = row + sign * offset_y
                if 0 <= index <= last:
                    m[left_table + 2 * index] = column - offset_x

    def disc(self, pattern, column, row, radius):
        """6FB5: the circle by the midpoint steps into the edge tables, the right edge the mirror of the left about the column, and the fill with
        the pattern (entry 43h)."""
        m = self.m
        m[DISC_PATTERN] = pattern
        radius, row, column = signed(radius), signed(row), signed(column)
        if radius <= 0:
            return
        radius = min(radius, 200)
        top = max(row - radius, 0)
        bottom = min(row + radius, signed(m[BOTTOM_ROW]))
        m[g.FIRST_ROW], m[g.LAST_ROW] = top, bottom & WORD
        if bottom < top or column + radius < 0 or column - radius > signed(m[RIGHT_COLUMN]):
            return
        m[DISC_COLUMN], m[DISC_ROW] = column & WORD, row & WORD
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
        middle = (column << 1) & WORD
        m[DISC_COLUMN] = middle
        limit = m[RIGHT_COLUMN]
        left_table, right_table = m[g.LEFT_TABLE], m[g.RIGHT_TABLE]
        for index in range(top, bottom + 1):
            left = signed(m[left_table + 2 * index])
            stored = 0 if left < 0 else limit if left > signed(limit) else left
            m[left_table + 2 * index] = stored & WORD
            right = (-((left - middle) & WORD)) & WORD           # 16 bits: SUB, NEG
            right = 0 if right & SIGN else limit if right > signed(limit) else right
            m[right_table + 2 * index] = right & WORD
        g.fill_pattern(self.ega, m, pattern)

    def draw_effects(self):
        """C88D (via C8BE): the 8 particles of every used effect are objects at +0Ah, 18 bytes apart."""
        m = self.m
        if not m[EFFECTS_USED]:
            return
        for index in range(EFFECT_SLOTS):
            slot = EFFECT_POOL + EFFECT_BYTES * index
            if m[slot]:
                for particle in range(PARTICLES):
                    self.draw_object(slot + PARTICLE_OBJECT + PARTICLE_BYTES * particle)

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
