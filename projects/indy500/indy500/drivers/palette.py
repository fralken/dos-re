"""The palettes of the game's graphics driver (the second code segment of the executable).

The driver for the EGA and VGA cards (segment 0CDF, file offset 0CDF0 in the unpacked
executable) has a table of palette addresses at 6106h (three words). A palette is 89 bytes:
17 bytes for the EGA palette registers (16 colours and the border), then 24 colours of the
VGA DAC as 6-bit red, green, blue. The driver selects one with the routine at 486B: on VGA it
programs the DAC registers 0-23 from the second part, on EGA the palette registers from the
first. Palette 0 has a pale blue-grey first colour, palette 1 (the one at 610Ch, the one the driver
starts with) a black one, and palette 2 is a ramp of 16 grey levels (0 to 63, about 4.2 a step),
the one the photographs are drawn with. Which of the first two the menus, the setup panel
and the track use is not yet known.
"""
from indy500.core import gamefiles
import struct

SEGMENT_OFFSET = 0xCDF0                       # of the second code segment in the unpacked file
TABLE, COLOURS = 0x6106, 24
NAMES = ("palette 0 (pale background)", "palette 1 (black background)", "palette 2 (grey ramp)")


def segment():
    image = gamefiles.read("INDYU.EXE")
    header = struct.unpack_from("<H", image, 8)[0] * 16
    return image[header + SEGMENT_OFFSET:]


def load():
    """[(name, ega registers (17 values), vga colours (24 triples of 0-255))] for the palettes."""
    data = segment()
    result = []
    for number, name in enumerate(NAMES):
        address = struct.unpack_from("<H", data, TABLE + 2 * number)[0]
        registers = tuple(data[address:address + 17])
        colours = tuple(tuple(round(data[address + 17 + 3 * i + k] * 255 / 63) for k in range(3))
                        for i in range(COLOURS))
        result.append((name, registers, colours))
    return result
