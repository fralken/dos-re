# 11. Graphics II: the 3D scene and the cockpit

## The problem
Instalment 10 left us with a card and a driver that can paint polygons, lines and sprites. Someone has to decide *which* polygons: the track, the stands, the barriers, thirty cars, all seen from a camera that moves, tilts and shakes with the car, 15 times a second.
How does a 1989 game turn a lap of a speedway into a picture?

## The investigation
**The world is data.** The geometry of the track and of its surroundings is not computed: it is stored in the executable as **display lists**, a tree of lists of objects, all static. Each object starts with the address of a small routine, its **processor** (a solid polygon, a textured one, a line, a strip of road), followed by the parameters that processor needs.
Drawing a list means calling each object's processor. The main code only chooses *which* lists to draw, from the car's position on the lap (the section of track, a level of detail by distance).
This is also why the rebuild depends on the user's own copy of the game: the display lists are data of the game, never copied into this repository.

**A first approach, and its limit.** The first version drew the original's lists with the rebuild's own geometry code: floating point for clipping, an ordinary edge walk. The comparison with a frame of the original, taken from a snapshot of the running game, said **95.9%** of the pixels of the viewport were identical (cars, the sky disc and some objects were still missing): a picture that looks right and is not.
Closing the gap took the steps below, each driven by the pixels that still differed.

**The method: a frame oracle.** The original frame is taken either from a memory snapshot of the live game run in Unicorn with the model of the card, or from the page the game displayed. The rebuild draws the same frame and the **planes are compared pixel by pixel**. Each difference is a clue: the first ones were 606, 477 and 425 pixels in three replay frames; after the exact clipping, 13, 90 and 22; after the sky, none that the rebuild could be blamed for.

## The algorithm
![From a point to a pixel, and the outcode](11-scene.svg)

### The camera and the points
The camera (`set_camera`) takes a position, a heading, a pitch and a roll, and builds a **rotation matrix** from sines and cosines read from a table. A point is a record of the world position that, once per frame, gets a transformed copy: **depth** (how far in front of the camera), **side** and **up**, in 16-bit fixed point (`transform`).
The record also has an **outcode** of five bits that says on which sides of the view the point lies (figure, panel B): below, left, above, right, behind. The screen column is the side divided by the depth, scaled to the view, and so is the row (`screen_position`): the whole perspective is one division, truncated toward zero as the processor does it.

The camera of the player's car (`camera_record`) is made from physics you already know: **pitch** is the slope of the road along the car times the cosine of the heading relative to the track, plus the slope across times the sine, plus the **body tilt** from the suspension (instalment 5); the roll is the same with the slopes exchanged.
The camera shake of a hit (instalment 8) adds to the same numbers.

### Cutting
A line or polygon with an end outside the view must be cut at the planes of the view (`cut`, `near`). The cut point is `si + (di - si) × t` with `t` a 16-bit fraction: **no floating point**. The rebuild's first, floating-point clipper moved some pixels by one; exact integer arithmetic, reproduced instruction by instruction, made them identical.
For **polygons** the edges do more (`Edges.polygon`, `Edges.walk`): the original chooses one of about 60 routines by adding up a class of the outcode of each end, which tells what to do (cut, replace the end by a corner of the screen, fill the rows between with the screen's edge) and then walks the edge with a Bresenham line that writes **one column per row** into the two edge tables of the driver.
The driver (instalment 10) takes it from there.

### Cars in the scene
The other cars (`draw_sections_and_cars`) are split into the **far** ones and the **near** ones, sorted from the farthest. Each car is a sprite chosen by two brackets: its **size** from the depth, in a table of thresholds, and its **heading** from the angle between its direction and the camera's, corrected by the screen column (and mirrored for the other side).
The result is an index in a directory of drawings (instalment 10), and the driver draws the record with the colours of the car's livery. The cars are interleaved with the lists of the track in a fixed sequence of three **slots**, and chosen by conditions on the lateral position and the zone of the lap: which cars appear in front of which stands is hard-coded.

### The cockpit
The rest of the frame is the **dashboard**, all done with driver tricks:
- a **picture** of the dashboard, loaded at start into the off-screen planes, is copied to the last 52 rows of the page;
- **needles** are two lines from the centre to a point of a table chosen by the value (`gauges.tach_red`, `mph_red`…), plus two moved by a pixel to give thickness. A needle is **erased** by copying its old box from the clean picture of the dashboard through the latches, and then drawn again, so nothing is stored but the box;
- there are three dashboards, one for each car: analogue dials for the red and blue, a **digital display** for the yellow (digits as 8-byte glyphs, a bar of revolutions that lights from the left);
- the two **tyres** at the sides of the dashboard (the turning is a palette trick, instalment 10), the line of the bonnet, the **mirrors**: cars behind the camera are drawn into a small buffer of 11 rows in the off-screen planes and copied into both mirrors, the middle byte in both;
- the **status bar** at the top is text (instalment 10) printed from commands: times, laps and gaps, the title of the session, and a flag in a corner whose flash has nine phases of five frames.

## The checks
See the [interlude](checks.md). In this instalment *the picture* is the oracle.

| Part | Unicorn | In the running game |
|---|---|---|
| Camera | 600 random cases; the pitch and roll of the car's camera: 1,500 | — |
| Point transform | 1,500 random points and cameras, the projection within a pixel | — |
| Lines and cuts | 2,000 random cases, then 1,500 polylines, identical in planes and data | Track view: **0 of 47,360** pixels differ |
| Edges of polygons | 6,000 random pairs of records; 64 of the 65 routines met | replay frames: 13, 90, 22 pixels of 39,680 differ (606, 477, 425 before) |
| Sky disc | all 3,477 combinations of pitch and roll | replay frames identical in all 39,680 pixels of the viewport, given the texture base the game had |
| Far cars, mirrors | 306 cases drawn; 184 cases of the choice of the mirror sprite | TV frames identical in all 47,360 pixels, except the crowd |
| Needles, digits, bars | 400 to 500 random cases for each of the three cars | the status bar identical to a screenshot except the lap-time digits |

The crowd needs a word. The texture of the stands moves by one step at every pass of the timer, **while the game draws the frame**, so the upper stands of a frame can be one step behind the lower ones: the rebuild's frame can match the game's only if it is given the base the game had at that moment. Rendering the captured frames with each base from 0 to 63, the best one is
the captured value or the next, and then the crowd is identical.

**Not covered**: the *Sky* view of the replay still differs in 54 to 70 pixels of 47,360, two dark dashes on the road that the rebuild does not draw (the open points list what was excluded); the near sprites of cars are rebuilt only in part; the mirror frame was never compared with a frame of the original that had cars behind; the frames compared were replay frames and the Track and TV views, not every view of every situation.

## Take-aways
1. **Data drives the scene.** The code is a handful of processors; the track is a tree of lists. This is also why the rebuild needs the user's copy of the game.
2. **Approximately right is not right.** The floating-point clipper looked correct in 96% of the pixels; only integer arithmetic copied instruction by instruction made it exact.
3. **Make the picture the oracle.** A pixel comparison against the original frame turns "looks right" into a number that falls, and each difference points at the next cause.

**In the code:** `indy500/render3d/camera.py` (`set_camera`, `camera_record`), `clip.py` (`transform`, `cut`, `polyline`), `edges.py` (`Edges`), `scene.py` (`Scene`), `views.py` (`draw_cockpit`, `draw_in_car`, `draw_sky`), `car_sprites.py`, `gauges.py`, `status_bar.py`. **In the notes:** [graphics.md](../graphics.md).
