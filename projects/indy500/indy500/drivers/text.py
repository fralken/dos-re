from indy500.core.fixed_math import WORD
"""The text of the game: the 8x8 characters of the graphics driver (entries 1Fh, 2Bh, 31h) and the routines of the
game that print with them (5FDE a list of commands, 5F5F a time, 5F9B a number with a mask).

The cursor is in the data segment: 228h the column the line started at (bytes), 22Ah the offset of the start of
the line on the page and 22Ch the offset of the next character; a character cell is 8 rows of 40 bytes, so the
offset of the text cell (row, column) is `column + 320 * row`. A character is drawn with the bit mask equal to its
glyph over the colour of the set/reset register, and the rest of the byte comes from the latches loaded with a
byte of colour 0: the cell is opaque, on black.
"""
FONT, FIRST_CHARACTER = 0x6220, 0x1F          # in the segment of the driver: 8 bytes a character from 1Fh
CURSOR_LINE, CURSOR_START, CURSOR = 0x228, 0x22A, 0x22C
ROW_BYTES, GLYPH_ROWS = 40, 8


class Text:
    def __init__(self, ega, m, code, page=0):
        self.ega, self.m, self.code, self.page = ega, m, code, page

    def colour(self, value):
        """Entry 1Fh: the set/reset colour."""
        self.ega.set_reset = value & 0xF

    def move(self, column, row):
        """Entry 2Bh (AD3): the cursor to the text cell (row, column)."""
        m = self.m
        m[CURSOR_LINE] = column & WORD
        m[CURSOR_START] = m[CURSOR] = (column + 320 * row) & WORD

    def advance(self, count):
        """Entry 2Eh (AF1): skip count characters."""
        self.m[CURSOR] = (self.m[CURSOR] + count) & WORD

    def character(self, code):
        """Entry 31h (AF6): 0Dh a new line, 80h and above a column, else the glyph."""
        m, ega = self.m, self.ega
        if code == 0x0D:
            m[CURSOR_START] = (m[CURSOR_START] + 320) & WORD
            m[CURSOR] = m[CURSOR_START]
            return
        if code >= 0x80:
            step = (code - 0x80 - m[CURSOR_LINE]) & WORD
            m[CURSOR_START] = (m[CURSOR_START] + step) & WORD
            m[CURSOR_LINE] = (m[CURSOR_LINE] + step) & WORD
            return
        glyph = FONT + (code - FIRST_CHARACTER) * GLYPH_ROWS
        address = m[CURSOR]
        for row in range(GLYPH_ROWS):
            ega.bit_mask = self.code[glyph + row]
            ega.latch = [0, 0, 0, 0]
            ega.write((self.page + address) & WORD, 0)
            address += ROW_BYTES
        m[CURSOR] = (m[CURSOR] + 1) & WORD

    def run(self, address):
        """5FDE: the commands at `address` of the data segment up to a 0: a character from 0Dh up, 1 a move (row, column),
        2 to 0Ch a colour (the byte after)."""
        data = self.m.data
        while True:
            command = data[address]
            address += 1
            if command >= 0x0D:
                self.character(command)
            elif command == 0:
                return
            elif command == 1:
                self.move(data[address + 1], data[address])
                address += 2
            else:
                self.colour(data[address])
                address += 1

    def time(self, column, row, address):
        """5F5F: five digits m ss cc as m:ss.cc, the colon and the point are in the layout (columns 0, 2-3, 5-6)."""
        data = self.m.data
        self.move(column, row)
        self.character(data[address])
        self.move(column + 2, row)
        self.character(data[address + 1])
        self.character(data[address + 2])
        self.move(column + 5, row)
        self.character(data[address + 3])
        self.character(data[address + 4])

    def number(self, column, row, mask, value):
        """5F9B: the number printed with a mask read from the least significant digit: '#' a digit, '*' a digit or a
        blank if what is left is zero, any other character as it is; the characters come out in the opposite order."""
        data = self.m.data
        self.move(column, row)
        stack = []
        value &= WORD
        while True:
            letter = data[mask]
            mask += 1
            if letter == 0:
                break
            if letter == 0x2A and value == 0:
                stack.append(0x20)
            elif letter in (0x23, 0x2A):
                stack.append(0x30 + value % 10)
                value //= 10
            else:
                stack.append(letter)
        for letter in reversed(stack):
            self.character(letter)
