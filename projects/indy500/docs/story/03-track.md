# 3. The track

## The problem
On screen the car drives round an oval with two long straights, two short ones and four banked corners; it stops against walls, and on the main straight it can enter the pit lane. The program must
therefore answer, 15 times a second: *where on the lap is the car, how is the road tilted there, and has it hit something?*

There is no map of tiles and no 3D model of the road. The track is a few lengths and centres written as constants in the code, plus small tables for what changes inside a corner.

## The investigation
The way in was a **difference between sessions**. The game was played several times in the emulator, some with a collision and some without, and the sets of instructions executed were compared.
Only 47 instructions were specific to the sessions with a contact, 22 of them in one routine (today `intersect` in `physics/barriers.py`): it looked like the intersection of the car's movement with a line segment. Natural conclusion:
*walls are polylines, and this is the wall test*.

It was wrong, or rather half right. With breakpoints on the part that runs on a contact, the player was asked to drive into a wall: they never fired. The wall that had been hit was handled elsewhere: a few instructions (today
`check_limits`) that compare a single number, the lateral position, with a lower and an upper limit. A second session, hitting first the outer and then the inner wall, showed which limit was which. The
polylines turned out to serve only the main straight, where the pit wall stands in the middle of the allowed width.

So the game works in **two coordinate systems**: the plane (`x`, `y`), where the physics moves the car, and the track (`along`, `lateral`), where the rules live. The geometry routine is the bridge.

## The algorithm

### The shape of the oval
![The oval seen from above: two long straights, two short chutes, four quarter circles; the cars go anticlockwise](03-oval.svg)

The cars turn left, as at Indianapolis. `x` grows to the right and `y` downwards, the convention of the game. (Schematic: the proportions are not to scale.)

A lap is `2 x (9900 + 1980) + 4 x 3960 = 39600` units of `along`. The real Indianapolis oval has straights of 3300 ft, short chutes of 660 ft and corners of 1320 ft: the numbers match exactly if one
unit is 1/3 ft. The plane uses a finer unit, half as long (1/6 ft), so on a straight `along` grows by `x / 2`.

The four corners are quarter circles whose centres are at `x = ±9900, y = ±1980`. These two numbers describe the whole shape.

### From the plane to the track: `track_position`
First decide which of eight pieces the car is in, with plain comparisons; then:

```
if |x| <= 9900:                      # a long straight
    along   = start + x/2            # - x/2 on the other straight
    lateral = |y| - 6722
elif |y| <= 1980:                    # a short chute: the same with x and y exchanged
    along   = start - y/2            # + y/2 on the other chute
    lateral = |x| - 14642
else:                                # a corner: polar coordinates round its centre
    a, b    = distances from the centre
    lateral = length(a, b) - 4742
    along   = start + angle(a, b) * 3960 / quarter_turn
```

A corner is just polar coordinates: the radius gives `lateral`, the angle gives `along`. At `lateral = 300` the radius is 5042 units, about 840 ft, and there the arc of a quarter circle is exactly as long
as the 3960 units of `along` assigned to it. (This reading is our arithmetic; the code does not say it.)

The angle is computed without floating point. The routine divides the smaller coordinate by the larger one, so the ratio is at most 1, looks the result up in an arctangent table, and mirrors it
(`quarter turn - value`) if the two had to be exchanged. One table covering 45 degrees serves the whole circle.

The routine also sets the two lateral limits: constants on the straights (20 and 580, or 640 on the chutes), read from a table in the corners, where the usable width changes along the arc.

### The direction and the banking: `track_direction`
The reverse question is: at distance `along` and position `lateral`, which way does the road point and how is it tilted? The direction is 0, 90, 180 or 270 degrees on the straight pieces. In a corner it
turns in proportion to the distance travelled:

```
direction = start_direction + (into_the_corner + 136) * 4
```

The exact factor would be 16384 / 3960 = 4.14. The game uses 4, a shift, and adds 136 so that the corner **ends** exactly on the next quarter turn: `(3960 + 136) * 4 = 16384`. The price is a jump of
about 3 degrees where the corner begins. We kept it: the aim is to behave like the original, not to improve it.

The banking has three simple rules:
- it exists only in the corners, from lateral 208 outwards;
- it reaches 9.14 degrees within 1320 units of the middle of the corner, and fades towards both ends through a table;
- across the first 64 units of width it grows gradually, so the car does not meet a step.

The real track is banked 9° 12', the value printed in the game's manual. Where the banking changes, the road is also slightly sloped *along* the track, and the routine reports that too: the physics uses
both angles to split the car's weight.

### The walls
Two different tests, one after the other:

![The checks of one step: track coordinates, lateral limits, barriers; a contact pushes the car back and starts again](03-checks.svg)

**Limits** (`check_limits`). Being outside is a comparison of two numbers. The depth of the penetration is `excess + 2`. The routine then estimates how much of the movement *along* the track happened beyond the wall, by
similar triangles: `movement_along * depth / movement_across` (times 2, because of the two units).

**Barriers** (`barrier_contact`, `intersect`). On the main straight the pit wall is a thin closed shape made of segments, with a few more shapes near the pit entry and exit. Which one to test is chosen from the previous position. For each
segment, the routine intersects it with the segment from the old position to the new one. Testing the *movement*, not the position, means that a fast car cannot jump through a thin wall between two
steps: at 200 mph it covers about 20 ft per step. Only movement towards one side of a segment counts.

After a contact the car is pushed back (instalment 5), and **everything starts again from the position**, until nothing is touched (`collisions`). The original puts no bound on this loop; the rebuild stops after 100
rounds only to avoid hanging if it has a bug.

## The checks
How these checks work, and how to read their output, is explained once in the [interlude](checks.md).

The oracle is the original machine code, run in Unicorn on the same memory as the rebuilt Python.

| What | Compared |
|---|---|
| Position routine | 100,000 plane positions, identical |
| Direction and banking | all 65,536 values of the distance at four lateral positions: 182,359 identical; 79,785 led outside the tables and were not compared |
| Lateral limits | 1,000,000 generated inputs, identical; in the running game 479 of 481 passes, then 23 of 23 |
| Barriers | 200,000 segments identical; 100,000 car situations: 98,399 identical, 2 divide faults in both, 1,599 not compared |
| In the running game | geometry: 87 + 88 calls identical; barriers: 322 walks and 313 whole passes identical |

The tests found a real mistake: an early version took the outer limit to be the *sum* of two variables. The comparison on generated inputs did not agree.
Planted errors measure the tests themselves: for the geometry 25 of 31 were detected, and the other 6 were shown to give the same results as the original at their boundary.

The two differences among the 481 live passes are attributed to samples whose entry and exit belonged to different passes; that is not proven. Not covered in the running game: the inner, flat part of a
corner, some short pieces of the pit walls and the point where the lap count wraps. The names of the variables are our interpretation.

## Take-aways
1. **Choose the coordinates for the question.** Physics in the plane, rules and walls on the track; one small routine translates.
2. **Describe a shape by what generates it.** An oval is two numbers and a radius, not a map. Tables only where something really varies.
3. **A plausible reading is not a result.** The "obvious" wall routine was not the main one, and a limit that looked right was wrong. A breakpoint and a comparison with the original settled both.

**In the code** (each docstring gives the offset of the original routine):

| Function | File |
|---|---|
| `track_position`, `corner`, `track_direction`, `banking` | `indy500/track/track.py` |
| `check_limits` | `indy500/track/track_limits.py` |
| `collisions`, `barrier_contact`, `intersect` | `indy500/physics/barriers.py` |
| `respond_to_wall` | `indy500/physics/wall_response.py` |
| `track_to_plane`: from the track back to the plane, to line up the cars at the start | `indy500/track/plane.py` |

**In the notes:** [track-and-walls.md](../track-and-walls.md).
