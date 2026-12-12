"""The full-screen pictures of the title screen (entry 79h, 450D-469B): four bands of 50 rows of 4-bit pixels.

The driver reads an item of INDY.1 (items 6 to 9 for the EGA, selected by the picture number 0 to 3) and paints it with
write mode 2 of the graphics controller, one pixel at a time through the bit mask. Only the plain variant is rebuilt (the
numbers 0 to 3) and the one that maps the colours 1 and 2 to the colours of the car's livery (numbers 4 to 9: the pictures of the victory ceremony,
entry 7Ch, INDY.2 items 142-147, 62 rows each: even numbers at row 24, odd at row 87)."""
import struct
from indy500.hardware.ega import BIT_MASK, GRAPHICS_ADDRESS, GRAPHICS_MODE, register

BAND_ADDRESSES = (0x0000, 0x07D0, 0x0FA0, 0x1770)       # where the pictures 0 to 3 start (rows 0, 50, 100, 150 of 40 bytes)
ITEMS = (6, 7, 8, 9)                                      # the items of INDY.1 (the selector words 0601h-0901h at 48B9)
ITEM_SIZE = 0x1FAC                                        # the bytes read for each (8108)
CEREMONY_ITEM, CEREMONY_SIZE = 142, 0x2744               # INDY.2 items 142-147 for the numbers 4 to 9 (the selector words 8E02h-9302h at 48B9)
CEREMONY_ADDRESSES = (0x03C0, 0x0D70)                     # rows 24 and 87 (4582: the number is even or odd)
LIVERIES = {0: (0x4, 0xC), 1: (0x8, 0x9)}                  # the colours that replace 1 and 2 by the car `348A` (4582); the yellow car (2): 6 and 0Eh
YELLOW_LIVERY = (0x6, 0xE)
HEADER = 8
ROW_BYTES = 40


def draw_picture(ega, item, number, page_offset=0, car=0):
    """Entry 79h with AX = number (0 to 3), or 7Ch with 4 to 9 (and the car `348A`, whose livery colours replace the colours 1 and 2): paint the
    picture `item` (the unpacked bytes) at the band of that number on the page that starts at `page_offset` (0 for A000, 2000h for A200)."""
    livery = None
    if number >= 4:
        livery = LIVERIES.get(car, YELLOW_LIVERY)
    ega.out(GRAPHICS_ADDRESS, 2, register(GRAPHICS_MODE, 2))                             # write mode 2: the low four bits of the data are the colour
    ega.out(GRAPHICS_ADDRESS, 1, BIT_MASK)                              # the bit mask register
    columns = (struct.unpack_from("<H", item, 0)[0] >> 3) & 0xFF
    rows = struct.unpack_from("<H", item, 2)[0] & 0xFF
    position = HEADER
    address = page_offset + (BAND_ADDRESSES[number] if number < 4 else CEREMONY_ADDRESSES[number & 1])
    for _ in range(rows):
        for _ in range(columns):
            mask = 0x80
            for byte in item[position:position + 4]:
                for colour in (byte >> 4, byte & 15):     # the high nibble is the left pixel
                    if livery and colour in (1, 2):
                        colour = livery[colour - 1]
                    ega.bit_mask = mask
                    ega.read(address)                     # loads the latches
                    ega.write(address, colour)
                    mask = (mask >> 1) | (mask << 7 & 0x80)
            position += 4
            address += 1
        address += ROW_BYTES - columns
        position += 2                                     # the two bytes after each row
    ega.out(GRAPHICS_ADDRESS, 2, register(GRAPHICS_MODE, 0))
    ega.out(GRAPHICS_ADDRESS, 2, register(BIT_MASK, 0xFF))


# --- the emblem of the main menu: INDY.2 item 13, a piece that the driver keeps in the off-screen planes (entry 5Bh with AX = 9) ---
EMBLEM_ITEM, EMBLEM_OFFSET, EMBLEM_DESTINATION, EMBLEM_COLUMNS, EMBLEM_ROWS = 13, 0x239B, 0xA35, 21, 83     # [4C00], 21 columns of 8 pixels, row 65, column 13
OFF_SCREEN = 0x6000                                       # the off-screen planes start at A600:0000


def load_emblem(ega, bitmap):
    """What the start-up of the driver does with item 13 (2EFB): the pixels as four bit planes, rows of 21 bytes one after the other, at `EMBLEM_OFFSET` of the
    off-screen planes. `bitmap` is the decoded bitmap (`core.bitmap.decode`)."""
    stride = (bitmap.width + 7) // 8
    for y, row in enumerate(bitmap.pixels):
        for b in range(stride):
            bits = [0, 0, 0, 0]
            for x in range(8 * b, min(8 * b + 8, bitmap.width)):
                for plane in range(4):
                    if row[x] >> plane & 1:
                        bits[plane] |= 0x80 >> (x & 7)
            for plane in range(4):
                ega.planes[plane][OFF_SCREEN + EMBLEM_OFFSET + y * stride + b] = bits[plane]


def draw_emblem(ega, page_offset=0):
    """Entry 5Bh with AX = 9 (2B45): copy the emblem from the off-screen planes to the page with the latches (2ED0)."""
    source, destination = OFF_SCREEN + EMBLEM_OFFSET, page_offset + EMBLEM_DESTINATION
    for _ in range(EMBLEM_ROWS):
        for plane in ega.planes:
            plane[destination:destination + EMBLEM_COLUMNS] = plane[source:source + EMBLEM_COLUMNS]
        source += EMBLEM_COLUMNS
        destination += ROW_BYTES
