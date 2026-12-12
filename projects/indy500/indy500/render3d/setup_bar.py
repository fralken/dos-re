"""The views that the function keys put in the status bar: the standings (F2), the settings of the car (F3 to F10) and the pit board.

The view is the item selected by the key (`9851`, copied to `9578`): 1 the standings, 2 fuel, 3-4 the wings, 5-8 the compounds, 9 the stagger, 10-13 the pressures,
14-17 the shock absorbers, 18-21 the camber, 22 the gears, 23-27 the pit board. View 0, the lap information, is in `status_bar`. For each view the original
has a routine that draws it (the table 15E0) and one that prints the values at every frame (the table 1618); here `draw` and `update` do the same.
Rebuilt from 53D7-5F5E and 5081-511C; `tests/test_setup_bar.py` compares them with the original code."""
from indy500.core.archive import item as archive_item
from indy500.core import bitmap
from indy500.core.fixed_math import SIGN, WORD, signed
from indy500.drivers.gfx import panel
from indy500.drivers.text import CURSOR, FIRST_CHARACTER, FONT, GLYPH_ROWS, ROW_BYTES, Text
from indy500.render3d.status_bar import average, minutes_text
from indy500.field.cars import COLOURS, LAP_GAP, NUMBER, TIME_GAP
from indy500.field.special import REASON

# variables of the data segment used here (the names that start with VAR_ are variables whose role is not studied)
REASON_TEXTS = 0x17DC                   # the texts of the reasons of a retirement, by the reason byte
LINE_STARTS = 0x1892                    # the text that starts each of the three lines of the standings in the race
COMPOUNDS = (0x9648, 0x966C, 0x9690, 0x96B4)        # the compound in the records of the four wheels (24h bytes apart)
PRESSURES = (0x9662, 0x9686, 0x96AA, 0x96CE)        # the pressure in the same records

SESSION, IN_BOX = 0x9560, 0x9855
QUALIFYING_SPEED = 0x3E                     # in a car record (race/laps.py)
FUEL_MASK, MPG_MASK, COUNT_MASK = 0x1757, 0x175A, 0x1776
RANK_MASK, NUMBER_MASK, QUALIFYING_MASK, TYRE_MASK = 0x1748, 0x174B, 0x1760, 0x1773
LEFT_STAGGER, RIGHT_STAGGER, CAMBER_MASK, CAMBER_NEGATIVE, GEAR_MASK = 0x1780, 0x1786, 0x178C, 0x1792, 0x1798
POSITIONS_TIMER, PRACTICE_ORDER, RACE_ORDER, FIRST_PLACE = 0x15DA, 0x9A4E, 0x9A50, 0x9857
FUEL, FUEL_LEFT, FUEL_USED, MILES = 0x9796, 0x9794, 0x9708, 0x9798
FRONT_WING, REAR_WING, STAGGER, LIT = 0x9630, 0x962C, 0x984F, 0x9853
GEARS = (0x9788, 0x9786, 0x9784, 0x9782)
CAR_ITEM = 20                                               # the little car of the standings


def load(ega, indy2, car_colour=panel.CAR_COLOUR):
    """The pieces of the views (and the little car of the standings) from the bytes of INDY.2; call before drawing, and again when the car changes (`car_colour`
    is the colour of its body). Return the little car."""
    bitmaps = {number: bitmap.decode(archive_item(indy2, number)) for number in (*(piece[0] for piece in panel.PIECES.values()), CAR_ITEM)}
    panel.load_pieces(ega, bitmaps, car_colour)
    return bitmaps[CAR_ITEM]


class BoardText(Text):
    """Entry 67h: the characters of the pit board, on the grey of the board instead of black (the latches of a byte of colour 7)."""
    def character(self, code):
        if code == 0x0D or code >= 0x80:
            super().character(code)
            return
        m, ega = self.m, self.ega
        glyph = FONT + (code - FIRST_CHARACTER) * GLYPH_ROWS
        address = m[CURSOR]
        for row in range(GLYPH_ROWS):
            ega.bit_mask = self.code[glyph + row]
            ega.latch = [0xFF, 0xFF, 0xFF, 0]
            ega.write((self.page + address) & WORD, 0)
            address += ROW_BYTES
        m[CURSOR] = m[CURSOR] + 1


class Bar:
    def __init__(self, ega, m, code, little_car, page=0):
        self.ega, self.m, self.code, self.little_car, self.page = ega, m, code, little_car, page
        self.text = Text(ega, m, code, page)

    # --- helpers -------------------------------------------------------------------------------------------------------
    def dim(self, race_too=False):
        """504A (and 5062): white if the setting can be changed now, dark grey if not (outside practice, away from the box)."""
        m = self.m
        session = m[SESSION]
        grey = session != 0 and (race_too and session == 2 or m.data[IN_BOX] != 0xFF)
        self.text.colour(8 if grey else 0xF)

    def tyres_from_front(self, side):
        m = self.m
        panel.front_tyres(self.ega, side, m[COMPOUNDS[2]], m[COMPOUNDS[3]], 0xB, 0xB, self.page)

    def tyres_from_behind(self, side):
        m = self.m
        panel.rear_tyres(self.ega, side, m[COMPOUNDS[0]], m[COMPOUNDS[1]], 0xC, 0xC, self.page)

    def lit(self, value, side, bit):
        """584F: the pressure of a tyre (blank, as zero, while its light is on)."""
        value = 0 if self.m.data[LIT] & bit else value
        self.text.colour(0xF)
        self.text.number(0xD if side else 0x14, 2, TYRE_MASK, value // 0x2A8)

    def temperature(self, column, row, value):
        self.text.number(column, row, COUNT_MASK, ((value >> 5) - 0x1CB) & WORD)

    # --- the standings (view 1) -----------------------------------------------------------------------------------------
    def standings(self):
        """53EF: three cars from the place `9857` on."""
        m, data = self.m, self.m.data
        head, link = (m[RACE_ORDER], 0x36) if m[SESSION] == 2 else (m[PRACTICE_ORDER], 0x3A)
        place = m[FIRST_PLACE]
        if place != 1:
            place -= 2 if place == 0x21 else 1
        car = head
        for _ in range(1, place):
            car = m[car + link]
        for row in range(3):
            self.line(row, place + row, car)
            if row < 2:
                car = m[car + link]

    def line(self, row, place, car):
        """546C: the car in its colours, the place, the number, and what the session shows of it."""
        m, data, text = self.m, self.m.data, self.text
        colours = m[car + COLOURS]
        panel.little_car(self.ega, self.little_car, row, colours & 0xFF, colours >> 8, self.page)
        text.colour(0xF)
        text.number(0x11, row, RANK_MASK, place)
        text.colour(0xE)
        text.number(0x14, row, NUMBER_MASK, data[car + NUMBER] & 0x7F)
        text.colour(0xF)
        if m[SESSION] != 2:
            text.number(0x1E, row, QUALIFYING_MASK, m[car + QUALIFYING_SPEED])
            return
        text.run(m[LINE_STARTS + 2 * row])
        status = data[car + REASON]                # why the car retired, if it did
        if status:
            text.run(m[REASON_TEXTS + status])
        elif place == 1:
            average(text, m, 0x1D, row, car)
        else:
            laps = data[car + LAP_GAP]
            if laps:
                mask = 0x17AE if laps > 0x63 else 0x17A2 if laps > 9 else 0x179E
                text.number(0x1D, row, mask, laps)
            else:
                text.run(0x18C2)
            minutes_text(m, m[car + TIME_GAP], 0x18BB)
            text.run(0x18B9)

    # --- the drawing of each view -----------------------------------------------------------------------------------------
    def draw(self, view):
        ega, m, text, page = self.ega, self.m, self.text, self.page
        if view == 1:
            text.run(0x1AE0)
            panel.positions(ega, page)
            self.standings()
            m[POSITIONS_TIMER] = 0x1E
        elif view == 2:                                       # 55B9: fuel
            self.dim()
            text.run(0x1B2D)
            text.colour(0xF)
            text.number(0x26, 0, FUEL_MASK, ((m[FUEL] + 0x10) & WORD) >> 5)
        elif view in (3, 4):                                  # 55E2: wings
            self.dim()
            text.run(0x1B92)
            text.run(0x1BC5 if view == 3 else 0x1BDB)
            panel.side_car(ega, page)
            panel.wing(ega, 0, m[FRONT_WING], view != 3, page)
            panel.wing(ega, 1, m[REAR_WING], view == 3, page)
            panel.aerofoils(ega, m, m[FRONT_WING], m[REAR_WING], page)
        elif view in (5, 6, 7, 8):                            # 5646: compounds
            self.dim()
            text.run(0x1BF1)
            panel.compounds_key(ega, page)
            title, side, behind, word = {8: (0x1C29, 0, False, COMPOUNDS[2]), 5: (0x1C57, 1, False, COMPOUNDS[3]),
                                         7: (0x1C85, 1, True, COMPOUNDS[0]), 6: (0x1CB3, 0, True, COMPOUNDS[1])}[view]
            text.run(title)
            (self.tyres_from_behind if behind else self.tyres_from_front)(side)
            compound = m[word]
            text.run(0x1CE1 if compound == 0 else 0x1CEC if compound == 1 else 0x1CF7)
        elif view == 9:                                       # 5718: stagger
            self.dim()
            text.run(0x1D02)
            value = signed(m[STAGGER])
            mask = RIGHT_STAGGER if value < 0 else LEFT_STAGGER
            shown = (abs(value) // 10) & 0xFF
            text.number(0x1C, 1, mask, shown)
            text.number(0x1C, 2, mask, shown)
            shift = shown // 10
            carry = shift & 1
            shift >>= 1
            left = 0xC + shift + carry if value < 0 else 0xC - shift - carry
            right = 0xC - shift if value < 0 else 0xC + shift
            panel.rear_tyres(ega, 0, m[COMPOUNDS[0]], m[COMPOUNDS[1]], left, right, page)
        elif view in (10, 11, 12, 13):                        # 578E: pressures
            self.dim()
            text.run(0x1D6A)
            title, side, behind, pressure, bit = {13: (0x1DAB, 0, False, PRESSURES[2], 4), 10: (0x1DDC, 1, False, PRESSURES[3], 8),
                                                  12: (0x1E0A, 1, True, PRESSURES[0], 1), 11: (0x1E3B, 0, True, PRESSURES[1], 2)}[view]
            text.run(title)
            (self.tyres_from_behind if behind else self.tyres_from_front)(side)
            self.lit(m[pressure], side, bit)
        elif view in (14, 15, 16, 17):                        # 587F: shock absorbers
            self.dim(race_too=True)
            text.run(0x1E6C)
            panel.shock(ega, page)
            title, side, behind, setting = {17: (0x1EAD, 0, False, 0x97FB), 14: (0x1EDC, 1, False, 0x9800),
                                            16: (0x1F08, 1, True, 0x9807), 15: (0x1F35, 0, True, 0x980C)}[view]
            text.run(title)
            (self.tyres_from_behind if behind else self.tyres_from_front)(side)
            panel.shock_mark(ega, m[setting], page)
        elif view in (18, 19, 20, 21):                        # 593E: camber
            self.dim(race_too=True)
            text.run(0x1F61)
            title, side, behind, setting = {21: (0x1FA2, 0, False, 0x97F5), 18: (0x1FD3, 1, False, 0x97F9),
                                            20: (0x2001, 1, True, 0x97ED), 19: (0x2032, 0, True, 0x97F1)}[view]
            text.run(title)
            (self.tyres_from_behind if behind else self.tyres_from_front)(side)
            text.colour(0xF)
            degrees = signed((0x100 + m[setting]) & WORD) >> 5
            low = degrees & 0xFF
            shown = signed(((low - 0x100 if low >= 0x80 else low) * 0x19) & WORD)
            mask = CAMBER_NEGATIVE if shown < 0 else CAMBER_MASK
            text.number(0xD if side else 0x14, 2, mask, abs(shown))
            panel.camber_mark(ega, m, side, degrees & WORD, page)
        elif view == 22:                                      # 5A3D: gears
            self.dim(race_too=True)
            text.run(0x2064)
            text.colour(0xF)
            for column, gear in zip((0xE, 0x14, 0x1A, 0x20), GEARS):
                text.number(column, 1, GEAR_MASK, m[gear])
        elif view >= 23:                                      # 5081: the pit board's text
            panel.board(ega, page)
            text.run(0x20C9)

    # --- what is printed at every frame -------------------------------------------------------------------------------------
    def update(self, view):
        m, text = self.m, self.text
        if view == 2:                                         # 5BA8: gallons, miles for a gallon, range
            text.colour(0xF)
            gallons = ((m[FUEL_LEFT] + 0x10) & WORD) >> 5
            text.number(0x19, 0, FUEL_MASK, gallons)
            economy = 0
            if m[MILES]:
                used = m[FUEL_USED]
                used = 0 if used & SIGN else used
                economy = (used * 0x2B // m[MILES]) & WORD
            text.number(0x16, 1, MPG_MASK, economy)
            text.number(0x19, 2, FUEL_MASK, (economy * gallons // 0xFA) & WORD)
        elif view in (5, 6, 7, 8):                            # 5C09: the temperature of a tyre
            address, column = {8: (0x96AE, 0x14), 5: (0x96D2, 0xD), 7: (0x9666, 0xD), 6: (0x968A, 0x14)}[view]
            total = ((m[address] + m[address + 4]) & WORD) >> 1
            self.temperature(column, 2, ((total + m[address + 2]) & WORD) >> 1)
        elif view in (10, 11, 12, 13):                        # 5CB7: three temperatures and the pressure
            address, pressure, side, bit = {13: (0x96AE, 0x96AA, 0, 4), 10: (0x96D2, 0x96CE, 1, 8),
                                            12: (0x9666, 0x9662, 1, 1), 11: (0x968A, 0x9686, 0, 2)}[view]
            for row in range(3):
                self.temperature(0x23, row, m[address + 2 * row])
            self.lit(m[pressure], side, bit)
        elif view in (18, 19, 20, 21):                        # 5E21
            address = {21: 0x96AE, 18: 0x96D2, 20: 0x9666, 19: 0x968A}[view]
            for row in range(3):
                self.temperature(0x23, row, m[address + 2 * row])
        elif view >= 23:                                      # 5090: the pit board
            self.board(view)

    def board(self, view):
        m = self.m
        wear = lambda address, full, step: (((full - m[address]) & WORD) // step) & 0xFF
        front = wear(0x9698, 0x352, 0x4D) << 8 | wear(0x96BC, 0x352, 0x4D)
        rear = wear(0x9650, 0x2BC, 0x3A) << 8 | wear(0x9674, 0x2BC, 0x3A)
        panel.pit_board(self.ega, m, view, front, rear, m[FUEL_LEFT], self.page)
        board = BoardText(self.ega, m, self.code, self.page)
        title = {0x17: 0x20D8, 0x18: 0x2104, 0x19: 0x2132, 0x1A: 0x2160, 0x1B: 0x218E}.get(view)
        if title:
            board.run(title)
        board.run(0x21BA)
