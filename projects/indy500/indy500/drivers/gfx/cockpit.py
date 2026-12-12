"""The cockpit: the resources in the off-screen planes, the dashboard and the TV band (52h, 55h), the hood (4Fh), the tyres and the blitter 427C."""
from .common import ROW_BYTES, TEXTURE_BASE, set_colour
from .lines import line_to, move_to
from indy500.core import archive, bitmap
from indy500.core.fixed_math import WORD

# variables of the data segment used here (the names that start with VAR_ are variables whose role is not studied)
STEERING = 0x9598
TYRE_ROWS = 0x959A                      # two bytes: the rows of the two tyres, from the travel of the wheels 2 and 3 (physics/suspension)
DAMAGE_FLAGS = 0x9853


# --- the resources the driver keeps in the off-screen planes (start-up code 02A0-0440) ------------------
RESOURCES = ((4, 0x0000, 1080), (9, 0x043A, 2080), (11, 0x0C5A, 2080))      # INDY.2 item, offset, bytes a plane


def load_resources(ega, items):
    """Put the raw pictures where the driver does: each is four planes one after the other, written
    to the same offset of the four planes of the video memory at A600h. `items` maps the number of
    the item of INDY.2 (4: the crowd, three textures of 9 rows; 9: a dashboard; 11: the band of the
    TV view) to its bytes."""
    for number, offset, size in RESOURCES:
        for plane in range(4):
            ega.planes[plane][TEXTURE_BASE + offset:TEXTURE_BASE + offset + size] = \
                items[number][plane * size:(plane + 1) * size]


# --- the dashboard and the hood (entries 52h, 55h and 4Fh) ---------------------------------------------------
DASHBOARD_OFFSET, TV_BAND_OFFSET = 0x043A, 0x0C5A         # where load_resources puts items 9 and 11


SCREEN_COPY, SCREEN_COPY_BYTES = 0x1720, 0x820            # the last 52 rows of the page


HOOD = ((0x73, 0x00), (0x65, 0x4E), (0x5D, 0x91), (0x5D, 0xAF), (0x65, 0xF1), (0x73, 0x13F))     # (row, column)


def blit_picture(ega, offset, page=0):
    """Entries 52h (the dashboard) and 55h (the band of the TV view): copy a picture of the off-screen
    planes to the last 52 rows of the page."""
    for plane in ega.planes:
        source = TEXTURE_BASE + offset
        plane[page + SCREEN_COPY:page + SCREEN_COPY + SCREEN_COPY_BYTES] = plane[source:source + SCREEN_COPY_BYTES]


def draw_hood(ega, m):
    """The white line of the bonnet that entry 4Fh draws at the end of the cockpit view (14A2-14DB)."""
    set_colour(ega, 0x0F00)
    move_to(m, *HOOD[0])
    for row, column in HOOD[1:]:
        line_to(ega, m, row, column)


# --- the tyres and the upper edge of the dashboard (entry 4Fh, 140C-1499, and the blitter 427C) --------------
VIEW_BOTTOM = 0x1720                 # offset of row 148: what 427C does not draw on


BUMP_LEFT, BUMP_RIGHT = 0x1A, 0x1B   # the sprites of a tyre that is hit (and 1Ch, 1Dh the frame after)


FASCIA_FIRST = 30                    # sprites 30-32 are INDY.2 items 5-7 (red, blue, yellow)


def load_sprites(data):
    """The sprites that the driver compiles at start-up (0380-0525), from the bytes of INDY.2: 0-29 are the
    bitmaps of item 12 (tyres, a pair for each turn of the wheels, and the hit ones), 30-32 the items 5-7."""
    sprites = bitmap.split(archive.item(data, 12))
    sprites += [bitmap.decode(archive.item(data, number)) for number in (5, 6, 7)]
    return sprites


def _packed(sprite):
    """The sprite as bytes: for each row, a list of (byte column, mask, data of the four planes); kept on the sprite."""
    if hasattr(sprite, "packed"):
        return sprite.packed
    rows = []
    for pixels in sprite.pixels:
        cells = []
        for column in range((len(pixels) + 7) >> 3):
            mask, data = 0, [0, 0, 0, 0]
            for x in range(column * 8, min(column * 8 + 8, len(pixels))):
                value, bit = pixels[x], 0x80 >> (x & 7)
                if value != sprite.number:
                    mask |= bit
                    for plane in range(4):
                        if value >> plane & 1:
                            data[plane] |= bit
            if mask:
                cells.append((column, mask, data))
        rows.append(cells)
    sprite.packed = rows
    return rows


def blit_sprite(ega, sprite, column, row, page=0):
    """427C: draw a sprite with its transparent colour at the byte column column // 8 and the page row `row`;
    the rows from 148 down are not drawn."""
    first = column >> 3
    for y, cells in enumerate(_packed(sprite)):
        offset = ((row + y) * ROW_BYTES) & WORD
        if offset >= VIEW_BOTTOM:
            break
        for cell, mask, data in cells:
            if first + cell < ROW_BYTES:
                address = page + offset + first + cell
                for plane in range(4):
                    ega.planes[plane][address] = ega.planes[plane][address] & ~mask & 0xFF | data[plane]


def draw_tyres(ega, m, sprites, state, fascia=0, page=0):
    """Entry 4Fh (140C): the two tyres and the upper edge of the dashboard. The turn of the steering
    (9598) chooses the pair of sprites, the travel of the suspension of the wheels 2 and 3 (959A, 959B) the row, and a hit
    tyre (bits 4 and 8 of 9853) shows the sprites 1Ah/1Bh the first frame and 1Ch/1Dh after.
    `state` keeps the two words the driver remembers (739A, 739C)."""
    turn = ((m[STEERING] + 0x80) >> 8) & 0xFF
    turn = turn - 256 if turn & 0x80 else turn
    index = 0x0C - (turn & ~1)
    rows = (m.data[TYRE_ROWS] + 0x76) & 0xFF, (m.data[TYRE_ROWS + 1] + 0x76) & 0xFF
    flags = m.data[DAMAGE_FLAGS]
    for side, (column, hit_flag, remembered, first, second) in enumerate(
            ((0, 4, "left", 0x1A, 0x1C), (0x108, 8, "right", 0x1B, 0x1D))):
        number, row = index + side, rows[side]
        if flags & hit_flag:
            if not state.get(remembered):
                state[remembered] = number = first
                row += 1
            else:
                number, row = second, row + 10
        else:
            state[remembered] = 0
        if 0 <= number < len(sprites):
            blit_sprite(ega, sprites[number], column, row, page)
    blit_sprite(ega, sprites[FASCIA_FIRST + fascia], 0x40, 0x84, page)
