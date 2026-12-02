"""Look at the pictures in the game's archives.

Usage: python3 -m indy500.app.viewer [INDY.1|INDY.2]            a window to browse the items
       python3 -m indy500.app.viewer --sheet INDY.2 FIRST LAST OUT.png [COLUMNS [SCALE]]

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

from indy500.sim import archive, bitmap, gamefiles, palette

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
