"""Look at the pictures in the game's archives.

Usage: python3 -m indy500.app.viewer [INDY.1|INDY.2]            a window to browse the items
       python3 -m indy500.app.viewer --sheet INDY.2 FIRST LAST OUT.png [COLUMNS [SCALE]]
       python3 -m indy500.app.viewer --shapes far|near|near2 OUT.png [SCALE]     the cars
       python3 -m indy500.app.viewer --dashboard OUT.png [SCALE]     INDY.2 items 8-11, as they are

Window keys: Left/Right previous/next item (Shift: ten), Tab the other archive, P palette
(grey levels, the standard EGA colours, then the three palettes of the game), +/- zoom,
Esc quit. Items that are not bitmaps show their size and first bytes. The game's data are read
from the user's own files (see CLAUDE.md) and nothing is saved except by --sheet, which writes
where it is told (use work/).
"""
import struct
import sys
import tkinter
import zlib

from indy500.sim import archive, bitmap, gamefiles, palette, shapes

EGA = ((0, 0, 0), (0, 0, 170), (0, 170, 0), (0, 170, 170), (170, 0, 0), (170, 0, 170),
       (170, 85, 0), (170, 170, 170), (85, 85, 85), (85, 85, 255), (85, 255, 85),
       (85, 255, 255), (255, 85, 85), (255, 85, 255), (255, 255, 85), (255, 255, 255))
GREY = tuple((level * 17,) * 3 for level in range(16))
PALETTES = {"grey": GREY, "ega": EGA}


def add_game_palettes():
    """The palettes of the game's own driver, if the executable is there."""
    try:
        for name, _, colours in palette.load():
            PALETTES[name] = colours[:16]
    except OSError:
        pass
BACKGROUND = (64, 64, 96)


def write_png(path, width, height, rows):
    """A PNG of 8-bit RGB rows (bytes), with the standard library only."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    raw = b"".join(b"\x00" + bytes(row) for row in rows)
    with open(path, "wb") as out:
        out.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
                  + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def picture(item, palette, scale):
    """(width, height, rows of RGB bytes) of the bitmap in an item, or None."""
    found = bitmap.decode(item)
    if not found:
        return None
    rows = []
    for row in found.pixels:
        line = bytearray()
        for pixel in row:
            line += bytes(palette[pixel]) * scale
        rows += [line] * scale
    return found.width * scale, found.height * scale, rows


def sheet(name, first, last, path, columns=6, scale=2, palette="grey"):
    data = gamefiles.read(name)
    tiles = []
    for index in range(first, min(last, archive.count(data))):
        tile = picture(archive.item(data, index), PALETTES[palette], scale)
        if tile:
            tiles.append((index, tile))
    cell_w = max(tile[0] for _, tile in tiles) + 6
    cell_h = max(tile[1] for _, tile in tiles) + 6
    lines = (len(tiles) + columns - 1) // columns
    canvas = [bytearray(bytes(BACKGROUND) * cell_w * columns) for _ in range(cell_h * lines)]
    for number, (index, (width, height, rows)) in enumerate(tiles):
        left, top = number % columns * cell_w + 3, number // columns * cell_h + 3
        for y, row in enumerate(rows):
            canvas[top + y][left * 3:(left + width) * 3] = row
    write_png(path, cell_w * columns, cell_h * lines, canvas)
    print(f"{path}: items {[index for index, _ in tiles]}")


def save_rows(rows, path, palette_name, scale):
    colours = PALETTES[palette_name]
    lines = []
    for row in rows:
        line = bytearray()
        for value in row:
            line += bytes(colours[value]) * scale
        lines += [line] * scale
    write_png(path, len(rows[0]) * scale, len(lines), lines)


def shape_sheet(kind, path, scale=3):
    """All the car shapes of a set, a row per size, a column per heading."""
    far = kind == "far"
    records = shapes.far_records() if far else shapes.near_records()[0 if kind == "near" else 1]
    sizes, headings = ((shapes.FAR_SIZES, shapes.FAR_HEADINGS) if far
                       else (shapes.NEAR_SIZES, shapes.NEAR_HEADINGS))
    half_width, up, down = (20, 24, 16) if far else (65, 55, 40)
    cell_w, cell_h = 2 * half_width + 2, up + down + 2
    colours = PALETTES["palette 1 (black background)"] if len(PALETTES) > 2 else EGA
    canvas = [bytearray(bytes(BACKGROUND) * cell_w * headings * scale) for _ in range(cell_h * sizes * scale)]
    for number, record in enumerate(records):
        left, top = number % headings * cell_w, number // headings * cell_h
        for (column, row), colour in shapes.pixels(record).items():
            x, y = left + half_width + column, top + up + row
            if 0 <= x < left + cell_w and top <= y < top + cell_h:
                for dy in range(scale):
                    line = canvas[y * scale + dy]
                    for dx in range(scale):
                        line[(x * scale + dx) * 3:(x * scale + dx) * 3 + 3] = bytes(colours[colour])
    write_png(path, cell_w * headings * scale, len(canvas), canvas)
    print(f"{path}: {len(records)} shapes, {sizes} sizes by {headings} headings")


def dashboard_picture(path, scale=2):
    """The four 1-bit pictures of INDY.2 items 8-11 side by side, white on black."""
    data = gamefiles.read("INDY.2")
    pictures = [bitmap.monochrome(archive.item(data, i)) for i in bitmap.DASHBOARD_ITEMS]
    gap = 4
    width = sum(len(rows[0]) for rows in pictures) + gap * (len(pictures) - 1)
    rows = []
    for y in range(bitmap.DASHBOARD_ROWS):
        row = []
        for number, picture in enumerate(pictures):
            row += picture[y] + ([2] * gap if number < len(pictures) - 1 else [])
        rows.append(row)
    colours = {0: (0, 0, 0), 1: (255, 255, 255), 2: BACKGROUND}
    lines = []
    for row in rows:
        line = bytearray()
        for value in row:
            line += bytes(colours[value]) * scale
        lines += [line] * scale
    write_png(path, width * scale, len(lines), lines)
    print(f"{path}: four pictures of 320x208, side by side")


class Viewer:
    def __init__(self, name):
        self.name, self.index, self.scale, self.palette = name, 0, 3, "grey"
        self.root = tkinter.Tk()
        self.root.title("Archive viewer")
        self.canvas = tkinter.Canvas(self.root, width=1000, height=700, background="#404060",
                                     highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.root.bind("<KeyPress>", self.key)
        self.load()

    def load(self):
        self.data = gamefiles.read(self.name)
        self.index = min(self.index, archive.count(self.data) - 1)
        self.draw()

    def key(self, event):
        step = 10 if event.state & 1 else 1
        name = event.keysym.lower()
        if name == "right":
            self.index = (self.index + step) % archive.count(self.data)
        elif name == "left":
            self.index = (self.index - step) % archive.count(self.data)
        elif name == "tab":
            self.name = "INDY.2" if self.name == "INDY.1" else "INDY.1"
            self.load()
        elif name == "p":
            names = list(PALETTES)
            self.palette = names[(names.index(self.palette) + 1) % len(names)]
        elif name in ("plus", "equal", "kp_add"):
            self.scale = min(self.scale + 1, 8)
        elif name in ("minus", "kp_subtract"):
            self.scale = max(self.scale - 1, 1)
        elif name == "escape":
            self.root.destroy()
            return
        self.draw()

    def draw(self):
        item = archive.item(self.data, self.index)
        self.canvas.delete("all")
        found = bitmap.decode(item)
        text = f"{self.name} item {self.index} of {archive.count(self.data)}: {len(item)} bytes"
        if found:
            text += (f"   bitmap {found.width}x{found.height}, number {found.number}, size "
                     f"{found.size}, row tails {sorted(set(found.tails[0:1]))[:1]}   palette {self.palette}")
            image = tkinter.PhotoImage(width=found.width * self.scale, height=found.height * self.scale)
            palette = PALETTES[self.palette]
            for y, row in enumerate(found.pixels):
                colours = ["#%02x%02x%02x" % palette[pixel] for pixel in row]
                line = "{" + " ".join(colour for colour in colours for _ in range(self.scale)) + "}"
                image.put(" ".join([line] * self.scale), to=(0, y * self.scale))
            self.image = image
            self.canvas.create_image(10, 40, anchor="nw", image=image)
        else:
            self.canvas.create_text(10, 40, anchor="nw", fill="white", font=("monospace", 10),
                                    text="not a bitmap. first bytes:\n" +
                                    "\n".join(item[i:i + 24].hex(" ") for i in range(0, 240, 24)))
        self.canvas.create_text(10, 10, anchor="nw", fill="white", font=("sans", 11), text=text)


def main():
    arguments = sys.argv[1:]
    if arguments and arguments[0] == "--shapes" and len(arguments) >= 3:
        add_game_palettes()
        shape_sheet(arguments[1], arguments[2], int(arguments[3]) if len(arguments) > 3 else 3)
        return
    if arguments and arguments[0] == "--dashboard" and len(arguments) >= 2:
        add_game_palettes()
        dashboard_picture(arguments[1], int(arguments[2]) if len(arguments) > 2 else 2)
        return
    if arguments and arguments[0] == "--sheet":
        if len(arguments) < 5:
            sys.exit(__doc__)
        name, first, last, path = arguments[1], int(arguments[2]), int(arguments[3]), arguments[4]
        columns = int(arguments[5]) if len(arguments) > 5 else 6
        scale = int(arguments[6]) if len(arguments) > 6 else 2
        add_game_palettes()
        sheet(name, first, last, path, columns, scale, sys.argv[-1] if sys.argv[-1] in PALETTES else "grey")
        return
    add_game_palettes()
    Viewer(arguments[0] if arguments else "INDY.1").root.mainloop()


if __name__ == "__main__":
    main()
