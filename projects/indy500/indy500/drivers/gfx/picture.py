"""The full-screen pictures of the title screen (entry 79h, 450D-469B): four bands of 50 rows of 4-bit pixels.

The driver reads an item of INDY.1 (items 6 to 9 for the EGA, selected by the picture number 0 to 3) and paints it with
write mode 2 of the graphics controller, one pixel at a time through the bit mask. Only the plain variant is rebuilt (the
numbers 0 to 3); the one that maps the colours 1 and 2 to the colours of a livery (numbers 4 and up) is not."""
import struct

BAND_ADDRESSES = (0x0000, 0x07D0, 0x0FA0, 0x1770)       # where the pictures 0 to 3 start (rows 0, 50, 100, 150 of 40 bytes)
ITEMS = (6, 7, 8, 9)                                      # the items of INDY.1 (the selector words 0601h-0901h at 48B9)
ITEM_SIZE = 0x1FAC                                        # the bytes read for each (8108)
HEADER = 8
ROW_BYTES = 40


def draw_picture(ega, item, number, page_offset=0):
    """Entry 79h with AX = number (0 to 3): paint the picture `item` (the unpacked bytes) at the band of that number on the page that
    starts at `page_offset` (0 for A000, 2000h for A200)."""
    ega.out(0x3CE, 2, 0x0205)                             # write mode 2: the low four bits of the data are the colour
    ega.out(0x3CE, 1, 8)                                  # the bit mask register
    columns = (struct.unpack_from("<H", item, 0)[0] >> 3) & 0xFF
    rows = struct.unpack_from("<H", item, 2)[0] & 0xFF
    position = HEADER
    address = page_offset + BAND_ADDRESSES[number]
    for _ in range(rows):
        for _ in range(columns):
            mask = 0x80
            for byte in item[position:position + 4]:
                for colour in (byte >> 4, byte & 15):     # the high nibble is the left pixel
                    ega.bit_mask = mask
                    ega.read(address)                     # loads the latches
                    ega.write(address, colour)
                    mask = (mask >> 1) | (mask << 7 & 0x80)
            position += 4
            address += 1
        address += ROW_BYTES - columns
        position += 2                                     # the two bytes after each row
    ega.out(0x3CE, 2, 0x0005)
    ega.out(0x3CE, 2, 0xFF08)
