# Graphics: the EGA driver, the 3D scene and the cockpit

The pictures in the archives, the EGA graphics driver, the scene engine of the game (display lists, clipping, polygon edges, the sky), the cars in the scene, the dashboard and its instruments. (Index of the notes: [README.md](README.md).) The sections are in the order of the work: where one says "not yet" or "not rebuilt", a later section of the same file supersedes it.

## The pictures in the archives (`indy500/core/bitmap.py`, `indy500/frontends/platform/viewer.py`), status `hypothesized`
- 175 of the 193 items of INDY.1 and INDY.2 are bitmaps of one layout: four words (width, height,
  a number that differs from picture to picture, a size about half of the data), then the rows
  of 4-bit pixels (high nibble first, `(width + 1) // 2` bytes) each followed by one to three
  bytes that are the same in every row of a picture (a border or mask, not understood).
  INDY.1 items 6-32: the title logo and Speedway emblem in pieces (6-17), and 15 photographs of
  winning cars from 1911 on (18-32, 160x100, grey levels, so the pixel is a luminance). INDY.2
  items 5-160: the setup panel and its labels, a top view of the car, the dashboard strips,
  flags, driver figures, wheels and small sprites. The tests count the items that fit
  (`tests/test_bitmap.py`).
- Not understood: the tail bytes, the third header word (probably the colour of the border or
  the transparent colour), the palette (the driver sets it for the video adapter: the viewer
  shows grey levels or the standard EGA colours), and the pictures that come out sheared
  (INDY.2 items near 60-63, 147-150 and the wide ones 150 and up: their rows are not
  `width / 2` plus a constant, so they are probably a different packing, for instance 2 bits
  per pixel for the CGA versions). INDY.1 items 0-5 and INDY.2 items 0-4, 8-13 are code, music
  or other data.
- Palettes (`indy500/drivers/palette.py`): the EGA/VGA driver is the second code segment of the
  executable (0CDF, file offset 0CDF0 of the unpacked file), not an item of the archives (INDY.1
  item 5 is the driver of the CGA and Tandy cards, which set modes 4, 6 and 8 and the Tandy palette
  ports). It sets mode 0Dh (320x200, 16 colours, four planes) and programs a palette of 89 bytes
  (17 EGA palette registers, then 24 DAC colours of 6 bits) chosen with the routine at 486B from
  three addresses at 6106h: palette 0 (pale blue-grey background), palette 1 (black, the one the
  driver starts with and the one the setup panel, flags, car and wheels look right in) and palette
  2, a ramp of 16 greys (0 to 63) that the photographs are drawn with. The pictures that look sheared (INDY.1
  items 10-17, INDY.2 items 59-62, 110-113, 147-149) are probably artwork of slanted stripes: they
  fit the layout exactly and look the same in the three palettes.
- The cars (`indy500/core/shapes.py`, status `hypothesized`, checked only on the layout): INDY.2
  items 0-3 are the drawings of the cars, not 3D models. The game keeps one drawing for every
  size and every heading as a list of coloured spans that the EGA driver paints with the bit
  mask (driver entries 49h and 4Ch, routines 1050 and 1234 of the second code segment, the two
  halves of the headings being the mirror image of each other). A record is a count of groups;
  a group is a colour, a first row, a number of rows and a (left, right) pair of columns per row;
  colours 0Ch and 09h are the two colours the caller gives (the body and the second colour of the
  car: red and blue here). Item 3 is the directory of the far set (352 records: 16 sizes by 22
  headings, in item 1) and item 2 of the near set (336 entries of an offset and a segment
  increment, two interleaved lists of 168: 8 sizes by 21 headings, in item 0), which the game
  loads right after the directory (code 7990-7AB0, segments 9990 and 9992). The code that
  chooses the record (8440-8600) takes the angle from a table of thresholds at 2553h and the
  distance from tables at 25CFh and 2575h. All 688 records end exactly where the next one starts.
- The pictures stored as bit planes (`bitmap.planar`, `viewer --planar`, verified against the start-up
  of the driver): INDY.2 item 4 (4320 bytes) is the CROWD texture, 320x27 in four planes of 1080 bytes
  (three textures of 9 rows, at offsets 0, 360 and 720: the three fill styles); items 8, 9 and 10
  (8320 bytes) are the three DASHBOARDS, 320x52 in four planes of 2080 bytes (the round gauges with the
  lamps on the left, the round ones with the lamps on both sides as in the cockpit frames, and the flat
  LCD one with OIL and BOOST); item 11 is the band "SPEEDWAY INDY CAM" of the TV view. (The earlier
  reading of items 8-11 as the planes of one picture, and the 4 bands of 52 rows as bands, was wrong:
  the four blocks of a picture are its planes.) The driver loads items 4, 9 and 11 at start-up into
  the off-screen planes at A600h: item 4 at offset 0, 9 at 043Ah, 11 at 0C5Ah (`load_resources`,
  `test_gfx_resources.py` compares it with the original start-up run in Unicorn). With the crowd texture
  loaded, the frame oracle shows the stands with their dots, as in the live screenshot.
- The loader of the game: 0:00B3 opens the file number AL if it is not open and seeks to item AH
  (the offset tables of the files are read on opening); 0:0139 is the same with the error message;
  0:0192 reads CX bytes (unpacked) to DS:DX, up to the size of the item; 0:01A8 allocates BX paragraphs.
  The other bitmaps of INDY.2 are read and converted by the driver (403F: a compiler of pictures into
  runs and masks) into the off-screen planes and its own memory for the 2-D sprites; not rebuilt.
- Still not understood: INDY.2 item 4 (4320 bytes, almost random: entropy 7.6 of 8), 12
  (24584 bytes with a header like a bitmap's but a size that does not fit), 58, 71 (a bitmap with
  a byte too many) and INDY.2 items 13 onward that are bitmaps with a tail not understood.
- Not bitmaps: INDY.1 items 0-5 (music, four sound drivers and the CGA/Tandy driver), INDY.2
  items 0-4 (two big ones of 78386 and 27644 bytes that start `02 00 3e 01 7f 81 09 3e`, and
  three of 1344-4320 bytes: probably the 3D data of the track and the scene), 8-11 (8320 bytes
  each, 1-bit pictures or masks) and a few more. These are the next thing to read.
- `python3 -m indy500.frontends.platform.viewer` browses them (Left/Right, Tab, P palette); `--sheet` writes a
  contact sheet.

## The frames seen in play and the first attempts at the scene (status `hypothesized`)
- 107 screenshots of a session (title, credits, TV view in the demo, the quiz with a photograph of
  INDY.1 18-32, the menu, the pit, the cockpit view in practice and race, the replay with the
  cameras IN CAR, BEHIND, TV, SKY, TRACK and CRASH) show the mode 0Dh screen: a status line of 12
  rows, the scene of about 130 rows, the dashboard below. The scene is filled flat areas (sky,
  track, grass, white and yellow lines), crowd textures of dots on the grandstands and the car
  sprites of `shapes.py`; the "SPEEDWAY INDY CAM" band of the TV view is INDY.2 item 11 and the
  dashboard of the cockpit (MAP, RPM x1000, temperature, oil and fuel lamps) is the round style of
  INDY.2 item 9. The palette in play is palette 1 of `palette.py` (the sky is entry 11).
- The point transform 63EC (called only from 6F2B) subtracts the camera (`9924`, `9926`, `9928`),
  turns with the matrix `993C`-`994C` and projects: x = centre + X * factor / depth with the centre
  and factors in the driver variables 1Ah, 1Eh and 20h.
- Correction of the correction (a whole frame run in Unicorn, below): the region 6900-6F00, the
  one 6AFF belongs to, IS the scene. In one whole frame the original makes 299 calls to the video
  driver, all from 6900-6E00 except a few: entries 1Fh (65), 22h (34), 25h (60), 28h (68), 3Dh (25),
  46h (32) are the drawing primitives of the scene (polygons, spans, lines), 49h (5) the car
  sprites from 8400. The 6AFF routine draws the list of elements it is given at 604Dh/6035h
  (CX = 5 or 0Bh elements): the part I saw in the snapshot (1465 instructions) was the end of a
  frame. 63EC (transform) and 70B4 (recursive: probably the clipping of a polygon against the screen)
  are its helpers.
- The frame oracle: from a snapshot of the memory (taken live at 6AFF), the rest of the frame runs
  to the wait at 0C0A (the main loop waits for the counter `9584`, which the timer interrupt raises),
  then one more whole frame with `9584` = 1 and the camera block `9540` copied back to `9584`, the
  wait for the page flip at gfx 0619 ended by hand (the retrace does it) and the retrace bit
  of port 3DA toggled. The result, with an empty screen, is the scene of the live frame: sky with
  the clouds, track, white and yellow lines, the stand as a flat wedge; not drawn in it: the dotted
  crowd texture of the stands (probably drawn from saved pages), the status line and the dashboard
  (drawn only when they change). 7187 video writes, 7 plane pages.
- Earlier guess about 6AFF: 6AFF (called once a frame from 0E38, the main loop) is not the
  scene. It draws the dashboard: the pieces of the gauges and the needles, from a table at 604Dh
  (5 elements), and 70B4 (called 12 times from 6B00-6F12, recursive) is the line routine that
  those needles use. The scene is somewhere else; the main loop at 0CAB-0FFC calls, in this
  order, 0FFF and 105A/107B/10A6 (strips of the horizon from tables at 47AAh and 480Eh), 6AFF (the
  dashboard), 801F or 8391 (the other cars) and C88D, 9FC5 and A046.
- `indy500/tests/ega.py` models the planar video memory (map mask, set/reset, bit mask, latches,
  write modes 0-3) for a Unicorn machine. With it a memory snapshot taken live at 6AFF (640 KB
  and the registers, `work/indy500/snapshot.py`) runs the original drawing code to the
  return in 1465 instructions and 34 video writes: it works, but a longer run waits for timer
  ticks and interrupts that are not emulated.
- Live sessions: setting a breakpoint on a routine that runs many times a frame (70B4) stalled
  the MCP server of Spice86 and froze the game; use routines called once a frame (6AFF) and
  release the emulator at once afterwards.

## The EGA driver rebuilt so far (`indy500/drivers/gfx/`, `indy500/hardware/ega.py`), status `verified` against the original driver in Unicorn
- The driver (second code segment of the executable) keeps its state in the game's data segment:
  12h the page segment, 24h/26h first and last row of a polygon, 28h/2Ah the offsets of the tables of
  left and right edges (a word per row, filled by the main code), 21Ch-222h the pen (column, row,
  address in the page, pixel mask), 230h-238h the texture offsets. The screen starts 24 rows down
  (offset 3C0h) and a row is 40 bytes. The colour is the set/reset register, the edges use the
  bit mask, the bodies use `rep stosb` or a copy through the latches (bit mask 0) from textures
  that live in the off-screen planes at A600h (so the crowd, the grass and the like are textures
  loaded there at the start: still to find).
- Entries: 1Fh sets the colour (AH), 22h moves the pen (AX row, BX column), 25h draws a line to
  (AX, BX) (Bresenham: for the steep case a pixel per row, for the flat one a pixel per column,
  the pixels in the same byte one write; rows and columns apart), 28h fills a polygon from the edge
  tables, 3Dh chooses a fill style (AH = 0, 8 or other: texture offset from 236h, 234h or 232h plus
  230h, two dither colours), 46h fills with the style: dithered edges (the second colour over
  the whole partial byte, the first on a 55h/AAh pattern that alternates every row) and the
  middle copied from the texture.
- Compared (`test_gfx_fill.py` 300 cases, `test_gfx_line.py` 800, `test_gfx_texture.py` 300) on the four planes
  of the video memory, with random edge tables, memory and logical operation; the pen variables too
  for the lines. 12 of 13 planted errors detected (the other writes a value that the set/reset
  register replaces).
- Entry 49h (routines 1050 and 1152, the mirror image) draws a far car from a record of
  `shapes.py`: AL and AH are the body and second colours (record codes 0Ch and 09h), BX the column
  shift, DX < 0 the mirror image, DI the row shift, BP a pointer to the scale tables in the stack
  segment (SS:BP-1 the period of the rows that are left out, SS:BP+line-FAh how many to leave out
  first, SS:BP+line-7Dh the first row, SS:BP+2*byte a word that maps a column byte to a pixel
  offset); the columns go through the driver's tables 574Ch, 4FCCh and 538Ch, the rows through
  the table of row addresses at 4C74h. The 8 pointers to the scales are at DS:2513h (one per size).
  `draw_far_shape`, 200 cases normal and mirrored, identical (`test_gfx_sprite.py`). Entry 4Ch (1234,
  1333) is the near version: it draws into a cache of 9 bytes a row in the off-screen planes (not
  rebuilt).
- Resources of the off-screen planes (A600h): the driver's start-up code (about 02A0-0440) loads
  items of INDY.2 into the video memory through a callback of the game: items 4, 9, 11, 12 and
  others (`mov ax,0x402 ... call 4438`, the item in AH and 02 for the file in AL, the size in CX).
  (Done: see above; 4438 reads the four planes of an item one after the other.)
- (At this point of the work) not rebuilt yet: the near car sprites (4Ch: routines 1234 and 1333, they need the scale tables
  of the stack segment and of the driver), 2Bh, 31h, 37h, 40h, 43h, 4Fh, 58h, 6Dh, 70h and the
  loading of the textures. After that, the main code of the scene (6900-6F00) that builds the edge
  tables.

## The scene engine of the main code (6000-7A00 and 1046-10BA), status `hypothesized` (read when written; the engine is rebuilt in `render3d/`, see the sections below)
- The scene is a tree of DISPLAY LISTS in the data segment, all static in the executable. `1046`
  draws a list `[n] [ptr]*n`; every object starts with a word that is the address of a LIST PROCESSOR
  (`call ax`) followed by its parameters; `105A` draws the entries `[threshold, list]` whose
  threshold is not above `[9562]` (a level of detail or distance), `107B` the same with the absolute
  value, `10A6` one list. The frame code (0CAB-0FFC and the section code at 0DD4-0F51) picks the
  lists from the position along the lap (`954E` divided by 14Ah, 7BCh...) and draws the horizon
  strips, the track sections, the grandstands, the dashboard and then the cars.
- The processors, all taking AX = colour (AH) or style and a count (AL) from the first word of the
  object: 6AFF polylines (colour, then point addresses: move to the first, line to the others),
  6B9B and 6D6D polygons filled with a colour (`1F` then the edge tables and `28`), 6DD5/6DDE the same
  or textured by the session (`9560`), 6DE7 textured polygons (`3D` and `46`), 6E4F polygons with the other
  point fetch (62C9), 6EB7 polygons with the pattern fill (`40`), 6F20 points drawn as sprites, and
  6C0B the road surface strips.
- The points are records of 8 bytes in the data segment: [0] pointer to the transformed copy for
  this frame (0 when not done), [2] x, [4] y, [6] z; the addresses are in the display lists (DS:7020
  upwards). `62EF` transforms a point (subtract the camera `9924`-`9928`, matrix `993C`-`994C`,
  14-byte records from `B330`, depth +2, side +4, up +6, outcode +8 with the five bits 10h/8/4/2/1
  of the frustum, screen column +0Ah and row +0Ch with the centre and the factors in the driver
  variables 1Ah, 20h) and `607C` builds the camera and its matrix from position and angles
  (sines and cosines through 4955).
- The polygon edge clipper `70B4` takes two transformed points (SI, DI), looks up a class of
  each outcode in the tables at DS:2214 and 2234, adds them and jumps through the table at DS:2254
  to one of about 60 cases (7104-7900) that clip the edge against the screen sides with the
  interpolation helpers (6620-6900: 6640, 66D9, 6770, 6807) and add the visible part to the edge
  tables `[28]` and `[2A]` through 7786, 772F, 77F0, 7817, 7854, 7897, 78C9. The first polygon point is kept in
  `9960`, the row range in `24h`/`26h`.
- Everything that this engine calls in the driver has been rebuilt (`1Fh`, `22h`, `25h`, `28h`,
  `3Dh`, `46h`, `49h`). What is left of the scene is this engine: the display lists, the point
  transform, the clipper with its ~60 cases, 6C0B, the camera and the choice of the lists per
  frame.

## The scene drawn by the rebuild (`indy500/render3d/scene.py`), approach B: the game's geometry, its own fill
- The points are not in the data segment: `[bp+2]` is addressed through SS, so the points (8 bytes:
  cache, x, y, z; and the sprites' scale tables) live in the STACK segment (25A5h, image at SS:...),
  while the display lists and the camera are in DS. The point transform of the rebuild matches 62EF in
  all six points tried in Unicorn (including the camera matrix, whose last element 994Ch is 44D1h,
  not 4000h: a vertical scale of 1.075).
- Processors known: 6D6D solid polygons (n + 1 points each), 6DD5 and 6DDE the same, textured when the
  session `9560` is not practice (6DD5) or is the race (6DDE), 6DE7 textured, 6E4F solid with 62C9 (rotation only: the backdrop),
  6912 and 69E7 polylines (n + 1 points, 69E7 with 62C9), 6B9B a strip of quads that share an edge
  (a pointer to the points, `sub si,4` between quads); 6EB7 (pattern fill), 6F20 (points) and 6C0B
  (road surface) were not drawn yet at this point (done later, see below).
- The cockpit scene is the code of 0DD4-0E83 (`draw_in_car`): the section is `954E / 14Ah`, the far
  lists come from `480Eh` and `4840h` by level (`954E / 7BCh`), the lines from `604Dh`, the near lists
  from `3ACEh`/`3A92h` and `3C0Ah`/`3BC6h`. The graphics controller must be initialised like the
  driver does (`gfx_driver.initialise`).
- Compared with the oracle (the original frame of a live snapshot, run in Unicorn with the same
  textures): 95.9 % of the pixels of the scene viewport (124 rows) are identical with the rebuilt
  engine drawing the original lists with its own clipping and edge scan; what is missing from the
  scene: the cars, the objects 6EB7 and 6F20, the sky disc of driver entry 37h.

## The camera and the other cars of the cockpit view (`scene.py`), status `hypothesized`
- `607C` (the camera: position, the matrix from three angles through the sine table at DS:0BE6,
  flags `9922` = -1 and the matrix halved when |pitch| >= 0D48h, the factors 44D1h/5AC7h by the video
  mode) is rebuilt as `set_camera` and identical to the original in 600 random cases (`test_camera.py`).
  The arguments are those pushed at 0D5E-0D84: x, y, z = `9542`, `9544`, `9546 + 9570`, heading
  `9548`, pitch `954A - 9574`, roll `954C`; these are the first words of the block `9540`, copied
  every frame from `9584` (the record that the physics step builds at 3030-30CA from the plane
  position of the car, 9414, and the camera shake: rebuilt later as `camera_record`).
- The cars: `7F8B` builds at A31E the list of the cars to draw (the cars ahead along the `PREVIOUS`
  links, up to 8 or 7, while the lap distance is under 7D0h, and behind along the `NEXT` links);
  an entry is (distance, record, along, lateral, angle). `83B3` and `8440-8497` draw one: the
  position is the plane position of 9414, the point `64F3` (the matrix of 994E-9952 for the
  height, visible if the depth is positive and `2 * depth` and `depth + 3E` exceed the side), the
  size is the bracket of the depth in the thresholds at 2527h (21 of them), the heading the
  angle minus the camera heading, minus a correction by screen column (2B75h), cut to
  0-1FFh and mirrored beyond (thresholds at 2553h, 16 headings); the entry of the directory
  of the near set is `size * 16 + heading` (so the near set is 21 sizes of 16 headings, the
  two lists of 168 are the even and the odd headings), the scale table pointer from DS:2513h by the
  interpolation inside the bracket, and the call is entry 49h of the driver with the colours
  `[car + 19h]`, the column and row offsets of 64F3 and the mirror in DX. Not rebuilt: the order in
  which the game interleaves the cars with the lists of the section (801F-82D7, 8331-8377: the
  scene lists that the processors 8329 and 8367 defer), the cars that have just passed the camera
  (8498-8553) and the far set of the TV views (8553).
- Compared with the oracle (live snapshots run in Unicorn, the page the original drew on): 95.9 %
  and 92.2 % of the pixels of the viewport; missing from my render: the lines and shapes of the
  bonnet and the wheels (the deferred lists) and what 6EB7, 6F20 and 6C0B draw.

## The rest of the cockpit scene (`scene.py`, `gfx_driver.py`), status `hypothesized`
- More processors: 6EB7 polygons with the pattern fill (driver 40h/43h, `fill_pattern`: the current
  colour on a checkerboard, AAh on the even rows and 55h on the odd, identical to the original in
  150 cases), 6ABC a window of dashes (the dashes of the road: a base section, a limit, a window, a step
  per section, a divisor and a colour in its parameters, then the polylines of 6912), 8329 and 8367 which only
  register things to draw later (an object in one of three slots, or a list), CDF2 which does nothing.
- The order of 801F-81CB is rebuilt (`draw_sections_and_cars`): the cars of the list of 7F8B are
  split in the far ones (more than C8h ahead or behind) and the near ones (sorted farthest first by the
  distance plus half the lateral difference to the player); then, by the position along the lap
  `954E` and the lateral position `9550`, a fixed sequence of the three slots, the deferred lists and
  the cars chosen by the conditions 81D6-82C7 (by lateral position and zone of the lap: 100Eh, 9074h,
  91AAh, 2008h). The cars that are not drawn in a frame are drawn at the next one by the game.
- The loop of the conditions (82D7-8328, `car_sprites.select`) takes the far list and then the near one, calls the condition for
  each car still in it and draws the cars it takes. 8223 and 826E also clear `A51E` for each car and set it to FFh for a car they
  take before 100Eh or from 91AAh on (the stretch of the pits, `PITS_START`, `PITS_END`); the loop clears it at the end, so
  only the cars of those two steps on that stretch are left out of the mirrors. `test_car_steps.py`: 3000 cases, all ten
  conditions, the cars taken, their order, the cars left in the lists and `A51E` at each drawing identical to the original in
  Unicorn; with this the cockpit frames of the two test sets change only in rows 156-157 (the mirrors) of 5 frames of 240.
- The end of the frame: entry 4Fh draws the line of the bonnet (a polyline of 6 points in white, rows
  and columns in `gfx_driver.HOOD`) and two lamps; 52h copies the dashboard (the picture loaded at
  043Ah of the off-screen planes) to the last 52 rows of the page (offset 1720h) and 55h the band of the
  TV view; 6Dh and 70h draw small parts of the gauges.
- Compared with the oracle: 97.0 % and 96.3 % of the pixels of the viewport (and the point transform
  of 62EF/62C9 identical to the original in 1500 random cases and cameras, `test_scene_points.py`, the
  projection within a pixel). Missing at that time (all done later, see below): the status line, the needles and the lamps, the wheels at
  the sides of the dashboard (blits of 427C), the objects 6F20 (points) and 6C0B, the sky disc 37h.

## The camera of the car and the cockpit in the driving program (`camera.camera_record`, `frontends/game/cockpit.py`)
- The record of the camera at 9586-9596 for play (3030-3148) is: position x, y (`95F9`, `95FC`), height
  `95C8`, heading `9606`, pitch `958E` = slope along * cos + slope across * sin + body shake `960C` (cos and
  sin of the heading minus the direction of the track `95CA`), roll `9590` the same with the other
  slope and `960E`, then along `9592`, lateral `9594` and the direction of the track. The frame
  copies it to 9540 (`camera_record` writes both) and `draw_cockpit` takes the camera from there
  (`9570` and `9574` shift the eye, 0 in this view). The pitch and the roll are identical to the original
  in 1500 random cases (`test_camera_record.py`).
- The driver's variables in the data segment (the size of the view, the edge tables, the offsets of
  the textures, mode 0Dh) are put by `gfx_driver.initialise_memory`; the offset of the textures
  grows by 13 (modulo 64) every frame, which makes the crowd shimmer.
- `indy500/frontends/game/cockpit.py` draws a frame in about 20 ms (the whole view with the video model in Python)
  and 40 ms with the window; the key V of `drive.py` shows it in place of the view from above. What
  the view lacks: the status line, the needles, the lamps and the wheels at the sides of the
  dashboard, the sky disc, the TV and the other cameras.



## The cockpit against the original frame (`tests/cockpit_oracle.py`)
- The five live snapshots (`work/indy500/snap/`, taken at 6AFF in a race) give the oracle: the rest of the frame and one whole frame of the original run in
  Unicorn; `Cockpit.render` draws the memory at the start of that frame and the pages are compared where the original wrote. Result: the scene (rows
  24-147, about 34 000 pixels in each snapshot) identical in all five, and what the original redrew of the bar and the dashboard identical too (2 pixels
  of a needle in one: the byte was written through the bit mask, the measure counts the whole byte).
- Left out: the rectangles of the tyres and of the upper edge of the dashboard. 427C draws a sprite in two passes: the edges pixel by pixel from the
  main memory (segment `[DS:2]`), then the solid runs copied in write mode 1 (`rep movsb`) from the off-screen memory at A600h, where the count of the
  runs, their skips and lengths are too; the driver puts them there at its start (0380-0525) and a snapshot of the main memory does not have them. Against
  the screenshots of the snapshots the three sprites are identical (the colours 1-3 of the tread taken as one: they turn in the palette), with one
  snapshot whose screen shows the tyre a row lower (the frame before: the suspension moved). The bar is identical to the screenshots but for the digits
  of the running time; the flag is drawn only when it changes, so a new `Cockpit` on a memory where it was shown leaves it out (the program keeps one).
- Earlier results (95.9 %, 97 %, 96.3 %) were before the exact lines, polygons, edges and sky disc.

## The tyres and the upper edge of the dashboard (`gfx_driver.draw_tyres`)
- The driver compiles 33 sprites at start-up (0380-0525): 0-29 are the 30 bitmaps stored one after the other in
  INDY.2 item 12 (`bitmap.split`), 30-32 are items 5, 6 and 7 (the 189x16 upper edge of the dashboard, red, blue and
  yellow; the colour is chosen by 73h/BE26 from the car's colour, `[7398]`). The bonnet entry 4Fh (140C) draws, after the needles
  and before the white line of the bonnet: the left tyre at column 0 and the right at column 264 (the sprites
  `12 - (turn & ~1)` and the next one, where turn is the high byte of the steering `9598` + 80h), at the row
  `76h + ` the low / high byte of the gauge `959A`; a tyre that is hit (bit 4 / 8 of `9853`) is the sprite 1Ah / 1Bh with
  the row + 1 the first frame, then 1Ch / 1Dh with the row + 10; then the edge of the dashboard at column 64, row 132.
- 427C draws a sprite with its transparent colour at a byte column; rows from 148 are not drawn. The rebuild draws pixels
  directly (the original compiles runs and masks); checked by eye against the frame, not against the bytes of the original.
- The car chooses the dashboard and the edge: `348Ah` (the gearing, 0-2) is the number given to 73h, which loads INDY.2 item
  8 + k (red analogue dials / blue / yellow with a digital display) and uses the sprite 30 + k (item 5 + k). The cockpit
  follows `m[348Ah]` (`Cockpit.set_colour`).
- Not found yet: the turning of the tyres. INDY.2 items 28-45 (18 sprites of 16x24, tread) match the corners of the dashboard at
  column 0, row 176 (about 70% of the pixels) so they are probably the frames of that animation, but nothing in the main code
  or the driver loads or draws them (the driver's 427C is only called by 4Fh).

## The mirrors (`scene.mirror_point`, `mirror_sprite`, `gfx_driver.draw_mirror_shape`)
- The two mirrors at the sides of the dashboard (rows 154-164, 40 pixels wide each) show a buffer of 11 rows of 9 bytes in
  the off-screen planes (at A600:4D70h: the driver reads the address from `[DS:0246]` at its start-up, value read in the running game; it was 1500h in the first version, which overwrote the picture of the pit board: seen as five wrong rows at the top of the board): entry 6Dh clears it (two rows of sky, colour 0Bh, then road, 07h), the cars behind the camera
  are drawn into it by entry 4Ch (like 49h but with the tables 5998h/5A70h/5B48h and nine bytes a row), and 70h copies the
  first five bytes of each row to the left mirror and the last five (the middle byte is in both) to the right one. The frame
  does them around the cars of 801F (0F58-0F60), only in the cockpit view (bit 0 of `957B`, which `draw_cockpit` sets).
- 64F3 returns CF for a point behind the camera (depth <= 0): 65DD-661F negates the depth, halves the side, applies the
  same visibility test, scales the column by 36 instead of 160 and puts the row at 0; the car is a mirror car if its depth is
  < 320h and `A51E` bit 0 is clear (see the loop of the conditions above). 8498-8552 chooses the sprite as for a near car, with the thresholds at 25CFh, the
  column corrections at 2B75h and the heading turned by 180 degrees.
- Tests: `test_mirror_sprite.py` (the choice, 184 cases against the original in Unicorn) and `test_gfx_mirror.py` (6Dh, 4Ch and 70h,
  identical planes). The frame has not been compared with a frame of the original with cars behind.

## The status bar (`drivers/text.py`, `render3d/status_bar.py`)
- The 24 rows at the top of the screen are text of 8x8 characters: driver 1Fh sets the colour, 2Bh puts the cursor at the cell (row, column)
  (the offset is `column + 320 * row`) and 31h draws a glyph (the font is at 6220h of the driver, from character 1Fh) with the bit mask
  equal to the glyph over the latches of a black byte: opaque cells. 0Dh is a new line, 80h and above a column. `test_gfx_text.py`: identical.
- The game prints with lists of commands (5FDE: 1 move row, column; 2-0Ch colour; 0Dh and above a character; 0 the end), times
  `m ss cc` (5F5F) and numbers with a mask read from the least significant digit (5F9B). 4E4C prints the title of the session (`9560`:
  PRACTICE, QUALIFY, RACE) and the lap information of 511D (practice: BEST, LAST, speeds, laps; qualifying: AVG, LAST; race: laps, gaps, position);
  the lap time (CURR) and the race position are reprinted every frame by 5A8E. The original prints only what changed and copies the rows
  from one page to the other; the rebuild prints everything each frame. Compared with a screenshot of the original in practice, the text
  is identical; what differed at that time was the pair of crossed flags at the left (drawn later: see the flag below).
- `9560` is the session, not a property of the view: `draw_cockpit` used to set it to 2, which turned a practice into a race for the
  rules of the rebuild; it does not any more (the scene reads it to decide which polygons are textured).

## The messages of the events (`core/messages.py`, `status_bar.messages`)
- 4F52 records an event (BX, the number that the rebuilt routines return as `("event", n)`): it clears the timers of the urgent messages 04h-14h and
  sets its own, in the table of two words at `1650` (the timer, the text), to 180 ticks (300 from 18h, 3600 for 28h). The texts: 0 PAUSED, 04h CRUISE OFF,
  08h CRUISE ON, 0Ch SOUND ON, 10h SOUND OFF, 14h SOUND LOW, 18h YOU WON!, 1Ch NO FUEL, 20h ENG BLEW, 24h TIRE BLEW, 28h PRESS ESC; all at row 1, column 3
  of the bar, in white.
- 4F84-5049, at the end of each frame (A046; not in the demo, `0272` = 1) and in the key loop of the menus (B4CB): the timer of the message shown (`167C`)
  goes down by the ticks of the game's timer (`9865`, 60 a second) since the last call (`167E`); an urgent message is shown first, then PAUSED while
  the game is paused (`986D` bit 0; it is blank when bit 5 of the ticks is clear, so it blinks), then the others, which stay until their time is over.
  When a message or the pause ends (`986D` bit 3, set by the pause key 3811), the blank text `1688` is printed twice (`1680`: once for each page).
- The pause key (3811; P while driving, P in the replay at A7C0): 4F52 with 0, bit 0 of `986D` turns; a pause clears `96FE` and stops the cars' sounds
  (C5B2), its end starts them (C540) and sets bit 3.
- `tests/test_messages.py`: 3000 cases of the three routines, whole data segment and the text printed identical to the original in Unicorn (5FDE, C5B2 and
  C540 replaced by `ret`); planted errors in the blinking, the blanks, the length of a message and the order of the pause are found. `test_replay_play`
  now presses P too (500 cases identical).
- In the program: the events of a step are recorded, the cockpit and the replay print the message after the bar (the rebuild draws the whole bar again
  at each frame, so the lap information comes back as soon as the message is blank; the original prints only what changed: whether it leaves the place
  blank was not seen); the view from above shows the same texts. P pauses the driving (3811: the steps wait, the cars' sounds stop; the practice on the straight of the
  programs moved to O), Ctrl+S changes the sound (`sound.md`).
- In the menus: each turn of their key loop (B4CB) calls 4F84, so the messages are printed at row 1, column 3 over the black screen; Ctrl+S works there
  too (B51E: C368, then B529-B577: if Setup is open, its mark and its selection go to the option in force and the items are drawn again, B475;
  `screens.sound_key`, compared in `test_messages`: the whole data segment and where the original goes on, the drawing or the loop). The Setup item
  (C32D) posts one message for each press of C368; the last one is the one left (4F52 clears the other urgent timers), so the program posts only it.
  The pause of the driving is not seen in the menus of the program (they have a memory of their own).

## The views of the function keys in the status bar (`render3d/setup_bar.py`, `drivers/gfx/panel.py`)
- The key selects an item (`9851`), copied at every frame to the view `9578` (0CDB). 4E4C prints the title (PRACTICE, QUALIFY, RACE) and calls the routine of the view in the table at `15E0`; 4E7C calls at every frame the one in the table at `1618`. Views: 0 lap information (`status_bar`), 1 standings (F2, 53D7), 2 fuel (F3, 55B9/5BA8), 3-4 wings (F4, 55E2), 5-8 compounds (F5, 5646/5C09), 9 stagger (F6, 5718), 10-13 pressures (F7, 578E/5CB7), 14-17 shock absorbers (F8, 587F), 18-21 camber (F9, 593E/5E21), 22 gears (F10, 5A3D), 23-27 the pit board (5081/5090).
- Settings that cannot be changed now are written in dark grey (504A, 5062): outside practice away from the box, and for shocks, camber and gears always in a race.
- **The driver**: entry 5Bh (AX = 0-8) and entry 5Eh (AX = 0-4). At start-up the driver converts INDY.2 items 21, 20, 18, 17, 16, 15 (the colours 12 and 13 of the cars become 9), 19 and 14 into the off-screen planes (`cs:4BF0`-`4BFE`); the entries copy them by latches and draw over them with single bytes and with the pen. The car of the standings is painted from item 20 with the colours of each car. The characters of the pit board go on grey (entry 67h, the latches of a byte of colour 7).
- **Compared with the original** by `tests/test_setup_bar.py`: the original 4E4C and the routine of each frame of views 1 to 27 run in Unicorn with the driver at its place and the pieces of its own start-up; on empty pages the four planes of the page (8000 bytes) are identical to the rebuild's, 100 random cases for each view. Not compared: the screens of the game running in Spice86; the flag of the bar (verified before); 4E7C's other work for the dashboard; the redraw of the standings every 30 frames (5B8D: the rebuild draws them at every frame).
- In the programs (`frontends/game`, view from the cockpit) the open panel of F3-F10 and the pit board are shown by this bar. The standings are rebuilt but no key of our programs opens them.

## The needles of the dashboard (`render3d/gauges.py`)
- The dials are drawn by the driver entry 58h (348A) from a record of 11 gauges (3980h and 3A04h, one for each page, 12 bytes each: type,
  new value, old value, the box of the last drawing as row, x, width in bytes, height). The type of the gauge number `k` is
  `2 * (the car * 11 + k)`, the car being `348Ah` (0 red, 1 blue, 2 yellow), the index of a routine of the table 4B9Ah (33 entries). The game
  fills the values at C693 from the engine: 0 `[977A]*2` (the revolutions), 1 the high word of `[9708]*369h` (the speed), 2 `[978C]>>5 - 1CBh`
  (the temperature), 3 the high word of `[977C]*35h` (the manifold pressure), 4 `[9794]`-based and `[978A]+1` (gear), 6 and 10 the blinking
  lamps (counters 3A8Ch/3A8Dh), 7-9 the settings of the car (C661).
- A gauge whose new value is not its old one is first erased (34B6: its old box is copied by latches from the picture of the dashboard that the
  driver keeps at A600:043Ah, `[4C68]`) and then drawn: a needle (3531) is two lines from the centre to a point of a table (code segment of the
  driver: 65A8, 6B0C, 64A4, 70AC, 6400, 7290) that the value chooses, with another two moved by a pixel (the pair AX, BX of each routine), and
  its box (3615) is kept for the next erasing. Rebuilt: the needles of the red car (revolutions, speed, temperature, manifold pressure, 37A8)
  and of the blue car (revolutions, temperature, manifold pressure), identical to the original in 400 random cases (`test_gauges.py`; the harness
  must give the driver the segment of the data at `[48B5]`, which it restores after copying).
- The pictures that the other gauges copy (2ED0, latches, rows of `cx` bytes) are made at start-up by 2EFB from bitmaps of INDY.2 (nibbles to
  planes, the colours 0Ch and 0Dh through `4C4A`/`4C4B`, here the identity) and put at `4C0Eh`-`4C48h` of the off-screen planes (A600:2C03 on,
  `gauges.PIECE_OFFSETS`): items 46-51 the gear (24x24, `374A`: the gear +1, 1-4, at row 176 column 36), items 28-36 and 37-45 the two bars
  (16x24, `3859`/`38F0`: nine pictures each chosen by thresholds of the setting, at row 176 columns 0 and 2: the sticks at the bottom left),
  items 52-57 the lamps (oil, fuel...: 16x11 and 16x16, shown when the value is 1, blinking) and the digit of the small display (`3987`/`3B60`: 5 bytes
  a digit at `cs:4943`). `test_gauges.py` compares all these routines with the original (400 cases, identical) with the pictures put by `load_pieces`
  in both runs; the conversion itself was checked by eye against a screenshot of the original (bars, digit).
- The flag at the left of the status bar (rows 4-20, 3 bytes wide) is entry 5Bh with AX = 0Ah: the pictures are items 23, 22, 26, 24, 25, 27 of
  INDY.2 at `4C02h`-`4C0Ch` (the driver loads them in that order), the state 0-5 chosen at 4EB4 from `985Ah` (bit 1: 1, 4 or 5 by bits 2 and 3, otherwise 0, 2
  or 3), so a practice (`985Ah` = 1) shows the green flag (state 0 is `4C04h`, item 22). Bit 4 starts a flashing of nine phases of five frames, the dark
  ones blank the three cells with the list at `21E3h` (`status_bar.flag_state`). Compared with a screenshot of the original the whole status bar
  is identical but for the digits of the lap time.
- The digital display of the yellow car (types 22-32 of the table): `3C7C`/`3D08` the revolutions (5 digits at `1BEA`) and the speed (3 digits at `1BE4`)
  with glyphs of 8 bytes (7 rows, `49A2h`) in colour 8 over the latches of colour 7 (the display); from 76Ch revolutions `3BCC` draws the bar of the
  revolutions, a vertical line (rows in the word of the table `4A16h`, a column for each threshold) lit (colour 8) or erased (7) between the old and
  the new value; `3D16`/`3D8D`/`3D99` small numbers of 5-byte glyphs (`4970h`); `3DA6` the boost digit (4 bytes a glyph at `49F2h`, colour 0Bh over a cleared
  box); the gear, the bars and two lamps (24x28 and 24x13). Unlike the needles, the numbers do not update the old value, so they are redrawn every frame.
  All identical to the original in 500 random cases for the three cars (`test_gauges.py`).

## The turning of the tyres (`gfx_driver.timer_tick`, `Cockpit.advance`, `show_colours`)
- Found by recording the screen of the original in Spice86 while driving: in successive frames the pixels of colours 1, 2, 3 of the tread are permuted
  while the pixel values drawn are the same. The driver entry 34h (C16) writes the attribute registers 1-3 with one of three permutations, (1,2,3), (3,1,2),
  (2,3,1), each call the next one (the state is `[226]`: 2, 1, 3), and every sixth call moves the texture offset of the crowd `[230]` by 13 (so the crowd
  shimmers with the speed, not every frame).
- The timer handler (110F, 60 Hz) takes the speed of the wheel `|[96FE]|` (at most `[9602]` unless bit 2 of `986D`) from the counter `[13E8]`; when it
  reaches 0 it adds 384 and calls 34h once, or twice if `[96FE]` is negative. So the colours step once a tick at any speed above about 5 mph (384 units):
  20 turns a second; the colours of the tread have no spatial order (neighbours are mostly the same colour), so the effect is a flicker whose rate follows
  the speed up to that limit, not a pattern that moves.
- In the window the scene is drawn 15 times a second and each drawing delays the timer: the steps that came due would be taken together, and in a cycle of three
  a jump of two looks like a step backwards. The window takes the ticks of the game (`timer_tick`, 60 a second of real time) but shows one step of the cycle at most
  for each picture it puts on the canvas (two for a wheel that goes backwards); the pictures of the three states are made when the scene is drawn and swapped at the
  rate of the timer. `test_gfx_colours.py`: 34h identical to the original in 300 cases. Confirmed by the user to look consistent with the speed.

## Exact lines, polygons, sky disc and high camera (found by comparing with the game)

- The lines of the scene are exact now (`render3d/clip.py`, `test_clip`, 2000 random cases identical in the planes and the data): 6AFF with the records of 62EF/62C9 (integers, the outcode, the column and row by `idiv` toward zero), the cutter 6620 and its four plane routines 6640 (depth = side), 66D9 (depth = -side), 6770 (depth = up), 6807 (depth = -up), each with its own outcode bits and 16-bit fixed point `si + (di - si) * t`; the table of 32 stubs at 0600 chooses the routine by the outcode of the point being cut (the entries that jump to 0680-0686 end in an `int 0`: cases that the game never meets). A line is drawn from the cut point to the point in view, reversed from the order of the list, as the original does. 70B4 and the routines it dispatches to are NOT rebuilt: that is the edge generator of the polygons (6B9B strips, 6D6D...) with its table-driven cases, and `Scene.paint`/`edge_tables` still use floating point clipping and their own edge walk. In the live comparison of the replay frame the pit line (a white quad of the strips 7AF1) and the track edges are the pixels that still differ; the lines (6912/69E7) now agree.
- The edges of the polygons are exact too (`render3d/edges.py`, `test_edges`: 6000 random pairs of records identical in the two tables of columns, the first and last row and the three words the routines keep; 64 of the 65 routines met). 70B4 chooses a routine by two class tables (`2234`, `2214`) added up into the table `2254` of 100 words (the last nine entries are 70D2, the cut at the near plane when the first end is behind; the entry 70E9 when the second is). The routines are a few lines of the same pieces: cut at a plane (`clip._left`..), a corner of the screen where the cut does not help (7817, 7835, 7854, 7873), note the row where the polygon left the view in `[9964]` (left) or `[9966]` (right), fill the rows between with column 0 (7897) or the right column (7893), and walk the edge in view with 78C9, a Bresenham line that writes the column of the first pixel of each row (`one step a row` when there are no more columns than rows, else one step a column and a write when the row changes) into the table `[28]` (an edge that goes up) or `[2A]` (down); horizontal edges write nothing. The polygon fill is then the driver's, as before. `Scene.paint` uses it for all the polygon processors (6D6D, 6B9B strips, 6DE7 textured, 6EB7 pattern...); the floating point clipper is gone. A degenerate edge that makes the original raise a divide error (`int 0`) is skipped.
- Live comparison of the replay frames after this (viewport of the frames that the game displayed): 13, 90 and 22 pixels of 39680 differ (it was 606, 477, 425): the rest are in the crowd textures. The header, the band, the cars and the geometry agree.
- The crowd texture is not a difference of the rebuild: the base `[230]` of the texture steps by 13 (mod 64) at every pass of the timer's routine, so the picture the game shows was drawn with a later value than the one captured at 9FBA. Rendering the captured frames with each base 0-63, the best one is the captured value or the next step, and then the whole crowd is identical: of 39680 viewport pixels 13, 9 and 22 differ, and those are one diagonal line of single pixels on the horizon (sky colour 11 where the game has grey 7). That line is the sky: the game draws it with driver entry 37h (the sky disc, called at 0DB0 while the pitch and roll of the camera are small) and the rebuild with the backdrop objects 6011/5FED. The sky disc (37h) is what is left.
- The sky disc is rebuilt (`gfx_driver.sky_disc`, entry 37h = 0C96-0DD1; `test_gfx_sky`: all 3477 pairs of pitch (-30..30) and roll (-28..28) in 64ths identical in the planes). It fills the viewport with the sky (colour 0Bh) above the horizon and the ground (07h) below it: the row of the horizon from the table at cs:5C60 (by pitch), and for the rows where the horizon is tilted the tables at cs:5BB4 (a pointer to records of 4 bytes: a run of whole bytes, the mask of a partial byte for the way forward, the mask for the way back, a second run) and cs:5BEC (the number of rows), walked forward and then backward; a roll to the right draws the ground and leaves the sky to the latches, a roll to the left the other way round. The scene uses it (`draw_sky`) while pitch is within 780h and roll within 6C0h (0D87-0DC4), else the two backdrop objects. With it the replay frames the game displayed are identical to the rebuild in all 39680 pixels of the viewport (given the texture base the game had when it drew), and so are the header and the band: the whole screen of the replay agrees with the game in those frames.
- The polylines are exact (`clip.polyline`, in `test_clip` with 6912 and 69E7: 1500 mixed cases identical): the pen goes on from point to point and is only moved when an end was out of view (a point out of view is cut toward the one before it; a point in view after one out of view is reached from the cut point of the one before; two out of view: both cut if the line crosses the view). The lines of the road (6ABC dashes, the lines from 604D) are drawn with them, which the first version did one segment at a time, reversed. In the live comparison of the Track view the frames that the game showed now differ in 0 of 47360 pixels (they were 38).
- The scene of a high camera (the TV view, Sky...): after the sky 0DC4 sets `[957C]` to 0 and, if the camera is higher than C8h (`[9546]`), jumps to E86: the routine of the backward view (0EA0-0F4E) with the lists 44D2h and 4504h in `[955C]`/`[955E]` (4174h and 41A6h for a car that looks the other way); `draw_backward` takes them as a parameter now. The cars of such a camera are drawn by 8391 (slot 0, the deferred lists, slot 2, the cars of A31E in their order, slot 4) with 8553 (`scene.far_sprite`, `test_far_sprite`: 306 drawn cases identical, the camera looking down included): the far set of 11 sizes of 32 headings, and the heading is corrected as `(3FFFh - clamp(-pitch)) * correction >> 14` (not just `correction`, which the cars of the cockpit view use). With them the TV frames that the game displayed are identical to the rebuild in all 47360 pixels but where the crowd texture was drawn with a different base: the timer interrupt changes the base `[230]` while the game draws a frame, so the upper stands of a frame can be one step behind the lower ones.

- The livery word of a car: the low byte replaces the template's colour 0Ch (the smaller parts of the sprites: wings), the high byte 09h (most of the pixels of the cars: the body; in the near sprites 40 pixels of 09h against 5 of 0Ch). The top view of the driving program draws each car with its own livery in the game's palette (`drive.livery_colours`); the player's livery word is `[9A73]`, left alone by the car initialisation (7D57) and measured as 0909h for the blue car.
