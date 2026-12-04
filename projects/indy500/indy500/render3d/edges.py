"""The edges of the polygons of the scene as the original makes them (0000:70B4 and the routines it dispatches to, 78C9, 7893/7897).

A polygon is a list of point records (`sim/clip.py`). For each edge, 70B4 chooses a routine by the places of the two ends relative to the view: a
class of the outcode of each end (the tables at 2234 and 2214 of the data segment) added up index the table at 2254. A routine cuts the edge at the planes
of the view (the routines of `sim/clip.py`), or replaces the end by a corner of the screen, notes in `[9964]` (the left) and `[9966]` (the right) the row at
which the polygon went out of the view on that side, fills the rows between with the edge of the screen (7897: column 0, 7893: the right column, into the
two tables of columns `[28]` and `[2A]`) and walks the part of the edge that is in view (78C9, a Bresenham line that writes one column a row).
`[24]` and `[26]` are the first and the last row that was written.
"""
from indy500.render3d import clip
from indy500.core.fixed_math import signed

LEFT_TABLE, RIGHT_TABLE, FIRST_ROW, LAST_ROW = 0x28, 0x2A, 0x24, 0x26
RIGHT_COLUMN, BOTTOM_ROW = 0x22, 0x1C
NEAR_POINT, LEFT_MARK, RIGHT_MARK = 0x9962, 0x9964, 0x9966
CLASS_OF_FIRST, CLASS_OF_SECOND, ROUTINES = 0x2234, 0x2214, 0x2254

_R, _L, _U, _D = clip._right, clip._left, clip._above, clip._below


class Edges:
    def __init__(self, m):
        self.m = m
        self.bx = self.di = self.si = None
        self.al = 0
        self.near_point = None

    # --- the start of a polygon (6D6D and the others) ---------------------------------------------------------------------------------
    def start(self):
        m = self.m
        m[LAST_ROW], m[FIRST_ROW] = 0xFFFF, 0x401
        m[NEAR_POINT], m[LEFT_MARK], m[RIGHT_MARK] = 0, 0xFFFF, 0xFFFF
        self.near_point = None

    # --- the pieces that the routines are made of ---------------------------------------------------------------------------------------
    def cut(self, plane):
        """`call 6640/66D9/6770/6807`: the edge from `si` to `di` cut at a plane: the new point in `bx`; True if it is in view (ZF)."""
        self.bx = plane(self.m, self.si, self.di)
        self.al = self.bx.outcode
        return self.al == 0

    def corner(self, right, bottom):
        """7817, 7835, 7854, 7873: `bx` becomes a corner of the screen."""
        record, m = self.bx, self.m
        record.outcode, record.depth = 0, 0x1F4
        record.side = 0x1F3 if right else 0xFE0C
        record.up = 0xFE0D if bottom else 0x1F4
        record.column = m[RIGHT_COLUMN] if right else 0
        record.row = m[BOTTOM_ROW] if bottom else 0

    def fill(self, value, first, second):
        """7893 (the right column) and 7897 (column 0): the rows between `first` and `second` of one of the tables, not when they are the same."""
        m = self.m
        table = m[RIGHT_TABLE]
        if first == second:
            return
        if not signed(first) < signed(second):
            first, second = second, first
            table = m[LEFT_TABLE]
        if signed(first) < signed(m[FIRST_ROW]):
            m[FIRST_ROW] = first
        if signed(second) > signed(m[LAST_ROW]):
            m[LAST_ROW] = second
        address = (table + 2 * first) & 0xFFFF
        for _ in range((second - first + 1) & 0xFFFF):
            m[address] = value
            address = (address + 2) & 0xFFFF

    def mark(self, variable, row, with_zero, swapped=False):
        """`mov dx,row; mov cx,[variable]; mov [variable],dx; or cx,cx; js skip; call fill`: the row where the polygon went out of view is kept; if it
        was out before, the rows between are filled. `swapped`: the routines that keep the new value in CX and the old one in DX."""
        m = self.m
        old = m[variable]
        m[variable] = row & 0xFFFF
        if not old & 0x8000:
            value = 0 if with_zero else m[RIGHT_COLUMN]
            if swapped:
                self.fill(value, old, row & 0xFFFF)
            else:
                self.fill(value, row & 0xFFFF, old)

    def left(self, row, swapped=False):
        self.mark(LEFT_MARK, row, True, swapped)

    def right(self, row, swapped=False):
        self.mark(RIGHT_MARK, row, False, swapped)

    def walk(self, first, second):
        """78C9: the part of an edge in view, `first` to `second`: for each row a column in the table `[28]` (if the edge goes up) or `[2A]` (down)."""
        m = self.m
        table, ax = m[LEFT_TABLE], second.column
        bottom, dx, top = first.row, first.column, second.row
        if bottom == top:
            return
        if (bottom - top) & 0x8000:
            bottom, top = top, bottom
            ax, dx = dx, ax
            table = m[RIGHT_TABLE]
        if signed(top) < signed(m[FIRST_ROW]):
            m[FIRST_ROW] = top
        if signed(bottom) > signed(m[LAST_ROW]):
            m[LAST_ROW] = bottom
        rows = (bottom - top) & 0xFFFF
        address = (top * 2 + table) & 0xFFFF
        dx = (dx - ax) & 0xFFFF
        step = 1

        def write(value):
            nonlocal address
            m[address] = value & 0xFFFF
            address = (address + 2) & 0xFFFF

        if dx == 0:
            for _ in range(rows + 1):
                write(ax)
            return
        if dx & 0x8000:
            dx, step = (-dx) & 0xFFFF, -1
        if signed(dx) > signed(rows):                          # more columns than rows: one step a column
            count, error = dx, dx >> 1
            write(ax)
            while True:
                ax = (ax + step) & 0xFFFF
                error -= rows
                if error < 0:
                    write(ax)
                    count -= 1
                    if not count:
                        return
                    error += dx
                else:
                    count -= 1
                    if not count:
                        return
        else:                                                  # one step a row
            count, error = rows + 1, rows >> 1
            while True:
                write(ax)
                count -= 1
                if not count:
                    return
                error -= dx
                if error < 0:
                    ax = (ax + step) & 0xFFFF
                    error += rows

    # --- 70B4: the choice of the routine ------------------------------------------------------------------------------------------------------
    def edge(self, di, si):
        """70B4: the edge from the record `di` to the record `si`."""
        m = self.m
        self.di, self.si = di, si
        index = m.data[CLASS_OF_FIRST + di.outcode] + m.data[CLASS_OF_SECOND + si.outcode]
        ROUTINE_BY_ADDRESS[m[ROUTINES + 2 * index]](self)

    def near_first(self):
        """70D2: the first end is behind the camera: the edge is cut at the near plane and the part in front is done again; the cut point is
        joined to the first one that was found (`[9962]`), or kept."""
        m = self.m
        new = clip.near(m, self.si, self.di)
        self.edge(new, self.si)
        previous = self.near_point
        if previous is not None:
            return self.edge(previous, new)
        self.near_point = new
        m[NEAR_POINT] = 1

    def near(self):
        """70E9: one end is behind the camera: the edge is cut at the near plane (68A4) and the two parts are done again; the cut points are
        joined to the first one that was found (`[9962]`, a record here)."""
        m = self.m
        self.di, self.si = self.si, self.di
        new = clip.near(m, self.si, self.di)
        self.edge(self.si, new)                          # mov di,si; mov si,bx
        previous = self.near_point
        if previous is not None:
            return self.edge(new, previous)
        self.near_point = new
        m[NEAR_POINT] = 1


    def swap(self):
        """`xchg si,di`."""
        self.di, self.si = self.si, self.di

    def polygon(self, records):
        """6D6D and its relatives for one polygon: the edges from each record to the next and from the last to the first."""
        self.start()
        previous = records[0]
        for current in records[1:]:
            self.edge(previous, current)
            previous = current
        self.edge(previous, records[0])


# --- the routines, by address in the table at 2254 -------------------------------------------------------------------------------------------------
# Each is a few lines of the same pieces: cut the edge at a plane (`s.cut`, true if the new point is in view), put a corner of the screen where that
# does not help (`s.corner(right, bottom)`), note the row where the polygon left the view (`s.left`, `s.right`), then go on with a tail that cuts the
# other end and walks the edge. The names are the addresses of the original. TL, TR, BL, BR: the corners of the screen.

def TL(s): s.corner(False, False)
def TR(s): s.corner(True, False)
def BL(s): s.corner(False, True)
def BR(s): s.corner(True, True)


def nothing(s):                                                  # 7103
    return


def to_di(s, tail):
    s.di = s.bx
    return tail(s)


def next_edge(s):
    """`mov di,si; mov si,bx; jmp 78C9`: the edge from the end that stays to the new point."""
    s.di, s.si = s.si, s.bx
    s.walk(s.di, s.si)


def walk_to_bx(s):                                               # `mov di,bx; jmp 78C9` after the exchange
    s.di = s.bx
    s.walk(s.di, s.si)


# the tails (they start with the exchange of the ends: the end that is cut is then in DI)
def t76f0(s):
    s.swap()
    if not s.cut(_L) and not s.cut(_U):
        TL(s)
    walk_to_bx(s)
    s.left(s.bx.row, swapped=True)


def t7717(s):
    s.swap()
    if not s.cut(_U):
        TR(s) if s.al & 2 else TL(s)
    walk_to_bx(s)


def t772f(s):
    s.swap()
    if not s.cut(_R) and not s.cut(_U):
        TR(s)
    walk_to_bx(s)
    s.right(s.bx.row, swapped=True)


def t7756(s):
    s.swap()
    if not s.cut(_L):
        TL(s) if s.al & 4 else BL(s)
    walk_to_bx(s)
    s.left(s.bx.row, swapped=True)


def t7781(s):
    s.swap()
    s.walk(s.di, s.si)


def t7786(s):
    s.swap()
    if not s.cut(_R):
        TR(s) if s.al & 4 else BR(s)
    walk_to_bx(s)
    s.right(s.bx.row, swapped=True)


def t77b1(s):
    s.swap()
    if not s.cut(_L) and not s.cut(_D):
        BL(s)
    walk_to_bx(s)
    s.left(s.bx.row, swapped=True)


def t77d8(s):
    s.swap()
    if not s.cut(_D):
        BR(s) if s.al & 2 else BL(s)
    walk_to_bx(s)


def t77f0(s):
    s.swap()
    if not s.cut(_R) and not s.cut(_D):
        BR(s)
    walk_to_bx(s)
    s.right(s.bx.row, swapped=True)


# the ends of the polygon that are out of view on both sides: only the rows are noted
def r716e(s):
    s.left(0)
    s.right(0, swapped=True)


def r71eb(s):
    s.left(s.m[BOTTOM_ROW])
    s.right(s.m[BOTTOM_ROW], swapped=True)


def r7272(s): s.left(s.m[BOTTOM_ROW])
def r72ca(s): s.left(0)
def r73b5(s): s.left(0, swapped=True)
def r73dc(s): s.right(0, swapped=True)
def r7403(s): s.left(s.m[BOTTOM_ROW], swapped=True)
def r742b(s): s.right(s.m[BOTTOM_ROW], swapped=True)


def r74bb(s):
    s.right(0)
    s.left(0, swapped=True)


def r7538(s):
    s.right(s.m[BOTTOM_ROW])
    s.left(s.m[BOTTOM_ROW], swapped=True)


def r75bf(s): s.right(0)
def r7616(s): s.right(s.m[BOTTOM_ROW])


# the routines for the ends that are out of view on the left, then the top, the bottom, the right
def r7104(s):
    if not s.cut(_L) and not s.cut(_U):
        TL(s)
    s.left(s.bx.row)
    next_edge(s)


def r712a(s):
    if not s.cut(_U):
        if s.al & 2:
            return r716e(s)
        if not s.cut(_L):
            TL(s)
    s.left(s.bx.row)
    return to_di(s, t7786)


def r7152(s):
    if not s.cut(_L):
        return r716e(s)
    s.left(s.bx.row)
    return to_di(s, t772f)


def r7193(s):
    if not s.cut(_L):
        if s.al & 0x10:
            return r71eb(s)
        if not s.cut(_U):
            if s.al & 2:
                return r716e(s)
            TL(s)
    s.left(s.bx.row)
    return to_di(s, t77f0)


def r71bf(s):
    if not s.cut(_L):
        if s.al & 4:
            return r716e(s)
        if not s.cut(_D):
            if s.al & 2:
                return r71eb(s)
            BL(s)
    s.left(s.bx.row)
    return to_di(s, t772f)


def r7212(s):
    if not s.cut(_L):
        return r71eb(s)
    s.left(s.bx.row)
    return to_di(s, t77f0)


def r722e(s):
    if not s.cut(_D):
        if s.al & 2:
            return r71eb(s)
        if not s.cut(_L):
            BL(s)
    s.left(s.bx.row)
    return to_di(s, t7786)


def r7256(s):
    if not s.cut(_L):
        return r7272(s)
    s.left(s.bx.row)
    return to_di(s, t77d8)


def r7286(s):
    if not s.cut(_L):
        if s.al & 0x10:
            return r7272(s)
        if not s.cut(_U):
            TL(s)
    s.left(s.bx.row)
    return to_di(s, t77d8)


def r72ae(s):
    if not s.cut(_L):
        return r72ca(s)
    s.left(s.bx.row)
    return to_di(s, t7717)


def r72dd(s):
    if not s.cut(_L):
        if s.al & 4:
            return r72ca(s)
        if not s.cut(_D):
            BL(s)
    s.left(s.bx.row)
    return to_di(s, t7717)


def r7305(s):
    if not s.cut(_L):
        TL(s) if s.al & 4 else BL(s)
    s.left(s.bx.row)
    next_edge(s)


def r732f(s):
    if not s.cut(_L):
        TL(s) if s.al & 4 else BL(s)
    s.left(s.bx.row)
    return to_di(s, t7786)


def r7357(s):
    if not s.cut(_L) and not s.cut(_D):
        BL(s)
    s.left(s.bx.row)
    next_edge(s)


def r737d(s):
    if not s.cut(_U):
        TR(s) if s.al & 2 else TL(s)
    next_edge(s)


def r7395(s):
    if not s.cut(_U):
        TR(s) if s.al & 2 else TL(s)
    return to_di(s, t77d8)


def r73ab(s):
    if not s.cut(_U):
        return r73b5(s)
    return to_di(s, t7756)


def r73c8(s):
    if not s.cut(_U):
        return r73b5(s)
    return to_di(s, t77b1)


def r73d2(s):
    if not s.cut(_U):
        return r73dc(s)
    return to_di(s, t7786)


def r73ef(s):
    if not s.cut(_U):
        return r73dc(s)
    return to_di(s, t77f0)


def r73f9(s):
    if not s.cut(_D):
        return r7403(s)
    return to_di(s, t76f0)


def r7417(s):
    if not s.cut(_D):
        return r7403(s)
    return to_di(s, t7756)


def r7421(s):
    if not s.cut(_D):
        return r742b(s)
    return to_di(s, t772f)


def r743f(s):
    if not s.cut(_D):
        return r742b(s)
    return to_di(s, t7786)


def r7449(s):
    if not s.cut(_D):
        BR(s) if s.al & 2 else BL(s)
    return to_di(s, t7717)


def r745f(s):
    if not s.cut(_D):
        BR(s) if s.al & 2 else BL(s)
    next_edge(s)


def r7477(s):
    if not s.cut(_U):
        if s.al & 8:
            return r74bb(s)
        if not s.cut(_R):
            TR(s)
    s.right(s.bx.row)
    return to_di(s, t7756)


def r749f(s):
    if not s.cut(_R):
        return r74bb(s)
    s.right(s.bx.row)
    return to_di(s, t76f0)


def r74e0(s):
    if not s.cut(_R):
        if s.al & 0x10:
            return r7538(s)
        if not s.cut(_U):
            if s.al & 8:
                return r74bb(s)
            TR(s)
    s.right(s.bx.row)
    return to_di(s, t77b1)


def r750c(s):
    if not s.cut(_R):
        if s.al & 4:
            return r74bb(s)
        if not s.cut(_D):
            if s.al & 8:
                return r7538(s)
            BR(s)
    s.right(s.bx.row)
    return to_di(s, t76f0)


def r755f(s):
    if not s.cut(_R):
        return r7538(s)
    s.right(s.bx.row)
    return to_di(s, t77b1)


def r757b(s):
    if not s.cut(_D):
        if s.al & 8:
            return r7538(s)
        if not s.cut(_R):
            BR(s)
    s.right(s.bx.row)
    return to_di(s, t7756)


def r75a3(s):
    if not s.cut(_R):
        return r75bf(s)
    s.right(s.bx.row)
    return to_di(s, t7717)


def r75d2(s):
    if not s.cut(_R):
        if s.al & 4:
            return r75bf(s)
        if not s.cut(_D):
            BR(s)
    s.right(s.bx.row)
    return to_di(s, t7717)


def r75fa(s):
    if not s.cut(_R):
        return r7616(s)
    s.right(s.bx.row)
    return to_di(s, t77d8)


def r762a(s):
    if not s.cut(_R):
        if s.al & 0x10:
            return r7616(s)
        if not s.cut(_U):
            TR(s)
    s.right(s.bx.row)
    return to_di(s, t77d8)


def r7652(s):
    if not s.cut(_R) and not s.cut(_U):
        TR(s)
    s.right(s.bx.row)
    next_edge(s)


def r7678(s):
    if not s.cut(_R):
        TR(s) if s.al & 4 else BR(s)
    s.right(s.bx.row)
    return to_di(s, t7756)


def r76a0(s):
    if not s.cut(_R):
        TR(s) if s.al & 4 else BR(s)
    s.right(s.bx.row)
    next_edge(s)


def r76ca(s):
    if not s.cut(_R) and not s.cut(_D):
        BR(s)
    s.right(s.bx.row)
    next_edge(s)


ROUTINE_BY_ADDRESS = {
    0x70D2: Edges.near_first, 0x70E9: Edges.near, 0x7103: nothing, 0x7104: r7104, 0x712A: r712a, 0x7152: r7152, 0x716E: r716e, 0x7193: r7193, 0x71BF: r71bf,
    0x71EB: r71eb, 0x7212: r7212, 0x722E: r722e, 0x7256: r7256, 0x7272: r7272, 0x7286: r7286, 0x72AE: r72ae, 0x72CA: r72ca,
    0x72DD: r72dd, 0x7305: r7305, 0x732F: r732f, 0x7357: r7357, 0x737D: r737d, 0x7395: r7395, 0x73AB: r73ab, 0x73B5: r73b5,
    0x73C8: r73c8, 0x73D2: r73d2, 0x73DC: r73dc, 0x73EF: r73ef, 0x73F9: r73f9, 0x7403: r7403, 0x7417: r7417, 0x7421: r7421,
    0x742B: r742b, 0x743F: r743f, 0x7449: r7449, 0x745F: r745f, 0x7477: r7477, 0x749F: r749f, 0x74BB: r74bb, 0x74E0: r74e0,
    0x750C: r750c, 0x7538: r7538, 0x755F: r755f, 0x757B: r757b, 0x75A3: r75a3, 0x75BF: r75bf, 0x75D2: r75d2, 0x75FA: r75fa,
    0x7616: r7616, 0x762A: r762a, 0x7652: r7652, 0x7678: r7678, 0x76A0: r76a0, 0x76CA: r76ca, 0x76F0: t76f0, 0x7717: t7717,
    0x772F: t772f, 0x7756: t7756, 0x7781: t7781, 0x7786: t7786, 0x77B1: t77b1, 0x77D8: t77d8, 0x77F0: t77f0,
}
