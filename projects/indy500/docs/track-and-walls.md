# The track, the walls and the lateral limits

Track geometry, the lateral limit check, the barriers and what a wall does to the car, with the live sessions that compared them. (Index of the notes: [README.md](README.md).)

## Live test with breakpoints (session `live1`)
Breakpoints on 017D:4747 and 017D:4777 while the user drove and was asked to hit a wall:
neither fired, and the `live1` dump confirms that 4747 and 2F9D never ran. Breakpoints
do work (checked on a frequently executed address). What the car actually hit in `live1`
is not confirmed yet.

Consequences (hypotheses):
- The polyline walk at 2F46-2FAE is NOT the general wall test. Its tables are selected
  only for a narrow zone (`95D0` below 25E4h), possibly the pit area.
- 2EAE-2F33 is a two-sided lateral limit on `9594`: below `95D4` (inner, angle `95CA`
  - 4000h) or above `95D6` (outer, angle `95CA` + 4000h). Past a limit it stores the
  excess + 2 in `95D8`, derives `95DC` and `95DA`, calls 44E0 and restarts at 2D01.
- The lower side ran only in `live1`, none of the other eight sessions: consistent with
  that wall being the one hit there (to be confirmed).
- The upper side ran in `live1`, `solo-clean`, `solo`, `crash` and `race2`, so it is either
  not limited to visible crashes or those drives touched it.

## Lateral limits (session `live2`, observed while running)
Breakpoints on 2EBB and 2ED0 logged and resumed; variables sampled about once a second.
Log: `work/indy500/live2-limits.jsonl` (not committed).

- User drove clean, then hit the outer wall, then the inner wall.
- One hit on the upper branch (23:12:14), later three on the lower branch (23:12:46-51),
  none before. So the upper limit is the **outer** wall and the lower the **inner** wall.
- Stored excess: `95D8` = distance past the limit + 2.
- Angle: `95DC` = `95CA` + 4000h (outer) or - 4000h (inner), matching the logged values.
- `9594`: lateral position. `95D4`: inner limit, `95D6`: outer limit; both vary along the
  track (straights: 20 with 640 or 580).
- Hypotheses: `9592` distance along the track (increased steadily); `95CA` track direction
  (full turn = 10000h); `95F9`, `95FC` position in the plane.
- Not examined: meaning of `95DA`, effect of 44E0 on speed, damage.
- Open: the upper branch also ran in `race2`, `solo-clean` and `live1`.

## Rebuilt: lateral limit check (`indy500/track/track_limits.py`)
- An earlier reading (outer limit = `95D4` + `95D6`) was wrong; the differential test found
  it. With the correct limit, the only `live2` records past a limit are the logged hits.
- `indy500/tests/test_track_limits.py`: 1,000,000 generated inputs run on the original bytes in
  Unicorn 2.1.4 and on the rebuild; same exit, `95D8`, `95DC`, `95DA`, DX, and the same
  divide faults.
- `indy500/live/live_track_limits.py`: comparison inside Spice86 while the game runs.
- `95DA`: movement along the lap, scaled by depth / lateral movement (sign flipped on the
  inner side). `95D0`, `95D2`: previous along and lateral position.

## Track geometry 0000:2D01-2EAD and 4779-487D (`indy500/track/track.py`), status `verified`
Rebuilt and compared with the original bytes in Unicorn (`indy500/tests/test_track.py`): 100000
plane positions identical, and 4779 for every distance 0-FFFFh with four lateral positions
(182359 identical; 79785 not compared because the lateral value led outside the tables,
which did not happen for laterals -50 to 700 tried every 7 units of distance). 25 of 31
planted errors were detected; the other 6 give the same results at their boundary
(`>` or `>=` where both sides agree), checked separately.

Session `live19` (qualifying, log `work/indy500/live19-track.jsonl`,
`indy500/live/live_track.py`): 87 calls of the position routine and 88 of the direction routine
identical in every byte they write; one pair discarded (entry and exit from different
passes). The only other change inside a valid pair was byte `9865` (position part, 6 pairs),
changed by other code. Covered: all four straights and chutes and all four corners; along
277-37821; straight lateral 18-581; corner lateral 333-721; banking full and fading, slope
along the track non-zero in 4 calls. Not covered live: lateral below 273 in a corner (flat
inner part and gradual start of the banking), the first 277 and last 1779 units of
the lap.

Lap length 9AB0h = 39600 = two straights of 9900, two short chutes of 1980 and four
quarter circles of 3960 (0F78h). Indianapolis has 3300 ft, 660 ft and 1320 ft sections in
a 2.5 mile lap, so one unit of `along` would be 1/3 ft.
- Plane position `95F9` (x), `95FC` (y). The corner centres are at x = +/-9900, y =
  +/-1980. Straights have |x| <= 9900, chutes |y| <= 1980 beyond that.
- On a long straight: `along` = 1356h + x/2 (y >= 0) or 60AEh - x/2; lateral = |y| - 6722;
  limits 20 and 580. On a chute: lateral = |x| - 14642; limits 20 and 640.
- In a corner: lateral = distance from the centre - 4742; `along` = start of the corner +
  angle * 3960 / quarter turn; limits from tables SS:1402 (inner) and SS:17E2 (outer).
- 4779(along in AX, lateral in BX), called at 30AF after the collisions: track direction
  `95CA`, road angle across `95CE` and along `95CC`, height `95C8`. Banking exists only in
  corners from lateral 208 out: 680h (9.14 degrees) within 1320 units of the middle of
  the corner, fading toward the ends (tables SS:3AB4, SS:3B64), starting
  gradually over the first 64 units. This probably explains the non-zero `95CC` seen
  earlier: the road also slopes along the track where the banking changes.
- `95C8` is copied with x and y to `9586`-`958A`, probably the camera position.

## Barriers and collisions 0000:2EAE-2FAF, 4647-4778 (`indy500/physics/barriers.py`), status `verified`
Order after the position (2D01): lateral limits, then the barriers; a contact calls 44E0
and starts again at 2D01, with no bound on the repetitions.
- Shape tables are static in the executable. The shape is chosen from the previous position
  (`95D0`, `95D2`): nothing for `along` 25E4h-99E7h; from lateral 300 out only the pit
  wall (08D0), and nothing just before the start of the lap; below lateral 300, 08EC, then
  0912 from along 8000, 0936 from 8400, 094A from 9400.
- 4647: intersection of the movement (new position back to old) with a segment, with a
  tolerance of 2 units; at the far end of the movement it is -2..2 for y but 0..4 for x.
  Only movement toward one side counts (velocity angle - segment direction in 0..7FFFh).
  On a contact: wall normal = segment direction - 4000h; the part of the movement past the
  contact point gives depth (plus 2) and shift along the wall.
- `indy500/gameplay/world.py` joins the physics step, 2CCC-2D00 (event 28h for a damaged car below
  speed 100, previous position, impact cleared), the collisions, 2FB0 (a contact switches
  off the speed hold) and 4779: one whole step that feeds itself. Left out: C8D1 after a
  contact and the branch taken when byte 0272 is 1.

Compared with the original bytes in Unicorn, whole data segment and calls of 4F52:
- `indy500/tests/test_barriers.py`: 200000 segments identical (42585 contacts); 100000 car
  situations, 98399 identical (12764 with a barrier contact, 6652 with several contacts),
  2 divide faults in both, 1599 not compared (still in contact after 300000 instructions).
  27 of 30 planted errors detected; 2 of the others cannot change the result and the third
  only for differences near +/-32768.
- `indy500/tests/test_world.py`: 400 runs of 200 chained steps from states recorded in play,
  all 80000 identical (3843 with a contact). 8 of 8 planted errors in `world.py` detected
  (shorter runs). In both tests 4F52 and 3B89 are replaced by `ret`.

Session `live20` (log `work/indy500/live20-barriers.jsonl`, `indy500/live/live_barriers.py`):
322 barrier walks (11 ending in a contact), 70 contacts caught at 2FA0 (rebuilt from the
memory there with the outputs blanked) and 313 passes of 2CCC-2D00, all identical in the
bytes written; 2 walks and 6 bookkeeping pairs discarded (different passes). The only
other change inside a valid pair was byte `9865`. Four segments were hit: pit wall from
the track side (08D0, 27 contacts), from the pit side (08EC, 39), the sloping boundary at
the start of the pit lane (08EC, 2) and the pit side near its end (0936, 2); lateral
151-324, along 2710-9082. Shapes walked: 08D0, 08EC, 0936, 094A. Not covered live:
shape 0912, contacts with 094A and with the short end pieces of the walls, the shapes just
before the start of the lap, event 28h, 2FB0. `world.py` as a whole was compared only in
Unicorn; its blocks are the ones verified one by one.

## Barriers on the front straight (tables at DS 08D0-094A, from a memory dump)
User report: the inner wall lies beyond a strip of grass, except on the start straight,
where a wall separates the pits.
- Each table: number of polylines, then per polyline the number of segments and the points
  (x, y). On this straight `along` = 4950 + x / 2 and `lateral` = y - 6722.
- 08D0: closed thin shape, along 2810-9250, lateral 280-320: consistent with the pit wall.
  08EC, 0912, 0936 hold parts or variants of it; 08EC also a boundary rising from lateral
  20 at along 0 to 153 at along 2820; 094A a short shape at along 9540-9560, lateral 0-153.
- Hypothesis: on this straight the track is above lateral 320 and the pit lane between the
  limit 20 and the pit wall; the polyline walk (2F36-2FAE) tests these shapes, while the
  lateral limit check handles the walls elsewhere. Confirmed in `live20` (see above).

## Live comparison, first run (`live3`, log `work/indy500/live3-limits.jsonl`)
- 481 captured passes: 479 identical (97 outer hits, 6 inner hits, 376 without hit),
  2 different. In both, the rebuild expected a small outer hit but the exit state shows a
  lateral position inside the limit: probably entry and exit belong to different passes, or
  the entry values were read while running. Not proven, so the status stays `hypothesized`.
- The script now records SP and cycle count and discards pairs that are not one pass.
- Not covered live: inner hits in turns, hits across the lap seam, the pit wall (no barrier
  hit was logged and 4747 did not run).
- Pit exits support the pit lane layout: from lateral about 40 near along 7000 the car
  crossed lateral 280-320 only after along 9500, past the end of the shape in table 08D0.

## Session `live4` (dump only, the comparison script was not running)
User touched the inner wall, then the outer wall with a spin, then on the start straight
the outer wall and the pit wall from the track side.
- Both limit branches ran; the barrier branch (2F9D, 4747, 4777) ran with table 08D0.
- Final memory: point `95F2`, `95F4` = (4596, 7042), on the segment of table 08D0 at
  lateral 320, next to the car position (4581, 7043). Supports 08D0 being the pit wall.
- The lap seam branches (2EEC-2F05) did not run. The seam is at `along` 0, taken to be
  the start of the main straight, which need not be the finish line.

## Session `live5` (lost)
The comparison script was started before Spice86. The emulator aborted (SIGABRT) about
15 s after startup, during the intro, with frequent MCP requests in progress; no dump and
no comparisons. Cause not established. The same script, started with the game already on
track, ran for ten minutes in `live3`.

## Session `live6` (aborted)
Script started with the car on track; Spice86 ended after about 2 s of comparisons, no
dump saved (log stops while MCP requests and background compilation were in progress).
So starting early was not the only condition for the `live5` abort; cause unknown.
- Two pairs recorded, both identical. The first had 527728 cycles between entry and exit:
  an entry stop and an exit stop can belong to different passes. This is consistent with
  the explanation of the two differences in `live3`, without proving it for them.

## Verification state of the lateral limit check
Done: 1,000,000 generated cases in Unicorn; in Spice86 479 of 481 captured passes
identical in `live3` (all 103 contacts identical), 2 different as described above.
Not covered live: inner hits in turns, lap seam, divide faults.
Status at that point: `hypothesized`; see `live7` below.

## Cause of the Spice86 aborts (fixed locally)
The error output of `live6` (`work/logs/spice86.log`) shows an unhandled "Collection was
modified" exception in `CfgCpuViewModel`: with a window, the debugger graph was rebuilt at
every pause while the resumed emulator kept changing it. `live5` probably failed the same
way (its output was overwritten). Fix: `patches/spice86-no-cfg-autofollow.patch` turns
auto-follow off (applied and rebuilt, Spice86 16.1). Stress test with a window: 1640
breakpoint stops in 90 s, no exception.

## Session `live7` (log `work/indy500/live7-limits.jsonl`)
No abort. 23 contacts captured, all single passes (27-29 cycles) and all identical in
`95D8`, `95DC`, `95DA`, AX and DX: 22 outer (turn, short chute, both long straights) and
1 inner in a turn.
User report: after the inner wall contact and before the outer one the car also crashed
into another car. The dump can therefore be used to look for car-to-car collision code
(not analysed yet).

## Status: lateral limit check 0000:2EAE-2F35 is `verified`
Evidence: Spice86 comparison in `live3` (479 of 481 identical, 103 contacts) and `live7`
(23 of 23), plus 1,000,000 identical generated cases in Unicorn.
Limits of the evidence: the 2 differences in `live3` are attributed to pairs from
different passes but that is not proven for them; the lap seam branches (2EF2, 2F02) and
divide faults were covered only in Unicorn; one live inner contact in a turn.
Not part of this status: the code reached afterwards (44E0) and the names given to the
variables.

## Wall response 0000:44E0-4644 (`indy500/physics/wall_response.py`), status `verified`
Only two near calls in the executable reach it: 2F30 (track limits) and 2FA0 (barriers),
so the car-to-car crash reported in `live7` is handled elsewhere.
1. The shift along the wall `95DA` is capped to the depth `95D8`.
2. Push vector (`95E2`, `95E4`) = depth along the wall normal + half the shift along it.
3. Impact `95F6` = largest value of (|x| + |y|) * 16.
4. `9606` (car heading) and `9608` (yaw rate) get two corrections that depend on the
   angle between heading and wall.
5. The car is moved by the push, the push * 128 is added to the velocity (`95FE`, `9600`),
   then speed `9602` and velocity angle `9604` are recomputed.
6. If `985B` bit 1 is set and impact >= 250: one of two 8-entry tables (`152E`, `1536`
   from 600 up) selects damage bits by direction, ORed into `9853`; calls 4F52 with 24h
   (and 20h first if bit 4). Reading: damage option of the game (unconfirmed). This branch
   did not run in any recorded session.

Related: 4955/49B0 polar to vector (angle 10000h per turn, y axis pointing down), 48DA
direction of a vector, 487E length. Tables: cosine at DS:0BE6, arctangent at SS:0400.
After a hit, 2FB0 reads `95F6` and, if not zero, passes it to C8D1 (not analysed).

Test: 200000 random states, the whole 64 KB data segment and the 4F52 calls identical to
the original bytes in Unicorn (4F52 replaced by `ret`); six deliberate errors in the
rebuild were each detected. Pending: comparison in Spice86 (`indy500/live/live_wall_response.py`).

Naming correction: `95CA` is the direction of the track at the car (the wall normal is
`95CA` -/+ 4000h), now `track_angle` in the rebuild; the car heading is `9606`.

### Session `live8` (log `work/indy500/live8-limits.jsonl`)
Damage bit set (`985B` = 03h). Three calls captured, one with damage (impact 320, event
24h). Every byte the routine writes matched in all three. The only differences were in
`9865`-`9866`, which the original routine does not write (checked in Unicorn with the same
inputs): changed by other code, probably the timer interrupt.
The script first discarded two of the pairs because its cycle limit (250) was too low:
one call runs 456-466 instructions on these inputs; live cycles were 537 and 625.
Not covered live: impact of 600 or more, event 20h, calls from the barriers (2FA0).
Status stays `hypothesized` (few calls).
User report: damage is active only in the 60-lap and 200-lap races. At the start of
`live8` the car was driven into the outer wall and a tyre burst; the game was then closed
because it was too slow to control (race, with breakpoints set). Hypothesis: the damage
bits 0Ah written to `9853` at that hit (direction sector 6), or event 24h, correspond to
the burst tyre. Which tyre, and which of the two bits, is unknown.
The burst tyre was the front right one (outer side of the track).

### Damage bits in `9853` (hypothesis from the table layout and this one observation)
The eight direction entries of the light table form a ring: each side sector sets two of
the bits 01h-08h, neighbouring sides share one bit, and the diagonal between two sides sets
the shared bit; the three rear-looking sectors also involve 10h (the bit that sends event
20h). This fits: 08h front right, 02h rear right, 04h front left, 01h rear left, 10h a rear
part such as the engine. The `live8` hit set 08h and 02h; only the front right tyre was
seen to burst. A hit on the left side in a race would test this.

### Session `live9`, practice (log `work/indy500/live9-limits.jsonl`)
`985B` = 00h (race session `live8`: 03h), consistent with bit 1 being the damage option.
63 calls captured: 62 single passes, all identical; 1 discarded (109332 cycles between the
stops, no differing byte). Of the 62, 24 were contacts with the pit wall (calls from the
barriers, lateral 289-320 along 3200-7600), the others with the track limits. Impact
32-768, one call at 600 or more.
The pit wall contacts at lateral 320 confirm in play that the shape in table 08D0 is a
barrier at that position.

## Status: wall response 0000:44E0-4644 is `verified`
Evidence: 65 calls identical in Spice86 (`live8` 3, `live9` 62) in every byte the routine
writes, plus 200000 identical random states in Unicorn on the whole data segment.
Limits of the evidence: the damage branch ran live only once (`live8`, light table, no
event 20h); the heavy damage table and event 20h were covered only in Unicorn, where 4F52
is replaced by `ret`. Not part of this status: 4F52, 4647, the damage bit meanings and the
variable names.
