# 10. Graphics I: the EGA

## The problem
The screen of the game is 320 by 200 pixels, 16 colours, drawn by a **graphics card that no longer exists**. A modern program can make the same picture, but only if it knows exactly what each pixel is, and the game has no picture files to read: it draws, with its own routines, on the memory of the card.
What was the card, and how can a program that writes to it be rebuilt?

## The investigation
**The memory of an EGA is in four planes.** The 16 colours of a pixel are four bits, and each bit lives in a different plane: four separate memories, each with one bit of every pixel, at the same address. A byte of a plane holds one bit of 8 neighbouring pixels. This is why a program that touches pixels in 1989 looks so odd today:
it does not write a pixel, it writes **a byte of a plane**, and hands the card registers that decide what the write does.

Four registers matter, and they explain the driver:
- the **map mask**: which planes a write reaches;
- **set/reset**: a colour that replaces the data, so that one write gives a whole byte of the same colour in all four planes (figure, panel B);
- the **bit mask**: which of the 8 pixels of the byte change; the others keep their old value;
- the **latches**: four bytes, one per plane, loaded by every *read*. A read followed by a write with the bit mask at zero copies a byte of **all four planes in two operations**, which is how the game copies textures.

The program that models the card is small (`Ega`, 128 lines): the four planes, the registers, `read`, `write`, and a `picture` method that turns the planes into pixels. The whole drawing code of the game is then run on it.

**The driver is a second program inside the program.** The graphics driver is the second code segment of the executable, with a table of entries (a number, a routine) that the main code calls to draw: move the pen, line to, fill a polygon, fill with a texture, a sprite, a sky. It keeps its variables in the game's data segment (the pen position, the colour, the edge tables).
Each entry was rebuilt as a Python function that works on the same variables.

**Finding the pictures.** The two data files are archives (instalment 9). 175 of their 193 items turned out to be bitmaps of one layout: four words of header (width, height, two more), then rows of 4-bit pixels, high nibble first. A first viewer showed the title logo, the setup panel, 15 photographs of winning cars (grey levels) and many small sprites.
**One wrong turn is worth telling.** Items 8 to 11 were first read as the four planes of one picture, and the four blocks of each item as bands. It is the other way round: each item is a picture and its four blocks are its **planes**. Items 8 to 10 are the three dashboards (320 by 52 pixels), item 11 the band of the TV view.
What settled it was the loader in the driver, which reads the four planes of an item one after the other. The notes record the earlier reading as "wrong".

## The algorithm
![A span of a polygon, and the four planes](10-ega.svg)

### Lines and polygons
A **line** (`line_to`) is the classic Bresenham line, with one detail that comes from the hardware: pixels that fall in the same byte are written **together**, with one bit mask. A horizontal run is partial byte, then whole bytes, then partial byte.
A **polygon** (`fill_polygon`) is a list of rows: for each row the main code has written, in two tables, the column where the left edge and the right edge fall; the driver fills between them, **partial byte, run of whole bytes, partial byte** (panel A). The whole bytes are written with one repeated store; only the two ends need the bit mask.
A row is 40 bytes (320 pixels / 8); the screen starts 24 rows down in the page (our reading: the top is the status area).

### Fills with a pattern
Flat colour is not enough for grass or a crowd. The driver has two other fills:
- **A pattern** (`fill_pattern`): a 16-bit pattern word, whose low byte is used on even rows and the high byte on odd ones, so that `55AAh` is a chessboard. The effects of a crash use it: a disc thins as it ages and looks like smoke (instalment 8).
- **A texture** (`fill_textured`): its edges are dithered with the same kind of pattern, and the middle is copied from a picture that lives in the **off-screen planes** (the memory of the card beyond the screen), loaded at start from the archive. Painting copies bytes from there through the latches. The crowd is such a texture: 320 by 27 pixels, three variants of nine rows.
  The base of the texture steps by 13 (wrapping at 64) as the timer runs, which makes the crowd **shimmer with the speed** of the car.

### Cars as spans
The drawings of the cars are not 3D models. For every size and every direction, the game keeps one drawing as a list of **coloured spans** (colour, first row, number of rows, left and right column for each row), which the driver paints with the bit mask (`draw_far_shape`). Two of the colours are placeholders that the caller replaces, which is how
one drawing serves every livery. Cars facing the other way are drawn as the mirror image of the same record.

### The sky and the text
The sky (`sky_disc`) fills the viewport with sky above the horizon and ground below it, with the horizon at a row that depends on the camera pitch and **tilted** by the roll: the driver has tables of how many rows to tilt and what to write on each. The text (`Text`) uses an 8 by 8 font in the driver, drawn with the glyph as the bit mask: a character is opaque, on black, one byte per row.

### Colours that move without drawing
The most elegant trick is in the **palette**. The EGA has registers that say which of the 64 possible colours each of the 16 numbers shows. The turning tyres of the cockpit are not redrawn: the tread is drawn once with the colours 1, 2 and 3, and an entry of the driver (`colour_cycle_step`)
**permutes the three registers** at every tick of the timer. The pixels in memory do not change; what they look like does. The permutation steps once per timer tick (60 a second) above about 5 mph, so the tread flickers 20 times a second in a cycle of three: a flicker, not a pattern that moves. It was found by recording the screen of the original while driving
and noticing that the colour values of the tread changed between frames while the pixels drawn were the same, and the user confirmed it looked consistent with the speed.

## The checks
See the [interlude](checks.md). The graphics driver is checked in a way that uses the model of the card: the original routine and the rebuilt one each draw on an `Ega` and the **four planes**, plus the variables, are compared.

| Part | Unicorn | Planted errors |
|---|---|---|
| Polygon fill | 300 random cases (edge tables, memory, logical operation) | 12 of 13 across the fills and lines (the other writes a value that the colour register replaces) |
| Lines | 800 cases, planes and pen variables | |
| Texture fill | 300 cases | |
| Far cars | 200 cases, normal and mirrored | |
| Sky | **all 3,477 combinations** of pitch (-30..30) and roll (-28..28), identical in the planes | |
| Colour cycle | 300 cases of the entry that permutes the registers | |
| Text, end-of-tape wipe, loading of the textures | identical to the original (the wipe 300 random cases) | |

For the sky the test could be **exhaustive**, because it has only two inputs and both have a small range. For the wipe there is also a live check: the two pages of the card were read from the running game, and the rebuild applied to them gave the page displayed by the game, **0 of 32,000 bytes** different.

**Not covered**: the near sprites of cars (the entry that draws into a cache) are rebuilt only in part; the palette that each screen uses is partly unknown (three palettes were found, and which one a menu uses is not determined); a few pictures that come out sheared are not understood (probably slanted artwork, or another packing).
The whole screen in the running game is compared pixel by pixel in the next instalment.

## Take-aways
1. **Hardware is part of the program.** To rebuild this game's graphics one has to rebuild a card: four registers and four planes explain why the code looks as it does.
2. **A comparison needs a bounded problem.** Two inputs of small range allowed an exhaustive check of the sky; random cases cover the rest.
3. **Look for what changes, not for what is drawn.** The tyres turn because registers change, not pixels: the rebuild would never have found it by comparing pictures.

**In the code:** `indy500/hardware/ega.py` (`Ega`), `indy500/drivers/gfx/` (`lines.py`, `fill.py`, `cars.py`, `sky.py`, `timer.py`, `wipe.py`, `cockpit.py`), `indy500/drivers/text.py`, `indy500/core/bitmap.py`, `indy500/core/shapes.py`. **In the notes:** [graphics.md](../graphics.md).
