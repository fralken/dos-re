"""The shapes of the cars in the archive INDY.2, as the game's EGA driver draws them.

A car is not a 3D model: the game has a drawing of it for every size and every heading, kept as a
short list of coloured spans that the driver paints with the EGA bit mask. A record is

    count                            number of groups
    count times:  colour, line, rows  then `rows` pairs (left, right)

`colour` is a palette index, except that 0Ch and 09h are the two colours of the car that the
caller gives (the body and the second colour); `line` is the first row of the group, with the
middle of the car on row 62, and `left` and `right` are columns, with the middle on 128. Each
following pair is the next row down. The driver draws the mirror image for the other half of the
headings (it takes its columns from a table that it reads backwards).

Two sets, each with a directory that gives where every record starts:
 * far: INDY.2 item 3 (352 offsets of 4 bytes, into item 1 loaded after it at 580h): 16 sizes
   times 22 headings, small drawings of a car seen from above.
 * near: INDY.2 item 2 (336 entries of two words: offset and the number of 16-byte units to add
   to the segment, into item 0 loaded after it at 540h): 21 sizes times 16 headings (the entry is
   size * 16 + heading), a car seen from behind and from the side as in the cockpit view; the even
   and the odd headings are the two interleaved lists (`near_records` returns them apart).
The records of both sets were checked to end exactly where the next one starts.
"""
import struct

from indy500.core import archive, gamefiles

CENTRE_COLUMN, CENTRE_ROW = 128, 62
BODY_COLOUR, SECOND_COLOUR = 0x0C, 0x09
FAR_BASE, NEAR_BASE = 0x580, 0x540
FAR_SIZES, FAR_HEADINGS, NEAR_SIZES, NEAR_HEADINGS = 16, 22, 8, 21


def parse_record(data, offset):
    """([(colour, line, [(left, right), ...]), ...], offset after the record)."""
    count, position, groups = data[offset], offset + 1, []
    for _ in range(count):
        colour, line, rows = data[position], data[position + 1], data[position + 2]
        position += 3
        groups.append((colour, line, [(data[position + 2 * k], data[position + 2 * k + 1])
                                      for k in range(rows)]))
        position += 2 * rows
    return groups, position


def far_records():
    """The 352 records of the far set, in the order of the directory."""
    archive_data = gamefiles.read("INDY.2")
    directory, data = archive.item(archive_data, 3), archive.item(archive_data, 1)
    offsets = struct.unpack(f"<{len(directory) // 4}I", directory)
    return [parse_record(data, offset - FAR_BASE)[0] for offset in offsets]


def near_records():
    """The two lists of 168 records of the near set: (first list, second list)."""
    archive_data = gamefiles.read("INDY.2")
    directory, data = archive.item(archive_data, 2), archive.item(archive_data, 0)
    words = struct.unpack(f"<{len(directory) // 2}H", directory)
    starts = [words[2 * k + 1] * 16 + words[2 * k] - NEAR_BASE for k in range(len(words) // 2)]
    records = [parse_record(data, start)[0] for start in starts]
    return records[0::2], records[1::2]


def pixels(groups, colours=None):
    """{(column, row): palette index} of a record; `colours` maps 0Ch and 09h to other indices."""
    colours = colours or {}
    result = {}
    for colour, line, rows in groups:
        colour = colours.get(colour, colour)
        for step, (left, right) in enumerate(rows):
            for column in range(left, right + 1):
                result[(column - CENTRE_COLUMN, line + step - CENTRE_ROW)] = colour
    return result


def mirrored(picture):
    return {(-column, row): colour for (column, row), colour in picture.items()}


def near_directory():
    """The 336 records of the near set in the order of the directory, which is how the game indexes
    them: the size (21 of them, from far to near) times 16 plus the heading (0 to 15, the other half
    of the headings is the mirror image)."""
    archive_data = gamefiles.read("INDY.2")
    directory, data = archive.item(archive_data, 2), archive.item(archive_data, 0)
    words = struct.unpack(f"<{len(directory) // 2}H", directory)
    starts = [words[2 * k + 1] * 16 + words[2 * k] - NEAR_BASE for k in range(len(words) // 2)]
    return [parse_record(data, start)[0] for start in starts]
