# Indianapolis 500: The Simulation, notes

## Open points (what the rebuild does not do yet or has not checked; for later improvements)
Left out on purpose: the menus, the splash screen with the opening music, the image of the victory ceremony.

Gameplay and physics
- Behaviours of the other cars used in rare cases, not rebuilt: 8C8F, 8F0A, 8918, 910C, 9614 (the car after a crash) and, for the cars of the list at `99AC`, 96D5 and 981A (about 9 % of the calls in a sample of a live race).
- Contacts and hits were compared with the original only in Unicorn with generated cases and in a few live samples (the game runs too slowly in Spice86 to drive it): no whole live race compared.
- Burst tyre: which tyre and which of the two bits is not known (see the tyre notes).
- Causes never found: the abort of `live5` (starting early was not the only condition), the car that stays still for minutes (lost key release during a pause?).

Graphics
- Replay, Sky view: 54-70 pixels of 47360 differ in the frames the game displayed: two dark dashes (colour 8) on the road that the rebuild does not draw. Excluded: the camera matrix, the colour of the dashes 806F/827B, the polyline 7FFF, the static objects of colour 8, the effects. Next try: stop the game at each call of the line entry 25h of the driver (one breakpoint at a time: more of them make the Spice86 server time out) and read the points.
- The pixel comparison with the game was done on the replay (all views but Sky agree, besides the crowd texture whose base the timer changes while a frame is drawn); the cockpit view was compared with the oracle before the exact lines, polygons and sky disc (97-99 %) and not again.
- Near sprites of the cars (entry 4Ch, routines 1234 and 1333): rebuilt only in part.
- The screen message of the pause key of the replay (4F52, 3811) and Ctrl-S (the tape saved to disk) are not rebuilt.
- The end-of-tape wipe is checked against the game byte for byte; the frame that the first row reveals is the one the loop draws after the step that ended the tape (checked in the pages, not in the rebuilt picture).

Sound
- The sound of the replay was listened to by the user (ok) and compared in the data with Unicorn (1000 races) and with Spice86 (the variables that the timer does not move); not compared on the sound chip itself.
- Sound options and menu, and the one-shot effects that are rarer than the ones rebuilt, are not done.

Not checked
- The liveries of the red and the yellow car (`car_choice.LIVERY`): assumed from the blue one (0909h measured in the game).
- A long race to the flag (pit stops, flags, damage, retirements) played from start to end in the app.

Housekeeping ideas: see the end of this file.

## Files
- `INDY.EXE`: 159511 bytes, 16-bit MZ, EXEPACK. SHA-256 starts with `8f068e0a31cbccb5`.
- Unpacked with `deark -m exepack`: `work/indy500/run/INDYU.EXE`, 197008 bytes,
  317 relocations. SHA-256 starts with `0e91361eb580b13b`.
- `INDY.1`, `INDY.2`: data archives starting with an offset table (not decoded yet).
- Started as `INDYU.EXE /ad` (meaning of `/ad` not checked).
- The copy holds unrelated and later-dated files, so it may differ from the original disks.

## Layout (offsets from the load segment, 017D in Spice86)
| Range | Content (hypothesis) | Executed in first session |
|---|---|---|
| 00000-0CDEF | code | 29148 bytes |
| 0CDF0-1482F | code and data | 13421 bytes |
| 14830-2427F | data and stack (DS = 1600 at run time) | none |
| 24280-2FC6F | unknown: Ghidra sees code-like content | none |
| beyond image | code placed in memory at run time | 2029 bytes |

## Observations
- Only 4 of 287 functions found by Ghidra start with `PUSH BP`: mostly assembly (inferred).
- First session (user played, normal exit): 44598 bytes executed, 17050 instruction
  addresses (BIOS excluded), one address with two encodings (0CE00, a patched `jmp`).
- Spice86 dumps also list instructions that were only decoded ahead of time. Executed
  code is the set of nodes not marked `speculative` in `spice86dumpCfgReload.json`.
  The `dead` flag of the block dump is not enough: it also covers code that ran.
- The game is playable in Spice86 (reported by the user).

## Open questions
- Where do physics, opponents, timing and failures live?
- What is in the upper area, and what runs beyond the image?
- Does `REPLAY` store inputs or positions?

## Startup sequence (user report)
1. Title screen with logo and music.
2. A key press: animated overhead 3D view.
3. Another key: copy-protection question (pressing Enter is enough in this copy).
4. Menu, with no 3D animation behind it.

The `menu` session went through all of these, so it includes 3D code.

## Session comparison (seven sessions)
Run `scripts/compare_sessions.py`; sessions are in `work/indy500/sessions/`
(`menu`, `solo-clean`, `solo`, `crash`, `race`, `race2`, `qualify`).
User reports: `solo` and `crash` had a contact; `solo-clean` and `race2` had none; no
statement about contacts in `race` and `qualify`. `race` ran at a very low frame rate;
`qualify` was spent largely in the pits; the view was not changed in either.

20311 instructions seen in at least one session, 14327 in all seven.
Earlier counts included speculative instructions and are superseded.

All roles below are hypotheses.

| Routine | Seen in | Hypothesis | Notes |
|---|---|---|---|
| 0000:4647 | all; the code from 4747 only in solo, crash | intersection of a movement segment with a boundary segment | carry set on a hit |
| 0000:2F7A-2FB0 | all; 2F9D-2FA3 only in solo, crash | walk over boundary polylines, hit handling | calls 4647, then 44E0 on a hit |
| 0000:CA63, 9614, 9949, C7E8 | solo, crash, race2 | unknown | NOT contact specific: `race2` had no contact |
| 0000:96D5, 9AA0 | solo, crash, race2 | object update and comparison | |
| 0000:44E0 | fully in solo-clean, solo, crash, race2 | vector from magnitude and angle | several uses, one is the hit above |
| 0000:63EC | solo-clean, solo, crash, race2 | 3D point transform | absent in `race` and `qualify`, reason unknown |
| 0000:530A, B704, 511D, 5588 | race, race2 | race information or dialogs | |
| 0CDF:0037-0058 | various | graphics driver entry points | port writes, `DX=03CEh` |
| 0000:70B4 | driving sessions | recursive scene traversal or draw ordering | |

Contact candidates (`solo` and `crash`, minus the five other sessions): 47 instructions,
22 of them in 4647.

### Variables around 0000:4647 (DS offsets, hypotheses)
- `95EA`, `95EC`: start of the boundary segment; `95EE`, `95F0`: its direction.
- `95F9`, `95FC`: start of the movement; `95E6`, `95E8`: its direction.
- `95F2`, `95F4`: intersection point; `95D8`, `95DA`, `95DC`: results of a hit.
- Segment tables are read from DS offsets such as `08D0`, `08EC`, `0912`.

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

## Laps, pit box, qualifying and session start (`indy500/race/laps.py`, `session.py`), status `verified` except as noted
Times in hundredths of a second, speeds in hundredths of a mile per hour.
- 312F-31B4, every step: lap time `95A6` gains 10 in two steps of three (capped display at
  2:59.99 = 464Fh), session time `95AC` in tenths, shown digits at `95B0`.
- 31B5-32CB: a lap counts when `along` crosses 6931 forward and the previous crossing was
  forward too; otherwise the timer restarts. The time is interpolated at the line (7 per
  full step). Speed = 90000000 / time (3761, 2.5 miles); last `95A0`, best `95A2`.
- Qualifying (`9560` = 1): the average of the laps after the first is kept; at the fifth
  count (four timed laps) 7AC4 ranks it and the standings open (3B89 with 3Ch).
- 7AC4: the 32 other cars have fixed qualifying speeds, 195.32 mph + 1.04 mph each, up to
  227.56; the player is inserted before the first faster one; grid place in `9A54`.
  Car records of 44h bytes from `9A5A` (player), linked by +3Ah/+3Ch, speed at +3Eh.
- 32CC-3352: standing (speed 0) with lateral below 75 and `along` 6931-7079 is the pit box:
  `9855` = FFh, lap count cleared, a qualifying attempt is lost; the pit board opens on
  arrival and closes on leaving.
- 38A1-3A68, start of a session: position and speed from the player record (qualifying:
  along 930, lateral 520, speed 15000), timers cleared, gear chosen for the speed, healthy
  engine, fuel to the setting, new tyres at 149 F in practice and 229 F otherwise, damage
  on in qualifying (`985B` = 2), off in practice; the race value is set elsewhere.

Compared in Unicorn (`indy500/tests/test_laps.py`, whole data segment and 3B89 calls, replaced
by `ret`): 95974 single steps identical (4026 divide faults in both), 10000 qualifying
results, 49950 session starts (50 outside a table), and 126800 chained steps with 129
completed qualifying attempts. 38 of 39 planted errors detected; the other cannot change
the result.

Session `live23` (log `work/indy500/live23-laps.jsonl`, `indy500/live/live_laps.py`), every byte
the rebuild writes in 9540-A31F: 414 of 418 sampled passes identical; the other four span
more than one step and match exactly when the rebuild is applied two or three times. All
identical: 4 crossings (practice: first lap counted, a lap of 77.21 s giving 116.56 mph, a
backward crossing; qualifying: first crossing), 5 changes of the pit box flag, 4 session
starts (3 practice, 1 qualifying). The only other change seen across these events is
`9851`, written by 3B89. Compared live only in Unicorn, status `hypothesized`: qualifying
average, completion and ranking (7AC4), losing an attempt in the box, anything in a race.

Between samples the game clock advanced 0.23 s per second of real time (this machine, GUI,
breakpoints active; cause not determined).

## The other cars 0000:8732 (`indy500/field/cars.py`), movement and order status `verified` within the limits below
Records of 44h bytes from `9A5A` (the player) for 33 cars. +0/+2 circular list by distance,
+36/+38 race order (behind/ahead), head `9A50`; +4 laps left; +5..+7 position counting down
(+6 is the distance to the line); +8 lateral * 16; +0Ah lean and +10h its rate; +0Ch speed;
+0Eh lateral speed, +28h its rate; +12h acceleration, +14h and +16h drag factors; +18h bit 0
finished; +1Bh laps until the behaviour changes; +1Ch time at the line, +40h and +42h gap in
time and laps to the leader; +24h target lateral; +26h behaviour routine; +2Ch laps done.
Player race place `9A52`; gaps shown `9A48`-`9A4D`, shown car `15DC`.
- 8732, every step: 92DB; 8735-875E moves every car (no tyre physics); a car passing the
  line (8655-872A) is timed, loses a lap to go and may change behaviour; 8764-888A keep both
  lists in order; then, not rebuilt, 96D5 and 981A for the cars in the list at `99AC`, 985E
  (unless byte 0272 is 1), 89BA for 4 cars a step in rotation (`9A30`), 88E5 for the player
  record, 9D63.
- 89BA calls the behaviour of the car, which returns the target lateral, then 89BF-8A65
  steer toward it and update the speed. The player record's behaviour: 8918.
- Behaviours seen assigned: 8A66 driving (chooses among three lines at SS:53B0, 561C,
  5888, avoiding occupied ones), 8C8F, 8F0A, 8918, 910C, 9614. Not rebuilt.

Compared in Unicorn (`indy500/tests/test_cars.py`, whole data segment): 5000 single movements,
3000 chained steps, 25000 steering calls, all identical; all 18 planted errors detected.

Session `live24` (a race, 11 minutes, log `work/indy500/live24-cars.jsonl`,
`indy500/live/live_cars.py`), every byte the rebuild writes: 266 movement passes, 1084 steering
calls, 89 laps completed (87 by other cars, 2 by the player) and 58 changes of
race order, all identical except six that span more than one step (the exit was taken from
a later pass): five movement passes (800000-930000 cycles) and one lap (4 million cycles). In the
five, applying the rebuild twice leaves differences only in fields the steering changes in
between (position, lateral, lateral speed, lean), so they are explained, not proved. Seen once:
a change of behaviour at a lap. Not covered live: the finishing flag and the laps-left
counter reaching zero, the player leading, an overtake involving the player, the overtake
at the line (87AF), qualifying and practice. Status `verified` for what was covered.

## Driving behaviour of the other cars 0000:8A66-8C33, 910E, 9200, 93F4, 6056 (`indy500/field/behaviour.py`), status `verified` within the limits below
Each car follows one of three lanes (lateral tables SS:53B0, 561C, 5888 indexed by the
distance round the lap in steps of 128; limits SS:5AF4, 5D60). Per call (four cars a step):
- Every 16 calls (`+35h`) a chance of an incident: a random number (`6056`: a lagged
  additive generator over the words 98A0-990D, indexes 990E and 9910) at most 2, or 18 in the
  stretches flagged by the byte at SS:5FCC (255 for blocks of 256 units of distance 27-42,
  51-65, 105-119 and 128-143: the corners and the ends of the straights; 0 elsewhere), in
  65536. An incident adds a random amount to the lean rate and goes on to 9C68 and the
  behaviour 9614 (not rebuilt).
- 910E: free range of lateral positions `9A42`-`9A44` from the cars within 180 units behind
  (the previous in the list, three at most) and the lanes blocked by cars within 180 ahead
  (target within 340h of a lane); a crashed car (behaviour 9614) is ignored; cars farther than
  90 count only if they close in. 9200: pressure from behind on each lane (cars within 1000,
  `9A3A`/`9A3C`/`9A3E` for lanes 0, 2, 4, at most 708h). `+12h` acceleration = base (`+22h`)
  minus the laps counter minus the pressure of the chosen lane.
- The lane is kept or changed by a table of masks at DS:2C05, 2C0B, 2C11 (the wanted lane
  `+20h`, then the middle one, then 0 or 4 chosen by a random number); the target is the
  lane's lateral unless outside the free range, then the nearest lane to the edge.

Compared in Unicorn (`indy500/tests/test_behaviour.py`, whole data segment, the returned lateral
position and the incident): 20000 situations (4886 incidents, 1380 with no room) identical.
37 planted errors: 29 detected, the 8 others change nothing (a limit written with an equal
value, odd values never compared with an even constant, a tie between lanes with distinct
lateral positions).

Session `live25` (a 10 lap race, 18 minutes, log `work/indy500/live25-behaviour.jsonl`,
`indy500/live/live_behaviour.py`): 2520 calls caught at their start and end, every byte the
rebuild writes plus the returned lateral position. 2465 identical. Of the 55 others, 50 span
two calls of the behaviour (the car counters of two cars changed; the exit taken was the
next call's): the first call's own bytes agree and the rest belongs to the second car. The
Unicorn run of the original on the same starting state gives the rebuild's answer in the
cases tried (8 of 8). Five are unexplained: memory identical, only the value returned in AX
differs (small lateral values, 624 to 4880, toward the infield); four of them are cars
already in the behaviour 8C8F (finished cars; it jumps to 8A66 at 8CA4 when the distance is
at least 2F2Bh and goes on elsewhere otherwise) and one a car in 8A66 itself. To be settled
when 8C8F is studied. No incident was caught (about 2% of the calls were sampled). Status
`verified` for the lane choice, traffic and pressure in 8A66; the incident part is
compared only in Unicorn.

## Special behaviours of the other cars 0000:8C35-9039, 8918, 929A (`indy500/field/special.py`), status `verified` within the limits below
The behaviour pointer `+26h` holds one of 8A66 (lanes), 8C35 (follow a car), 8C8F (the
route to the pits), 8F0A (the route plus the pit queue), 910C (retired: `pop ax; ret` drops the
return address, so 89BA ends without steering), 9614 (crash, not rebuilt) or 8918 (the
player's record). Names are readings of the code.
- 8C8F: when the counter `+1B` runs out, a service time `+31h` is drawn (the random word:
  128 to 255, halved outside practice, and 24-39 if its high byte is above 19h); cars past
  `2F2Bh` drive on the lanes (8A66). The distance to the car's stall `+2Eh` selects: stopped
  (at most 1): speed cleared, a delay added; up to 150 units: a deceleration that stops the
  car in the distance left (roll table SS:6113 * 348h / distance) and lateral 270h (the pit
  box lateral 39 * 16); up to 4000: the same, then the road; up to 9000: leave the lanes
  (lane 0); beyond: the lanes. The road to the pit lane has lateral targets 0BC0h, 0FC0h,
  1310h or a ramp, by distance round the lap; cars are given way to (8E72).
- While the service time runs the car stands still (`+12h` = 0); outside practice a car
  with the finished flag becomes retired (910C) and one with a service time of at least 60h
  retires by 8F3A: a failure reason is drawn (a table of 11 reasons with widths 13h, 8, 7, 7,
  7, 4, 6, 3, 1, 1 and the rest, of a random number below 64) and kept in `+34h`.
- 8F0A: when `+2Dh` changes, the car joins (8FC7) or leaves (8FA2) the queue of cars waiting
  for the pit lane (`+2Ah` = car ahead, `9A46` = last in the queue, 929A = distance to it
  taking laps done `+2Ch` into account); 8C38 keeps the car behind the one it follows.
- 8918: the player's record is flagged on the road (`+2Dh`) by speed, lateral and distance.

Compared in Unicorn (`indy500/tests/test_special.py`, whole data segment, AX, incident, faults):
14000 situations over 8C8F, 8F0A, 8C35 and 8918 identical, then 2500 of the whole 89BA
(behaviour plus steering) identical. 53 planted errors: 40 detected, 5 equivalent (even
values compared with odd constants, a table value written twice) and 8 whose boundary value
the generator does not reach (an exact distance of 50 or 1000 between neighbours, a
brake value equal to the one stored, `along` exactly 91AAh in the queue search).

Session `live26` (a 10 lap race of 35 minutes, log `work/indy500/live26-behaviour.jsonl`,
`indy500/live/live_behaviour.py`), the whole 89BA from its start to the return to 88C7, every byte
the rebuild writes: 4967 calls. 4467 identical, 422 not compared (the crash behaviour 9614,
not rebuilt: 9% of the calls, many cars had crashed), 78 different. Of the 78, 67 changed the
records of two neighbouring cars (the car and the next record, which the loop of 88BF
handles in turn): the exit caught was the second car's. Replaying the rebuild for both cars
in order gives the original's bytes exactly in all 67. The other 11 span a whole step
(660000-830000 cycles) or a crash, and cannot be replayed. Covered: the lane behaviour
(3734 calls), the pit route 8C8F (488 calls, five cars becoming retired, six stopping in
their stall, the service timer), retired cars (318, nothing written). Not covered live: 8C35,
the pit queue 8F0A, the failure reasons (8F3A) and the queue routines.
Status `verified` for what was covered.

## Contacts between cars and the start of a crash 0000:981A-9848, 9A6A-9CBE (`indy500/field/crash.py`), status `hypothesized`
- 981A: for a crashed car, the cars up to 40 units ahead and behind (distance by 93F4) are
  tested once per step: 9A6A keeps up to 32 pairs already dealt with (`99AE`, `99B0`).
- 9AA0 and 9AB8: two cars touch when their lateral positions, seen with their lateral speeds,
  differ by less than 270h. The closing speed (`99AA`, half the speed gap divided by 4 plus
  the lateral speed gap) below A0h is a light touch: the lateral speeds are swapped when they
  oppose the contact side, the speeds are shared when they oppose it along, and the lean
  rates are halved. From A0h it is a hard hit: the lean rates change, the lateral speeds
  and the speeds are exchanged with weights from the distance (`99A6`, `99A8`), and the other
  car crashes (9C68). The effect routine C8D1 is called with the contact point, the closing
  speeds and the weights; it makes the debris and raises the crash sound level (`A882`) and
  is not rebuilt. The player's record takes part but is never zeroed.
- 9C68: a car that is not already crashing (behaviour 9614) nor the player is put in the crash
  state: a camera entry (`2F42`: 300 steps, car), reason 18h in `+34h`, linked in the list of
  crashed cars `99AC` through `+32h`, and taken out of the pit queue. Byte `A51D` = 4Bh when
  no pit is open.
- 9D63 (end of 8732) is not game logic: it copies the cars into a circular buffer (the
  replay) and, in a race, counts down the camera entries (`2EB8` = the car to show).

Compared in Unicorn (`indy500/tests/test_crash.py`, whole data segment, carry, the arguments of
C8D1 and the calls of 4F52): 6000 cases each of 981A, 9AA0, 9AB8 and 9C68 identical (1416
with effects), then the parts below.

## Crashed cars, the player's contacts and the whole field step (`crash.py`, `player.py`, `field.py`), status `hypothesized`
- 9614, the crash behaviour (it drops its return address like 910C: no steering): the lean
  rate is pushed toward the side it leans on, the speed falls by a drag made of the grip curve
  `0962`, the tables SS:6067 and SS:6113 and the record's drag `+14h`; at zero the car stops
  (all rates cleared). 96D5 keeps a crashed car between the walls given by 9589 (tables
  SS:1402, 17E2 by distance, with fixed values near the start of the lap and the pit entrance),
  kills its speed when it presses on a wall and puts it back on the track side of the pit wall
  (distance 9024-9088 and 9556-95BA). Both call C8D1 for the sparks.
- 92DB, every step: the player's record takes the real car's lateral position (times 16),
  the heading relative to the road and the distance round the lap; its speed is the difference
  in distance (low byte times 256, `99A0`); when the real car crosses the line (`95C6` bit 0)
  the record gains a lap and moves up the circular list, with the race order updated as in
  8732 (place `9A52` falls by one).
- 985E: contacts of the player's record with the cars within 40 units (80 when `99A0` is
  negative, with the speeds of the two records added to the distance); after each contact 9949
  gives the real car the speed and direction of its record (length and angle of the record's
  speed and 8 times its lateral speed, plus the track angle), may damage it (`985B` bit 1
  set, closing speed from FAh, table at 152E or 1536 by the octant of the hit: events 20h
  and 24h of 4F52) and jolts the camera, the steering (clamped to +-0C80h) and the yaw rate.
- 8732 as a whole (`field.py`): 92DB, movement and order, walls of the crashed cars, the pair
  list cleared, 985E (unless `0272` = 1), contacts of the crashed cars, the behaviour and
  steering of four cars (`9A30`), and the player's record behaviour every eight steps.
  Not rebuilt: the replay buffer and the camera (9D63), the crash sound level and sparks (C8D1:
  only their arguments are returned), and the branch for `0272` = 1.

Compared in Unicorn: `test_crash.py` 2000 each of 9589, 9614, 96D5, 985E, 9949 and 92DB
identical (635 with sparks, 365 with events); 90 mutants over the crash, wall and player
routines were all detected except boundary values that change nothing. `test_field.py`
(`field.py` against 8732, whole data segment, sparks and events): 40 random fields of 40
steps each, 1600 steps identical, 284 with sparks, 142 cars crashed. A test run that went
astray in the original wrote over its own code and corrupted later runs until the test
restored it after every fault.
Session `live28` (a race played by hand, log `work/indy500/live28-field.jsonl`,
`indy500/live/live_field.py`, the whole data segment read at the start and the end): 9 calls of
8732 caught, 7 of them (about 2000 cycles each) identical in every byte the rebuild writes. The
other two took about a million cycles and changed the car's own physics and 2000-3000 bytes
elsewhere: they are not one call (the stop at the return address came a frame later), and
the two replays of their start state in Unicorn give the rebuild's result, not the live one. The
script now skips samples of more than 100000 cycles. The comparison stopped after nine samples
both times with a timeout of the emulator, which was loaded and at 100 degrees. Contacts
(`live_contacts.py`) have not been run live yet: pending.

## The start of a session and the race rules (`plane.py`, `start.py`, `rules.py`), status `hypothesized`
- 9414 (`plane.py`): the exact conversion of a position on the track (distance round the lap,
  lateral position) to the plane (x, y), the height and the direction of the road, for the
  two straights, the two chutes and the four banked corners (tables SS:3B64, 1BC2, 3AB2). The
  rough inverse used for drawing agreed with it on the four starts seen in play.
- 6036: the random numbers (`98A0`-`990D`) are filled from a seed (`9865`): ax + 3, xor with
  the seed, rotate left, 55 words.
- 7CED: every record is cleared and gets its own drive, from a table of 15 bytes per car at
  DS:2322 (acceleration, drag and corner drag between a base and a range, drawn from the
  random numbers), a stall in the pit lane (`+2Eh`, from 9A65 stepping back by 96h) and the
  behaviour 910C (parked). The player's record is at the pit box (9A65, lateral 270h).
- 7B25: practice places each of the 32 other cars with a 23% chance every 4B0h along the lap
  (speed 3A98h) and links them after the player; qualifying leaves the player alone, moving
  (1770h, 2080h, speed 3A98h); a race puts the cars in rows of three (lanes 0, 2, 4, each row
  255h further and 237h slower than the one before, from 12Ch and speed 32C8h, plus a random
  amount) in the order of the qualifying list built by 7AC4, the player in his place. 9CBF
  clears the camera queue. The player's plane position is returned in AX and BX.
- Race rules, every step of a race (3639-3715, `rules.director`): the finish of the player
  shows the standings and the winner effect; without the yellow flag rule (`985B` bit 0, only
  in the long races) a crash only shows the flag for 75 steps; with it, 75 steps after a crash
  the yellow flag starts (7E43): all cars queue behind the leader (`+2Ah`), cars far from the
  end are sent to the pits at random, drivers follow (8C35, 8F0A), and the player's throttle is
  limited (`9845`) by a behaviour (893E) that keeps him behind the car ahead. The crashed cars
  are towed away one by one (7F02) once the player is 2000 units away, and the green flag
  (7F4D) comes back when the leader is between FA0h and 1770h; the white flag shows when the
  leader has one lap left.

Compared in Unicorn (whole data segment): `test_plane.py` 40000 positions, `test_start.py`
600 starts (200 of each session), `test_rules.py` 4000 cases of the flags, the yellow flag,
the tow, the green flag and the player's behaviour. About 40 planted errors in the rules, the
start and the plane were all detected except four: three change nothing (a car sent to the pit
route directly instead of through the following behaviour, a boundary where the road is
continuous, a zero gap) and one needs a random number exactly equal to a limit.

## Driving program with the other cars (`indy500/frontends/topview/view.py` and `car.py`)
`E` starts a race and `L` chooses its length (10, 30, 60 or 200 laps: the yellow flag from 30 laps, damage from 60), with the
32 other cars: each step runs the physics, the laps (312F), the field (8732) and the flags.
The cars are drawn from their records (blue; grey when crashed or retired), the place and the
laps left are shown, and the yellow and last lap flags are announced. A race without a
qualifying puts the player last. Only the cars in the circular list are drawn (the others
are parked, with old values in their records); the map shows them all. User report: it works.
Seen without the window: 2250 steps of a simple driver
(10 laps race) run in about a second, with a crash among the other cars.

## Sound devices and the launch options (read in the code, status `hypothesized`)
- The command line is read at 0741-07D3 (the PSP at 80h); each letter after `/` (any case)
  sets a bit of the word `0270`: V, E, C (with 1 or 2), T, M = video adapters (VGA, EGA, CGA,
  Tandy, MCGA; bits 1, 2, 4 + 400h/800h, 8, 10h), and for the sound A = 20h, P = 40h, R = 80h,
  S = 200h. The rest of a word is ignored: `/ad` is just `A`. RUNME.BAT runs `indy.exe /ad`.
- 095D detects a Tandy (BIOS signature) and, if no sound letter was given, sets bit 100h.
- C1ED (sound start, called at 08AA) chooses the driver from the bits: R -> item 1, A -> item
  2, none of 20h/80h/100h with the others clear or P -> item 3, Tandy -> item 4. The item is
  read from INDY.1 (a table of 34 offsets, items 1 to 4 of 2209, 2693, 1163 and 2498 bytes,
  compressed; the first 4 bytes are the size when unpacked) into the segment 2FC7h (relative
  to the load segment) by the loader in the first segment (0139h opens an item, 0192h reads
  it, 01A8h allocates). The music data (item 0, 6688 bytes) goes to a second segment
  (`A820`). A table of twelve far pointers at `3950` (3 bytes apart) holds the entry points
  of the driver; `call far [3978]` starts it.
- Driver contents (ports seen in the packed items and in the unpacked AdLib driver in a
  session memory dump): item 1 the MPU-401 (330h, 331h: Roland), item 2 the AdLib (388h; the
  Sound Blaster plays it too, its FM chip being the same), item 3 the PC speaker (timer
  42h, 43h and 61h), item 4 the Tandy (C0h). No digitised sound was found. S (200h) adds 2
  to `A886` and 1 to `A887` and its use is not known. CTVDSK.DRV in the folder (Creative
  Voice driver, 1992) is not named in the executable and belongs to the later files.
- The archives (`indy500/core/archive.py`, `indy500/tests/test_archive.py`): a table of 32-bit
  offsets (INDY.1: 33 items, INDY.2: 160, the last offset being the file size) and, for
  each item, its unpacked size (32 bits) and a stream of the LZSS method: a ring of 4096
  bytes filled with spaces and written from 4078, flags bytes read from the lowest bit, a set
  bit a literal, a clear bit two bytes (position low byte, then position high 4 bits and length
  less 3), lengths 3 to 18 (loader 0000-01C3, unpacking CBB3-CDEF). All 193 items unpack to
  their size and use their packed bytes exactly; the AdLib driver (INDY.1 item 2, 3648 bytes)
  equals the copy in the memory of a session except 111 bytes in data areas (variables).

## Settings files and the initial state (`indy500/race/settings.py`, `boot.py`, `gamefiles.py`)
- A settings file (DEFSET.1-3: the three teams' defaults; SETTING.1-3: saved by the player) is 27
  words (54 bytes). BAE6 reads it into 3606; BB39-BB91 copy each word to the variable named by a
  table of 27 addresses in the data segment (`35D0`) and apply the items from 23 down to 1 as
  if their keys had been pressed (`3BAA`, with the same permission test: outside practice only
  in the pit box). Order of the words: front bar `9805`, rear bar `9811`, boost `984B`, fuel
  `9796`, front wing `9630`, rear wing `962C`, compounds (rear left, rear right, front left,
  front right), stagger `984F`, pressures, shocks, camber (the same wheel order) and the four
  gear ratios `9782`-`9788` (the file keeps all four; applying recomputes three of them from
  the fourth). The names of the files are in a table at `358B` (SETTING.1-3, then
  DEFSET.2, DEFSET.1, DEFSET.3). `load_settings` rebuilds it and was compared with the original
  in Unicorn (`indy500/tests/test_settings_file.py`: practice, qualifying and race, 4 planted
  errors detected).
- The initial state needs no recording of a game in play: the data segment of the executable
  already holds the initial values (tyre counters, grips, resistances...), a settings file gives
  the car, and `boot.start_session` (the part of the program's reset that is game logic: seed
  of the random numbers, the field, the session start) places the cars. The 23 bytes that
  still differed from a car recorded in play were free-running counters and smoothed values:
  tyre heat and pressure counters (10 and 40 steps), the grip and resistance they last
  computed, the decimals of the fuel, the weight transfers and the smoothed boost; they only
  depend on how long the car has been running.
- Everything is read from `work/indy500/run` (see CLAUDE.md, `scripts/prepare_indy500.sh`); the
  tests that used recorded states now generate them (`indy500/tests/generated.py`).

## The sound system (read in the code, status `hypothesized`)
- Two layers. The game's own layer is in C1ED-C640: the handler of the timer interrupt calls
  `C3A3` (from 116B and 11D4), which calls the routine whose address is in `A822`: `C2E6`
  (nothing), `C3B4` (the music: tick of the sequencer of the driver) or `C3B9` (the sound of
  the cars: it smooths the sound variables `A864`-`A880` and calls the driver). The driver
  is in the segment of its own loaded by C1ED (see the sound devices above). The twelve
  jumps at its start are called as far calls through the table `3950`: 0 tick of the
  sequencer, 1 start the music (CX = segment of the music, item 0 of INDY.1), 2 stop it,
  3 prepare the effects (called by C5A7), 5 update the engine sounds (from C472 with DI, SI, BP,
  BL, BH, DL, DH and AX read from `A864`-`A880`), 6-9 one-shot effects (DL = the strength, taken
  and cleared from `A882`, `A883`, `A884`, `A885`: `A882` is the crash level), 10 nothing and 11
  reset of the chip.
- The AdLib driver (3648 bytes, item 2 of INDY.1) is a sequencer of the 9 FM channels of the
  OPL2 (the ports 388h and 389h, with the delay loops that the chip needs) and a few effects
  made with 4 of the channels. It was run in Unicorn (`indy500/tests/adlib_oracle.py`): the
  reset writes 181 registers, the start of the music 165, 1200 ticks of the title music 3429, an
  update of the engine sounds 12 (the frequencies A0-A3 and B0-B3 of four channels and the
  levels 43h and 44h), a one-shot effect 3.
- Rebuilt in `indy500/drivers/adlib.py` (the driver keeps its tables and variables in its own code
  segment, so the rebuild works on a copy of the same 3648 bytes at the same addresses):
  reset (21h), stop (06h), start and stop of the engine sounds (09h, 0Ch), update (0Fh) and the
  four one-shot effects (12h-1Bh). The engine sounds are channels 0-3 of the chip: four
  frequencies (rpm and the like, scaled by a word per channel in a table at 340h: 1590h for
  three channels, 243h for the fourth, so frequency = value * scale >> 13, with the octave
  bits taken out in B0+) and four levels (the carrier's level is `((v >> 1) ^ 3Fh)`). The
  effects are small scripts (388h, 393h, 39Eh, 3A9h): 83h = a note (length, start frequency,
  step), 81h/82h = repeat the note n times (82h also re-keys the note), 80h skips a byte, 85h
  restarts, 84h ends. Compared with the original in Unicorn (`indy500/tests/test_adlib.py`:
  writes to the ports and the whole block after each of 15000+ random calls, 40 runs half of them
  with random scripts and instruments): identical; 9 planted errors in the rebuild all detected.
- The music sequencer (start 03h, tick 00h, with the instrument loader BC6) is also rebuilt. The
  music is item 0 of INDY.1: a word at 0 with the offset of the first message (it is also
  the loop point), a byte per voice at 22h-2Ah saying which channel of the music that voice
  plays (9 = drums), then MIDI-like messages each followed by a wait in ticks (0 = the next
  one at once; running status is used): 9n note on (velocity 0 = off), 8n off, Cn program change,
  En pitch bend (two 7-bit bytes; the bend multiplies the frequency of the voice
  `(f * bend) >> 13`, with 2000h as no bend), An/Bn/Dn ignored (two data bytes skipped), FCh
  followed by 80h = loop, otherwise the music ends. A note takes the first free voice of its
  channel, or the voice that has been sounding longest; the volume of the note comes from the
  velocity (`level - velocity/4`), the pitch from a table of 96 words at 26h with the
  transposition of the instrument (byte 9). Drums (channel 9) have a fixed pitch and a voice
  per note number (table 22Eh). Compared with the original in Unicorn
  (`indy500/tests/test_adlib_music.py`): 4000 ticks of the game's own music and 40 random (400 ticks each)
  musics with random instruments, writes and block identical after every tick; 19 of 20
  planted errors detected (the one that survives is equivalent: the state it depends on never
  occurs).
- The game's layer over the driver (C2E7-C640) is rebuilt in `indy500/sound/layer.py` and compared
  with the original code in Unicorn (`indy500/tests/test_sound_layer.py`: 3000 random cases,
  calls to the driver and the whole data segment identical; 21 of 21 planted errors detected).
  The flags `A886` (bit 0 engine level muted, 1 option, 2 music running, 3 music wanted),
  the counters `A887`/`A888` (nested requests to stop and start) and the dispatch word `A822`
  (idle C2E6, music tick C3B4, car sounds C3B9) are changed by the routines C4AF (to music), C4C2,
  C4CD, C4DD (start the music when the counter reaches 0), C4FD, C52A, C540 (leave the music and
  start the car sounds: reset of the chip if the music ran, engine start) and C5B2 (stop).
  The car sounds step (C3B9, every timer tick) adds the steps `A86A`, `A86C`, `A86E` to three
  positions `A864`, `A866`, `A868`, keeps `A87F` as a saturated sum of itself and `A880`, every
  30 ticks adds a random wander (-1024..1024) in `A878` to the base `A876`, and calls the
  driver update with the three positions (limited to 0800h-7FFFh), the sum limited to
  1C00h-2400h, the levels `A87D` (0 when `A886` bit 0), `A87C`, `A87E`, `A87F`; then the one-shot
  effects `A882` (crash), `A884`, `A883`, `A885` are passed to the driver and cleared.
- The engine of the player and the two nearest cars (3360-362F, every frame, rebuilt in
  `indy500/sound/car_sound.py`, compared with the original in Unicorn on 3000 random fields with
  the cars at the limits of the hearing range: whole data segment identical; 22 of 24 planted
  errors detected, the other two are equivalent). The engine: `A86A` is a quarter of the gap
  between `3 * rpm` (three quarters of it with the first gearing) and the smoothed `A864`; the
  level `A87D` is `(9844 >> 4) + 73h`. For other cars: the first live car ahead in the list
  (distance 0..2000 along the lap, in units of 2) and the first live car behind (distance -1999..-1)
  take one of two slots (`A87A` is the active one); the pitch is `-(c / (|d| + |x| + 1) - D3h)` with
  `c = d * closing speed + y * x` (x, y the lateral position and speed gap divided by 32), scaled
  by a table indexed by the car's speed byte (`2F6A`), with a ring of eight values to smooth it; the
  level is `7D64h / (|d| + |x| + 1)` (6Ch if close).
- In the driving program (`indy500/frontends/platform/audio.py`) the frame calls `car_sound.engine_and_nearby`
  after the field step, a timer of 60 Hz runs `SoundLayer.timer`, and a second thread renders the
  writes of the driver with the software OPL2 and pipes the samples to aplay or pw-play. Not yet
  heard against the real game: the sounds that the program lacks are those of the effects
  (C8D1) and the options of the sound menu.
- Who sets the sound variables (the rest is not rebuilt): `A876` and `A87F`/`A880`
  tyre squeal (physics/tyre_forces.py), `A882` (crash, blowout and failure marks, in physics/tyres.py and
  physics/engine.py), the engine and other cars sound in A4C0-A622 (uses the per-car table at 2F4C and
  the distance to the viewed car), 3380-339A (`A86A`, `A87D`), 2815 (`A880`), the effects in
  C8D1.. (`A882`) and the initial values in A0FE-A11F.
- The chip: `indy500/hardware/opl2.py` is a software OPL2 written from the published description
  (not bit-exact: the envelope is computed in dB in blocks of 64 samples; the rhythm mode is
  absent because the game does not use it). The tremolo (210 steps of 64 samples, 1.1 or 4.9 dB) and the vibrato (8 steps of 1024
  samples; the change of the frequency number is `(fnum >> 7 & 7)`, halved on odd steps and
  again with the low depth) follow the chip's own counters. The engine's instrument has both on; with
  the vibrato of an earlier, smoother model the user heard it as a wobble. `indy500/frontends/platform/music.py` runs the rebuilt driver at 60
  ticks a second (the timer of the game: PIT divisor 4DAEh, with the BIOS tick chained every 3.3
  ticks) into it. Rendering is about three times faster than real time.
- To rebuild: the game's sound variables (from the physics: rpm, tyre squeal, the other cars
  by distance, the crash level), the driver (sequencer, instruments and effects), then the
  OPL2 itself to make a sound. Only the second can be compared with the original, through the
  writes to the chip.

## Car settings and pit changes 0000:3AA0-4209 (`indy500/race/settings.py`), status `verified`
Keys go through tables in the data segment: `1562` item opened by F1-F10 and by 3B89 with
45h (item 23, the pit board: the call made when braking in the pit, formerly read as a
sound), `156D`/`1589` next and previous component, `1436` Enter, `14A6` ".", `14DE` ",",
`146E` apply. `9851` selected item, `9560` 0 practice, 1 qualifying, 2 race, `9855` bit 0
standing in the pit box, `9854` redraw request.
- 3BB4, for every key: outside practice only in the pit box; in a race never items 14-22.
- Items, wheels in the order front right, rear right, rear left, front left:
  2 fuel (`9796`, steps of 5 gallons up to 40; applying sets the tank, mass = fuel + 7500
  and clears damage bit 20h); 3/4 front/rear wing (`9630`/`962C`, 17 positions);
  5-8 tyre compound (`9648` + 24h per wheel, 0 soft - 2 hard; a change mounts a new tyre);
  9 stagger (`984F`, +/-1000 in steps of 100, takes effect when a rear tyre is mounted);
  10-13 pressure (record + 16h, 512 units per psi if the 20-40 limits are psi);
  14-17 shocks (7FFh-FFFh); 18-21 camber (-280h to 80h); 22 gears (`9782` = fourth ratio
  * 100, 2.80-4.90; the other three follow in fixed proportions); 23 pit fuel; 24-27 pit
  tyres (Enter).
- New tyre: compound tables `1516` (heating, front scaled by B99Ah), `151C` (best
  temperature: 239, 249, 259 F), `1522`/`1528` (rear/front, record + 0Ah = `9654` onwards, the base grip limit of
  the wheel, read by the wheel slip, engine and tyre force blocks), wear 700 rear or 850 front, temperature `963C`, pressure = setting * temperature / air.
- Keys 1-9: boost `984B` = BFFFh + 800h per step. Anti-roll bars `9805`/`9811`: 9 positions
  400h-2000h. Shocks and bars feed the suspension sums (3AFA).

Compared in Unicorn (`indy500/tests/test_settings.py`): 200000 key presses, whole data segment:
191961 identical, 5025 divide faults in both, 3014 not compared (compound outside its
table). 27 of 28 planted errors detected; the other (front heating factor + 1) gives the
same three values.

Session `live21` (practice, in the pit box, log `work/indy500/live21-settings.jsonl`,
`indy500/live/live_settings.py`): 96 key presses, 94 identical in every byte compared. In one of
the other two only the counter `9865` differed. The other spans a whole step (534203
cycles): the "," on item 7 plus a "." probably handled in between, whose return was taken
for the first one; rebuilding both keys leaves only bytes written by the step. The script
now also compares the stack pointer. Covered: items 2, 5-22, all boost and anti-roll bar
keys, Enter on items 2, 5 and 9.

Session `live22` (log `work/indy500/live22-settings.jsonl`): 48 key presses, 43 identical;
wings and pit board in practice (items 3, 4, 23-27), and items 3, 14, 15 in qualifying out
of the pit, where nothing changed, as rebuilt. In four of the five others only `9865`
differed; Enter on item 24 spans several steps (2517426 cycles, item already moved on) and
the differing bytes are ones the steps update. Not covered live: race, qualifying in the
pit, Enter on item 23.

Spice86 uses F4 for its own window (reset of the time multiplier), so the game does not
receive it from the keyboard; it can be sent with the MCP tool `send_keyboard_key`.

## Manual and command card (the user's copies, `work/indy500/manual/`, never committed)
They say what to look for; a behaviour counts as confirmed only from the code and the game.

Values that agree with the rebuild (arithmetic on a state recorded in play):
- Track: 5/8, 1/8 and 1/4 mile sections = the lengths in `along`; banking 9 deg 12' against
  680h = 9.14 deg.
- Fuel: 40 gallon tank, fuel high word about 1280, so 32 units per gallon.
- Tyre temperatures: (degrees F + 460) * 32. Air 17184 = 77 F; best temperatures 22368
  and 22688 = 239 F and 249 F (soft 240, medium 250, hard 260; too hot from 300 = 24320).
- Gear ratios `979E`: ratio * 100 * 65536 / 1199 (see the settings below); the first three
  words keep the proportions of the ratios shown in the manual's example screen.
- Cruise control (C) is cancelled by brake, throttle and wall contact, as rebuilt; Ctrl-S
  changes the sound setting, which explains why S brakes only without Ctrl. Observed by
  the user in the game: it cycles LOW, OFF, ON (the card lists sound on, engine off and
  sound off; LOW is probably engine off).
- Collisions damage the car only in the 60 and 200 lap races (bit 1 of `985B`).
- The pit is marked between two lines by the left pit wall: matches the check at 32D1.

Not explained: the manual gives 2.25 lb per gallon and a car of about 1550 lb; with mass
`9823` = 7500 + fuel high word these do not fit one unit.

To look for in the code:
- Keys not studied: front anti-roll bar +/-, rear ]/[, turbo boost 1-9 (probably `984B`),
  Ctrl-R restart, Ctrl-J centre joystick, F1 lap info, F2 standings, F3-F10 settings
  (fuel, wings, rubber, stagger, pressures, shocks, camber, gears), Esc menu.
- Settings: F3-F7 at any time in practice, only in the pit otherwise; F8-F10 only in
  practice and qualifying. Three teams with different cars; settings files `Settings.1-3`.
- Pit: fuel and each tyre chosen on a board while stopped.
- Qualifying: rolling start before the line, four laps, entering the pit aborts it.
- Race: 10, 30, 60 or 200 laps; 33 cars in rows of three; rolling start; yellow flag for
  2-4 laps after a crash (not in 10 laps), no overtaking; white and checkered flags.
- Retirement reasons shown in the standings (crash, gearbox, bearings and others).

## Step rate and units (from the code, status `hypothesized`)
- The timer handler (110F-119D) derives a 60 Hz tick from any programmed rate: `13EE`
  loses the PIT reload `13EC` at each interrupt and gains 4DAEh (19886, 60.0 Hz) on borrow.
- Each tick decrements `15A5`; at zero it enters 11F0, which starts a step at 1209. The
  step sets `15A5` = 4: a new step every 4 ticks, **15 per second**, deferred while
  `986C` bit 0 is set. Rendering is interrupted by the next step; `9584` was first read as
  a step count, but in `live23` it is 1 in 414 samples and 2 in four: meaning open.
- Consistent with this: fuel, mass and temperature are updated every 15 steps (1 s).
- Plane position unit: half a unit of `along`, so 1/6 ft. Position advances by
  speed / 128 units per step: mph = speed * 15 * 3600 / (128 * 6 * 5280); speed 15289
  is 204 mph.
- Not measured while running.

## Driving program (`indy500/frontends/topview/view.py` and `car.py`)
Top-down view driving only the rebuilt logic at 15 steps per second; starts from a standing
car recorded in `work/indy500/*.jsonl`. Track edges, grass border and barriers are drawn
from the rebuilt geometry. Car size on screen is an addition, not game logic.
The car settings use the game's keys (`indy500/frontends/topview/setup.py`) and survive a restart; the
panel shows tyre temperatures and wear. The units shown (psi, degrees F, gallons) are the
readings described above. Checked without the window: 30000 random key presses and steps
without an error; 10 s from rest on the straight reach 151 mph with boost 1 and 168 with
boost 9.
Checked without the window: the inverse used for drawing agrees with 2D01 within 2 units of
`along` and 1 of lateral; steering left turns toward the infield; 20000 steps of random
input without a stop of the rebuild (about 3300 steps per second).
User report after driving it: the car handles well and the track looks right (the straights
look narrow seen from above, which is hard to judge from the cockpit). The line drawn at
`along` 0 is not the finish line: in the game it lies past the middle of the main straight,
at the scoring tower.

Sessions (`session.py`, `laps.py`): practice starts in the pit box, qualifying from its
rolling start; lap times, qualifying average and ranking and the pit box are the rebuilt
ones, and the pit board opens on the calls of 3B89. Additions: the plane position at a
start (7B25 not rebuilt; the drawing inverse gives the four positions recorded in `live23`
exactly), the practice start on the straight (P), the result box. `laps_and_pit` runs after
`world_step`: 30B2-312E, between the two in the original, writes only 9586-9590 and 9596
(read in the code). Checked without the window: pit board, fuel change kept over a restart,
panels locked outside the box in qualifying, and a whole qualifying attempt by a simple
automatic driver (average 1:44.49, place 33).
User report after driving the version with sessions: it works.

Lap counting (31BA-32CB, see the laps section above): a lap is counted when
`along` crosses 1B13h = 6931 going forward (previous and current at least 1000), 70% of the
main straight, which agrees with the report; `959C` counts the laps and the crossing time
is interpolated. `drive.py` draws the line there. Next to it,
32D1-32F6: standing with lateral below 75 and `along` 6931-7079 is the pit box
(`9855` = FFh).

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

# Car physics (first reading of the code, all hypotheses unless marked)

## Per-frame pipeline (segment 0000, from where the variables are written)
| Code | Step |
|---|---|
| 1297-14C8 | controls: steering, pedals, speed hold, reverse |
| 14C9-1645 | weight, road slope, air forces, grip from wheel load |
| 1646-1C3D | every 10 steps, per wheel: tyre temperature, wear, blowout |
| 1C3E-1D1D | every 40 steps, per wheel: tyre pressure, rolling resistance |
| 1D1E-2141 | road surface, suspension, wheel loads |
| 2142-220D | velocity of each wheel: angle `9610`, speed `9618` |
| 220E-23A7 | velocity of each wheel in its axes, grip, stopping force, sliding sound |
| 23A8-23E3 | steering centring `9837` and step `9839` from the front wheel speed |
| 23E4-2451 | rolling resistance limit and brakes |
| 2452-25C4 | engine speed, gearbox, throttle, drive force of the rear wheels |
| 25C5-26DB | every 15 steps: fuel, mass, engine temperature and wear |
| 26DC-28A7 | tyre forces (see below) |
| 28A8-2A2C | rolling resistance added, work done by each tyre |
| 2A30-2ABA | damaged wheel: force replaced by plain drag (43A8) |
| 2AC0-2B3D | front wheel forces rotated by the steering angle |
| 2B41-2C2A | sum of forces and torque; velocity, yaw rate, heading |
| 2C2E-2C85 | position, velocity angle, speed |
| 2CB0-2CF8 | decay of some values, previous track position |
| 2D01-2FAE | position on the track and walls (see above) |

## Four wheels
Arrays of four words, order rear left, rear right, front left, front right, matching the
bits 01h, 02h, 04h, 08h of `9853`: longitudinal force `970A`, lateral force `9716`,
wheel velocity angle `9610`, wheel speed `9618`.
Evidence: the damage branches 2A30-2ABA test bit n and replace the forces of wheel n; the
sums put wheels 2 and 4 on the side that the yaw torque and the wall normals identify as
the right one; in `live8` exactly the branches for 02h and 08h ran, with a front right
tyre seen to burst. This independently supports the damage table reading.
`960C` and `960E` look like pitch and roll: a damaged wheel adds (+,+), (+,-), (-,+),
(-,-) to them in wheel order.

## Rigid body step (2AC0-2C7D)
- Front forces are rotated by `9598`.
- Body forces: along = sum of the longitudinal ones, across = sum of the lateral ones;
  rotated by the heading `9606` and divided by `9823` (mass), after a factor 256.
- Yaw rate += (rear lateral * `9825` - front lateral * `9827` + (right - left
  longitudinal) * `9829`) / `9823`: lever arms of the rear axle, front axle and half
  track. Below speed 1000 a change of sign of the yaw rate is damped.
- Heading += yaw rate. Position (24 bit, `95F8`/`95FB`) += 2 * velocity, ignored for
  components within +/-12.
- `9598` is zeroed by the wall response: it is the steering angle.

## Motion step 0000:2AC0-2CCB (`indy500/physics/motion.py`), status `verified`
Rebuilt and compared with the original bytes in Unicorn: 200000 random states, whole data
segment; 186892 identical, 13108 divide faults in both.
Comparison in Spice86 (`indy500/live/live_motion.py`, session `live10`, free practice): 371
steps, all identical in the bytes the routine writes; speed 0 to 5752, including 269 steps
below speed 1000, 3 of them changed by the damping of a yaw reversal. Not covered live:
steering values below zero (observed 0 to 3200), damage.
In the same session the car hit the left wall of the pit lane: it acted as the ordinary
inner limit (limit 20, lateral 22, wall normal `C000`), with repeated contacts.

Details beyond the overview above:
- Each product with a sine or cosine is truncated separately.
- When the speed is 12 or less, `96FE` (state of the fourth wheel only) is zeroed.
- `95E6`, `95E8` = old position minus new position.
- Every step reduces each velocity component and the yaw rate by one unit toward zero.

## Tyre forces 0000:26DC-2ABF (`indy500/physics/tyre_forces.py`), status `verified`
Rebuilt and compared with the original bytes in Unicorn: 60000 random states, whole data
segment, all identical; eleven planted errors were all detected.
Comparison in Spice86 (`indy500/live/live_tyre_forces.py`, session `live11`): 695 steps, all
identical in the bytes the routine writes (3 more samples spanned two passes and were
discarded). Speed up to 15289; both the free and the limited case of the friction circle;
8 steps with the left wheels damaged (`9853` = 05h, damage option on). Not covered live:
damage of the right wheels. Steering is not an input of this routine.
Pausing at every step made steering impossible, so the checker now samples one step per
second.

Behaviour of the code:
- Each wheel starts from its velocity across the wheel (`9700`) and a pedal term: rear
  wheels from the brake `9774` and drive `9776`, front wheels from the brake pedal `9847`.
  The slip routines (43C5 rear, 4438 front) split a unit force: sideways share
  across / length, along share pedal term / length.
- Along demand `9740` (rear wheels: brake `9738` subtracted against the slip direction).
- 446D: if the length of (grip `9730`, demand) halved exceeds the per wheel limit
  (`9750` times the wheel record value `9654`+24h*n), both are cut to the shares of twice
  that limit: a friction circle. Both are then multiplied by a per wheel factor
  (`97BB`, `97BD`, `97B7`, `97B9`). Sideways force opposes the wheel velocity angle.
- Rear wheels set the tyre squeal volume (`9860`) when the along velocity is within
  300-3999 and `9774 | 9776` is at least 4001h.
- Rolling resistance `9728`+2n (doubled, times the wheel factor) opposes the along
  velocity `96F8`+2n.
- Work of each tyre (`96EC`+2n) = (along force * side velocity + resistance * along
  velocity + side velocity * side force) * 8, high word. The original adds the second product with two
  `add` instructions, losing the carry between the words; the rebuild keeps this quirk.
- Bit 1 of `9841` (set for reverse) forces the along force of both rear wheels to -500.
- Damaged wheel: both forces become a drag opposite to the wheel velocity, mass * speed / 4
  / 256 limited to 500.

## Wheel slip and brakes 0000:2142-2451 (`indy500/physics/wheel_slip.py`), status `verified`
Rebuilt and compared with the original bytes in Unicorn: 60000 random states, whole data
segment; 56958 identical, 3042 divide faults in both. Planted errors were detected, except
two that cannot change the result.
Comparison in Spice86 (`indy500/live/live_wheel_slip.py`, session `live12`, one step per
second): 201 steps, all identical in the bytes the routine writes (4 samples discarded).
67 of them with the car moving; steering in both directions, backward motion, surface
flags set and side velocities of 300 or more all occurred.
The driver also entered qualifying in this session: the car starts on track at speed
15000 in the fourth gear value (`978A` = 3), with `985B` = 02h.
Open: in the same session some controls stopped responding (`9847` stayed at C000h with
the car still for minutes). Cause unknown: lost key release during a pause, slow host
(CPU at its thermal limit) or game behaviour.
No command stuck in the next sampled session (`live13`); the game was slow but nearly
playable.
Behaviour of the code:
- Wheel velocity = car velocity + yaw rate times a factor (rear 5699h, front 7322h) in a
  fixed direction from the heading for each wheel. `9610` is the angle between the wheel
  and its velocity (front wheels include the steering), `9618` the speed.
- 42F8 splits it: along `96F8`+2n = speed * cos, across `9700`+2n = speed * sin.
- `9726` = mass * 32768 / (2 * `9632`): force that cancels one unit of velocity.
- Largest stopping force `9738`+2n = |along| * that factor, capped at the wheel limit
  (`9654`+24h*n). Sideways grip `9730`+2n = wheel limit * curve(slip angle), capped at
  |across| * factor. The curve is a table at DS:0962, one word every 100h of angle,
  interpolated; angles beyond 4000h are folded.
- `9708` = average rear wheel velocity along the wheels (input of the engine code).
- Sliding sound: `9862` from the slip angle, reduced for side velocities below 52Ch, ORed
  into `9860`; `985E` grows with the speed of each sliding wheel. Only the first wheel
  subtracts 300 from the side velocity before scaling; the others only compare with 300.
- Brakes: rolling resistance is limited to the stopping force; the rest times the brake
  pedal `9847` gives the brake force (rear wheels use 3/4 of the pedal, `9774`).

## Engine, gearbox and fuel 0000:2452-26DB (`indy500/physics/engine.py`), status `verified`
Rebuilt and compared with the original bytes in Unicorn: 60000 random states, whole data
segment and events, all identical. Planted errors were detected except one that needs
extreme values to change the result.
Comparison in Spice86 (`indy500/live/live_engine.py`, session `live13`, one step per second):
106 steps, all identical in the bytes the routine writes (1 sample discarded). All four
gears, gear changes up and down, rpm 1000 to 5787; 9 samples ran the part executed every
15 steps. Not covered live: engine failure, empty tank, damage, engine warning.
Behaviour of the code:
- Engine speed `977A` moves toward average rear wheel velocity `9708` * gear ratio `9780`
  by at most 250 per step, not below 1000 unless bit 20h of `9853` is set.
- Automatic gearbox: gear `978A` (0-3) goes up at `97A8` rpm, down below `97AA`; ratios in
  four words at DS:979E.
- Force available = (`97AC` * rpm^2 term - `97AE` * rpm^3 term) / wheel velocity, at most
  6000.
- Throttle = pedal `9843` (limited by `9845`) * `9849`, which follows `984B` slowly
  (engine power setting, perhaps boost). `9843` and `9847` (brake) take the same values in
  the recorded sessions: 0 to C000h.
- Drive force = throttle * force available, split between the rear wheels with a
  difference given by `984D`, each divided by the wheel factor and capped at its limit.
- Every 15 steps: a mixture value `977C` (follows the throttle) times rpm and speed gives
  the fuel flow `9798`; fuel `9794:9792` drops by 17 * flow and counts as empty when the
  high word reaches zero; mass `9823` = high word + 7500.
- Engine temperature `978C`: cooling from the difference to `963E` and from the speed
  `9624`, heating from the fuel flow; never below 5120h.
- Engine health `9790:978E` loses (rpm above `97B0`)^2 * flow * (temperature above 4FC0h)
  * `97B2`. Below zero: damage bit 10h, event 20h. `97B4` is a warning flag.
- A broken engine (bit 10h) or an empty tank sets bit 20h (no drive); empty tank sends
  event 1Ch.

## Road surface and suspension 0000:1D1E-2141 (`indy500/physics/suspension.py`), status `verified`
Rebuilt and compared with the original bytes in Unicorn: 30000 random states, whole data
segment (29508 identical, 492 divide faults in both), plus 851968 direct calls of the
surface routine 420A covering every distance along the track. Planted errors were detected
except one that cannot change the result.

Comparison in Spice86 (`indy500/live/live_suspension.py`, session `live14`, one step per second):
99 sampled steps identical in every byte the routine writes, 4 discarded (the exit belonged
to another pass), no difference. Covered: 102 wheel samples off the asphalt (up to all four
wheels), 30 on the rough strip near the inner edge, 107 changes of height.
Limits: only distances 10197-15151 along the lap, lateral position always positive
(106-640), no wheel with zero load. The surface routine for the other stretches is covered
only by the Unicorn comparison.
Behaviour of the code:
- The four wheels are placed on the track (`9758`+2n along, `9760`+2n across) from the car
  position and the angle between heading and track.
- 420A: grass or kerb depends on the distance along the lap; the inner edge of the asphalt
  moves between stretches. Off the asphalt the height comes from a bump table (DS:09E6);
  near the inner edge it alternates +/-80h every 80h of distance.
- Off the asphalt: grip factor `9750`+2n times 6666h (about 0.4), rolling resistance
  `9728`+2n + 8F5h; flags in `9863`.
- A change of height is added to the wheel's base load `9634`+2n.
- Weight transfer: total lateral force / 5 and total along force / 8 drive four transfers
  (`97C3`-`97C9`), approached with damping and decaying by one per step.
- Body tilt `960E`/`960C` from the transfers and the height differences.
- Wheel load (`97BB`, `97BD`, `97B7`, `97B9`) = base load +/- transfers, not negative. These
  are the per wheel factors that scale the tyre forces.
- `97E3`+2n: a value per wheel from base load, spring divisor and tilt, plus a fixed base:
  perhaps the wheel angle (camber).

## Whole physics step 0000:1297-2CCB (`indy500/physics/physics.py`), status `verified`
The blocks below form one contiguous stretch; the rebuild calls them in order.
Compared with the original bytes in Unicorn (`indy500/tests/test_physics.py`), starting from
states recorded in play and continuing each run from its own result: 100 runs of 200 steps
and 1662 runs of 20 steps, all 53240 steps identical in the whole data segment and in the
calls to 4F52 and 3B89 (replaced by `ret`). Between steps nothing else ran, so the track
position stayed fixed. Four planted errors (a block dropped, blocks swapped, calls lost)
were all detected. Calls seen: events 4, 8, 1Ch (tank emptied on purpose) and call 45h of 3B89
(the pit board); not 20h or 24h.
Comparison in Spice86 (`indy500/live/live_physics.py`, session `live18`, 39 bursts of 5
consecutive steps): 190 steps identical, 5 discarded, no difference in any byte compared,
written by the step or not. Covered: speed 0-15000, four gears, 15 steps off the asphalt,
22 with a damaged wheel; no call to 4F52 or 3B89 occurred.
Inputs from outside the step: in 144 pairs of consecutive captured steps, the only bytes
changed between them that the step then reads were the distance along the lap `9592`, the
lateral position `9594`, the track angle `95CA`, the road angles `95CC` and `95CE`, and
`A87F` (tyre squeal playing). All but the last describe the track under the car.
Four other pairs are excluded: two follow a wall contact (the wall response changes
velocity, heading, position and steering between steps); in two the tyre and engine
counters show one step that was not captured, cause not confirmed.

## Controls 0000:1297-14C8 (`indy500/physics/controls.py`), status `verified`
Rebuilt and compared with the original bytes in Unicorn: 60000 random states and key
combinations, whole data segment and the calls to 4F52 and 3B89 (both replaced by `ret`),
all identical. Planted errors (27) were all detected.
Comparison in Spice86 (`indy500/live/live_controls.py`, session `live17`, one step every 1.5
seconds): 83 sampled steps identical in every byte the routine writes, none discarded, no
difference. Covered: left, right, throttle, brake, reverse and hold keys (including A, D,
W, N, B, S, X, C), key mode and mode 3, speed hold active in 10 samples, reverse in 12,
steering at the limit in 18.
Limits: keypad 5 and Ctrl+S not pressed; mode 2 not seen; mode 3 seen only with steering
0, so its response curve is covered only in Unicorn; the calls to 4F52 and 3B89 are not
compared live.
The right arrow was held in every sample of two stretches of about 30 seconds, together
with other keys: possibly stuck, not confirmed.
Keys: one byte per scancode at CS:4C89, bit 0 = held (filled by the handler near 4B00; the
keypad keys -, 4 and + are mapped to the arrows down, left and right).
| Input | Keys |
|---|---|
| steer left (positive) | left arrow, A |
| steer right | right arrow, D |
| throttle | up arrow, W, N |
| brake | keypad 5, B, S without Ctrl |
| hold speed | C |
| reverse | down arrow, X |
Behaviour of the code:
- A steering key adds or removes `9839`; in key mode (`982D` = 1) the angle `9598` then
  moves toward zero by `9837`. Both values fall with speed. Limit +/-C80h.
- Mode 2 uses a square response to the axis `9889`, mode 3 a square response to `9598`
  itself. Mode 3 starts when `9884` or `9886` change (probably the mouse).
- Throttle `9843` and brake `9847` move in steps: +2000h per step while held (limit
  C000h), -2000h when released. Braking cancels the throttle.
- C stores the speed plus 28h per step in `983D`; the throttle then follows it until a
  pedal is pressed. Events 8 and 4 mark the start and end.
- With both pedals at rest and the engine able to drive, a reverse key sets `9841`, and the
  rear wheels get a fixed backward force.
A released key clears only through its release code, so a release lost while the emulator
is paused leaves the key held (compare the stuck keys of `live15`).

## Weight, slope and air 0000:14C9-1645 (`indy500/physics/air.py`), status `verified`
Rebuilt and compared with the original bytes in Unicorn: 60000 random states, whole data
segment (59312 identical, 688 divide faults in both). Planted errors (21) were all
detected.
Comparison in Spice86 (`indy500/live/live_air.py`, session `live16`, one step every two
seconds): 162 sampled steps identical in every byte the routine writes, none discarded, no
difference. Covered: speed 1-15334, 59 samples with `95CE` non-zero and 17 with `95CC`
non-zero (-782 to 653), 6 moving backwards, 11 sliding by more than 5 degrees, loads
136-4768, damaged wheels in 4. Limit: no wheel loaded enough to lose all grip (covered
only in Unicorn).
Behaviour of the code:
- Gravity (6Eh) times the sine of the road angles `95CC` (along) and `95CE` (across) gives
  `9622`, `9620`; rotated by the track angle `95CA` it changes the velocity `95FE`, `9600`.
- Weight = mass * 6Eh / 100h; 30% goes to each rear wheel's base load `9634`+2n, 20% to
  each front wheel.
- Speed squared gives body drag (factor 25E4h) plus the drag of two wings (factors `962A`
  rear, `962E` front). Each wing also adds downforce to its two wheels and to the total
  `9632`, in proportion to how far the car points forward (none going backwards).
- Drag slows the car along its velocity; when the car points away from its velocity it
  also turns it (factor `982B`).
- Grip factor `9750`+2n = FFFFh - ((load + 2BCh)^2 * 16 >> 16), zero from load + 2BCh =
  2D41h: each wheel grips less, relatively, as its load grows.
Seen in the `live15` samples: `95CE` is 0 on most samples and 1664 (9.14 degrees) on 15,
close to the 9 degree banking of the real Indianapolis turns; factors `962A` 23410, `962E`
13034, `982B` 120. A few samples have a non-zero `95CC`, not explained yet.

## Tyres 0000:1646-1D1D (`indy500/physics/tyres.py`), status `verified`
Rebuilt and compared with the original bytes in Unicorn: 60000 random states, whole data
segment and 4F52 events (53955 identical, 6045 divide faults in both). Planted errors (27)
were all detected.
Comparison in Spice86 (`indy500/live/live_tyres.py`, session `live15`, two steps per second):
302 sampled steps identical in every byte the routine writes, 2 discarded, no difference,
including 118 wheel temperature updates and 27 pressure updates. Seen in play: pressure
about 13000, centre temperature 21349-22521. Limits: no tyre wore out (the blowout through
wear is covered only in Unicorn, where 4F52 is replaced by `ret`); the temperature range
was narrow.
During this session a key stayed active (first steering left, then brake) and play had to
stop. Suspected cause, not confirmed: a key release lost while the emulator was paused at
a sampling breakpoint.
With sampling stopped, the same game was reported as more playable.
One record of 24h bytes per wheel from `964A` (rear left, rear right, front left, front
right): +0 heating factor, +2 cooling factor, +4 wear (32 bits), +8 best temperature, +A
force limit base, +C and +E counters, +10 grip from temperature, +12 rolling resistance,
+14 pressure factor, +18 pressure, +1A pressure error, +1C/+1E/+20 temperatures at three
points across the tyre.
Behaviour of the code:
- Every 10 steps: heat = tyre work `96EC` * heating factor. The wheel angle `97E3` moves
  heat from one edge to the other; pressure above or below `96E6` moves it between the
  centre and the edges. The three temperatures then even out.
- Air cooling: (ambient `963E` - mean temperature) * cooling factor, growing with the speed
  `9624`.
- Grip from temperature: FFFFh - 2 * |mean - best temperature|.
- Wear: heat * square of (hottest point + C80h - best temperature), if positive. When the
  wear counter runs out, the wheel's damage bit in `9853` is set, `A882` = 7Fh and event
  24h is sent (blowout).
- Every step: the force factor `9750`+2n is multiplied by the temperature grip, then
  reduced by the pressure error and by wheel angle * (pressure - `96E8`).
- Every 40 steps: rolling resistance = 12C0000h / pressure; the pressure moves 1/16 of the
  way (never zero) toward factor * centre temperature / ambient.
- Every step the rolling resistance is copied to `9728`+2n.
The wear and temperature names rest on how the values behave in the code; none has been
checked against the game's screens.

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
- Not rebuilt yet: the near car sprites (4Ch: routines 1234 and 1333, they need the scale tables
  of the stack segment and of the driver), 2Bh, 31h, 37h, 40h, 43h, 4Fh, 58h, 6Dh, 70h and the
  loading of the textures. After that, the main code of the scene (6900-6F00) that builds the edge
  tables.

## The scene engine of the main code (6000-7A00 and 1046-10BA), status `hypothesized` (read, not rebuilt)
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
  only for some view (`9560`), 6DE7 textured polygons (`3D` and `46`), 6E4F polygons with the other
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
  view `9560` is not 0 or is 2, 6DE7 textured, 6E4F solid with 62C9 (rotation only: the backdrop),
  6912 and 69E7 polylines (n + 1 points, 69E7 with 62C9), 6B9B a strip of quads that share an edge
  (a pointer to the points, `sub si,4` between quads); 6EB7 (pattern fill), 6F20 (points) and 6C0B
  (road surface) are not drawn yet.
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
  position of the car, 9414, and the camera shake: not rebuilt yet).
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
- The end of the frame: entry 4Fh draws the line of the bonnet (a polyline of 6 points in white, rows
  and columns in `gfx_driver.HOOD`) and two lamps; 52h copies the dashboard (the picture loaded at
  043Ah of the off-screen planes) to the last 52 rows of the page (offset 1720h) and 55h the band of the
  TV view; 6Dh and 70h draw small parts of the gauges.
- Compared with the oracle: 97.0 % and 96.3 % of the pixels of the viewport (and the point transform
  of 62EF/62C9 identical to the original in 1500 random cases and cameras, `test_scene_points.py`, the
  projection within a pixel). Missing: the status line, the needles and the lamps, the wheels at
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
  the off-screen planes: entry 6Dh clears it (two rows of sky, colour 0Bh, then road, 07h), the cars behind the camera
  are drawn into it by entry 4Ch (like 49h but with the tables 5998h/5A70h/5B48h and nine bytes a row), and 70h copies the
  first five bytes of each row to the left mirror and the last five (the middle byte is in both) to the right one. The frame
  does them around the cars of 801F (0F58-0F60), only in the cockpit view (bit 0 of `957B`, which `draw_cockpit` sets).
- 64F3 returns CF for a point behind the camera (depth <= 0): 65DD-661F negates the depth, halves the side, applies the
  same visibility test, scales the column by 36 instead of 160 and puts the row at 0; the car is a mirror car if its depth is
  < 320h and `A51E` bit 0 is clear. 8498-8552 chooses the sprite as for a near car, with the thresholds at 25CFh, the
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
  is identical; what differs is the pair of crossed flags at the left (not drawn yet).
- `9560` is the session, not a property of the view: `draw_cockpit` used to set it to 2, which turned a practice into a race for the
  rules of the rebuild; it does not any more (the scene reads it to decide which polygons are textured).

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

## The car: setup file, engine and dashboard (`race/car_choice.py`)
- The garage menu (BE26) loads the default setup of the car, stores the car in `348Ah` and calls 379E. BAE6 takes `car + 3` as the index in the table of file
  names at 358Bh: DEFSET.2 for the car 0 (the red dashboard), DEFSET.1 for 1 (blue), DEFSET.3 for 2 (yellow); the table starts with SETTING.1-3.
- 379E sets the constants of the engine, two sets: the red car (`348Ah` = 0) `97A6..97B2` = 470h, 109Ah, 76Ch, 7C2h, 3F60h, 122Ah, 48h and the flags 91h of the
  player's record (+43h); the blue and the yellow car 352h, 1676h, 9C4h, 5C0h, 29DFh, 1770h, 12h and 11h (the values that the executable has as its initial
  ones, which is why the rest of the rebuild used only this set). The sound also depends on it (3369: the red engine runs 3/4 of the revolutions).
- The driving program has the key K for the garage: it starts the session again with the setup and the engine of the next car. The tests of the whole
  step now generate the states of the three cars with their engine (`tests/generated.py`): 36000 steps of the whole physics step are identical to the original,
  the red engine included.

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

## The effects of a crash: creation (`gameplay/effects.py`)
- C8D1 makes an effect for a hit from six words pushed by the caller: along the track, lateral place, two words of the closing velocity, the colours of the two
  cars (the livery bytes `[si+19h]`) and the energy. The callers: 2FB0-300E for the player's contact (`world.impact_effect`, the energy is `95F6`), and 978C, 97E5,
  9B3D (the wall and the contacts of the other cars: `field.field_step` already returned their arguments). 9D16 first logs the call in the replay buffer
  (segment `[2C20]`: only its two pointers `2F46`/`2F44` are kept here).
- 18 slots of 94h bytes at `A8A6` (the count `A8A4`): the word of state (800Fh sparks, 8002h debris, 804Bh crash), the routine that moves it (C7B5, C7D4 -
  nothing, C7D5), 8 particles of 18 bytes; the 24 points of 8 bytes of a slot are in the stack segment at `61C0` + C0h a slot. CB86 finds the first free slot (18 means
  none and nothing is made). The place of the hit is the plane position of the point of the track (9414, the plane variables are restored).
- Energy under 96h: sparks (points `583D`, particles `568D`, processor `6F20`); under 190h: debris (`5845`, `571D`, processors `6D6D`); above: a crash (`58D5`, `57AD`,
  processor `6912`, particles thrown with the velocity of the hit, scaled by the energy over 32, rotated by the direction of the road; a particle that has no energy left
  after 96h each is a return `CB85`; the colours Ch and 9 of the template become the livery bytes) and the debris as well. The sound level of the crash, `A882`, is
  raised to (energy / 8 + 3Ch, 4Bh or 7Fh) and lowered with the distance from the camera beyond 200h (C866).
- `test_effects.py` (500 cases, the whole data segment and the points identical to the original) and `test_impact_effect.py` (1000 cases). The driving program now makes the
  effects and moves them (below).

## The length of a race: the laps plus one (`A518`)
- The menu stores the laps of the race plus one in `A518` (3Dh for 60, C9h for 200) and every car starts with that number of laps left (`[car+4]`): the cars start
  behind the line, so the first crossing, at the start, takes one away. The status bar prints `OF A518-1` and `LAP A518 - laps left` (1 on the first lap after the start).
  The rebuild stored the laps without the one, so a race of 10 laps lasted 9 and the bar went from 0 to 9; `boot.start_session` now stores laps + 1
  (the tests of the start and the laps are unchanged: they take the value from the state).

## The effects of a crash: movement (`effects.update`)
- C77C runs at the start of every step of the game (1249, in the replay mode 121D too): each used slot's state word counts down; the bit 15 that the creation sets
  (800Fh, 8002h, 804Bh) is cleared by the drawing of the frame (C88D, C8B3: `clear_flags`), so a slot lives 15 frames for sparks, 2 for debris and 75 for a crash
  after the one of the creation; 8000h exactly stays (the SUB overflows and the state is put back). At 0 the slot is freed (`A8A4` - 1).
- The routine of the slot (word +2): C7B5 sparks: the age of the first particle (word +0Ch) grows and its size byte (+8) is min((age + 3) / 8, 3); C7D4 debris: nothing;
  C7D5 crash: C7E8 for each of the 8 particles: the speed in z falls by one a step, the point of the particle moves by (vx, vy, vz) and the two points of its streak with it; under the
  ground (z < 0) the particle goes up at half the speed (INC, SAR) and a bounce at speed 3 or more raises a sound level (`A883`-`A885`, by the address of the particle: the level
  is min(16 * speed, 7Fh) seen from the camera, C866).
- `test_effects_update.py`: 7200 steps of 60 random sets of effects, the whole data segment and the points identical to the original at every step (3266+ steps with a bounce
  sound, all the effects end).

## The effects of a crash: drawing (`Scene.draw_effects`, `point_object`, `disc`)
- C88D (called after the mirrors, in the cockpit branch, and in the other branch of the frame) draws each used slot (C8BE): the 8 particles are objects of 18 bytes at slot + 0Ah, each
  starting with the address of its processor and drawn as a display-list object: `6D6D` the polygons of the debris, `6912` the lines of the streaks of a crash, `CB85` nothing
  (a particle without energy), `CDF2` nothing (the empty particles of the sparks: only the first one of a spark effect is a disc), and the new `6F20`.
- 6F20 draws a disc of the colour (high byte of the first word of the object) and the size index (low byte, the size byte that C7B5 grows from 0 to 3 as the spark ages) at the
  projection of a point of the stack segment: 63EC projects it (depth > 4, the column and the size by `side * A0h / depth`, the row `3Eh - up * 3Eh / depth`, the size
  parameter halved if bit 0 of `9922`) and 6FB5 rasterises the circle by midpoint steps (decision 3 - 2r, + 4x + 5 or + 4(x - y) + 10) into the left edge table, makes the right edge
  the mirror about the column and fills with the pattern word of the table at `220Ch` (FFFFh solid, AA55h, 8822h, 8008h: the disc thins as it ages: smoke-like) through entry 43h,
  which takes the pattern in AX (low byte on the even rows, high on the odd; entry 40h gives 55AAh). `test_point.py` runs the game code and the driver together: 500
  cases (253 drawn), the four planes and the data segment identical but for scratch words.
- From the cockpit the sparks of the player's own contact start at the camera and are not seen (depth < 5); those of other cars and the debris are.


## Instant Replay: state of the port

- Recording (9D16, 9D63, 9CBF): `gameplay/recording.py`, tested (`test_replay_record`).
- Cameras (ACBE and its six programs, AE61, B0B1): `replay/camera.py`, identical to the original in 2000 random cases (`test_replay_camera`).
- Cars of the replay (AA7E, A91A with the quicksort A9B3, AA15, A091, AFBF): `replay/cars.py`, identical in 80 cases with whole races (`test_replay_cars`).
- The frame step is 0000:A05C: A75E (end of tape), A798 (keys), AFAE, A91A, A623 (tape movement), ACBE, A091, A0DD; 9F9C copies the camera record 2E78 to 9540 and calls AFBF.
- `scene.draw_replay` draws with the replay camera and the list at A31E (`scene.listed_cars`); NOT yet compared with the original or the live captures.
- Still to port: A75E, A798, AFAE, A623/A731/A6EE, A0DD, A96A (effects of the tape), 9EAD (init); TV band (item 11, entry 55h); app integration.
- Playback `replay/play.py` (9EAD, A623 with A6EE/A731, A75E, A96A, AFAE and the frame step): tape movement, end of tape and speed identical to the original in 1500 random cases (`test_replay_play`; the effects of the tape go through `effects.perform` = C8D6, tested with the effects).
- App: key I opens the replay of the car's tape (a copy of the state), Space/Backspace change the view, Left/Right fast backwards/forwards, P pause. The scene is the generic one (`draw_in_car` + the cars of AFBF); the screen layout of the original (entry 55h, the "SPEEDWAY INDY CAM" band, the end-of-tape line, the keys of A798 as in the game) is NOT rebuilt yet: the band of the TV view (entry 55h, already rebuilt as `blit_picture`) is blitted at the bottom, as the original does once when the replay starts (0C87), whatever the view; the end-of-tape line and the keys of A798 remain.
- Live check of the replay step (Spice86, `work/indy500/capture_replay.py` + `compare_replay.py`: the data segment and the tape at the entry of A05C, the result at 9FBA after 9F9C): the views In Car (4 frames), Behind (11), Track (10), TV (10) and Sky (10) are identical in the camera block, the camera record, the pointers of the tape, the entries and the list A31E. The one difference: when the original runs the step twice before drawing (it does now and then), the first word of the camera block is 2 and the rebuild gives 1; it is not used by the scene. Keys (A798) and A0DD are not in the comparison; the Leader view (6 frames, a race) too.
- Keys of the replay (A798, `replay_play.keys`, identical to the original in 1000 cases except P, whose screen message of 4F52/3811 is not rebuilt, and Ctrl-S): the keyboard table of the interrupt handler is at `cs:4C89 + scan code` (0xFF a press, bit 0 a key that is down). Space, Down, Tab: next view; Shift-Tab, Backspace, Up: previous; Right or full stop: forward (a step when paused, else fast `2F4C` bit 2; also sets `2F4E`), Left or comma: backward (bit 3); P: pause (bit 0); Escape or Ctrl-C: leave. A05C clears bits 1-3 of `2F4C` before reading them.
- End of the tape: A75E sets `3085`; the main loop (0C30-0C76) then calls driver entry 64h for 61 frames (`3082` = 0, 2 .. 7Ah): it copies two scan lines (`cs:4C74` table) from the hidden page `[12]` to the display page `[14]` with the latches and fills the next two with colour 15: a white line that rolls down and reveals the next screen. Rebuilt as `gfx_driver.wipe_line` (identical to the original in 300 random cases, `test_gfx_wipe`) and used by the app: A75E does not stop the step, so the frame after the end of the tape is drawn into the hidden page (`+2000h` in the model) and the line brings it in over the last picture (two scan lines per frame, 62 frames); the tape then goes on from the oldest frame. Checked live (`work/indy500/capture_wipe.py`): at each call of 64h (0C71) the two pages of the EGA were read; the displayed page (`[14]`, A200 or A000: the roles swap after every wipe) holds the last frame of the tape and the hidden one (`[12]`) a different frame, the first of the next pass, drawn by the loop iteration that follows the one that set `3085` (0C3E jumps to C78, the scene, and only the later iterations do the wipe); and `wipe_line` applied to those two pictures for the rows 0-18 and 0-38 gives the displayed page of the game byte for byte (0 of 32000 bytes differ). The timer interrupt calls A05C (1239), the main loop draws when it has time, which is why only some steps are drawn.
- Pixel comparison of the replay screen with the game (Spice86: `work/indy500/capture_replay.py` reads the four planes of the displayed page `A000:0` with the read map select (`write_io_port 3CE/3CF`), `compare_pixels.py`): the band of the TV view (rows 148-199) and the header text (rows 0-23, `replay/screen.py` = 9FF0 with `Text.run`: CAMERA/REPLAY/VIEW: and the six views, the current one in white) are identical; the cars, the clouds and the sky too. In the viewport 0.9-1.8 % of the pixels differ (425-696 of 39680 on the frames that were displayed), almost all along the lines of the track edges and the pit line (white in the game, yellow/orange dashes in the rebuild), the same limit of the scene engine as in the cockpit view (97-98 % in the earlier comparison). The game shows a frame every second pass through A05C (the screens come in identical pairs); the state captured at 9FBA gives the same picture as the rebuilt step, so the replay logic and the drawing of the cars agree.
- The lines of the scene are exact now (`render3d/clip.py`, `test_clip`, 2000 random cases identical in the planes and the data): 6AFF with the records of 62EF/62C9 (integers, the outcode, the column and row by `idiv` toward zero), the cutter 6620 and its four plane routines 6640 (depth = side), 66D9 (depth = -side), 6770 (depth = up), 6807 (depth = -up), each with its own outcode bits and 16-bit fixed point `si + (di - si) * t`; the table of 32 stubs at 0600 chooses the routine by the outcode of the point being cut (the entries that jump to 0680-0686 end in an `int 0`: cases that the game never meets). A line is drawn from the cut point to the point in view, reversed from the order of the list, as the original does. 70B4 and the routines it dispatches to are NOT rebuilt: that is the edge generator of the polygons (6B9B strips, 6D6D...) with its table-driven cases, and `Scene.paint`/`edge_tables` still use floating point clipping and their own edge walk. In the live comparison of the replay frame the pit line (a white quad of the strips 7AF1) and the track edges are the pixels that still differ; the lines (6912/69E7) now agree.
- The edges of the polygons are exact too (`render3d/edges.py`, `test_edges`: 6000 random pairs of records identical in the two tables of columns, the first and last row and the three words the routines keep; 64 of the 65 routines met). 70B4 chooses a routine by two class tables (`2234`, `2214`) added up into the table `2254` of 100 words (the last nine entries are 70D2, the cut at the near plane when the first end is behind; the entry 70E9 when the second is). The routines are a few lines of the same pieces: cut at a plane (`clip._left`..), a corner of the screen where the cut does not help (7817, 7835, 7854, 7873), note the row where the polygon left the view in `[9964]` (left) or `[9966]` (right), fill the rows between with column 0 (7897) or the right column (7893), and walk the edge in view with 78C9, a Bresenham line that writes the column of the first pixel of each row (`one step a row` when there are no more columns than rows, else one step a column and a write when the row changes) into the table `[28]` (an edge that goes up) or `[2A]` (down); horizontal edges write nothing. The polygon fill is then the driver's, as before. `Scene.paint` uses it for all the polygon processors (6D6D, 6B9B strips, 6DE7 textured, 6EB7 pattern...); the floating point clipper is gone. A degenerate edge that makes the original raise a divide error (`int 0`) is skipped.
- Live comparison of the replay frames after this (viewport of the frames that the game displayed): 13, 90 and 22 pixels of 39680 differ (it was 606, 477, 425): the rest are in the crowd textures. The header, the band, the cars and the geometry agree.
- The crowd texture is not a difference of the rebuild: the base `[230]` of the texture steps by 13 (mod 64) at every pass of the timer's routine, so the picture the game shows was drawn with a later value than the one captured at 9FBA. Rendering the captured frames with each base 0-63, the best one is the captured value or the next step, and then the whole crowd is identical: of 39680 viewport pixels 13, 9 and 22 differ, and those are one diagonal line of single pixels on the horizon (sky colour 11 where the game has grey 7). That line is the sky: the game draws it with driver entry 37h (the sky disc, called at 0DB0 while the pitch and roll of the camera are small) and the rebuild with the backdrop objects 6011/5FED. The sky disc (37h) is what is left.
- The sky disc is rebuilt (`gfx_driver.sky_disc`, entry 37h = 0C96-0DD1; `test_gfx_sky`: all 3477 pairs of pitch (-30..30) and roll (-28..28) in 64ths identical in the planes). It fills the viewport with the sky (colour 0Bh) above the horizon and the ground (07h) below it: the row of the horizon from the table at cs:5C60 (by pitch), and for the rows where the horizon is tilted the tables at cs:5BB4 (a pointer to records of 4 bytes: a run of whole bytes, the mask of a partial byte for the way forward, the mask for the way back, a second run) and cs:5BEC (the number of rows), walked forward and then backward; a roll to the right draws the ground and leaves the sky to the latches, a roll to the left the other way round. The scene uses it (`draw_sky`) while pitch is within 780h and roll within 6C0h (0D87-0DC4), else the two backdrop objects. With it the replay frames the game displayed are identical to the rebuild in all 39680 pixels of the viewport (given the texture base the game had when it drew), and so are the header and the band: the whole screen of the replay agrees with the game in those frames.
- The polylines are exact (`clip.polyline`, in `test_clip` with 6912 and 69E7: 1500 mixed cases identical): the pen goes on from point to point and is only moved when an end was out of view (a point out of view is cut toward the one before it; a point in view after one out of view is reached from the cut point of the one before; two out of view: both cut if the line crosses the view). The lines of the road (6ABC dashes, the lines from 604D) are drawn with them, which the first version did one segment at a time, reversed. In the live comparison of the Track view the frames that the game showed now differ in 0 of 47360 pixels (they were 38).
- The scene of a high camera (the TV view, Sky...): after the sky 0DC4 sets `[957C]` to 0 and, if the camera is higher than C8h (`[9546]`), jumps to E86: the routine of the backward view (0EA0-0F4E) with the lists 44D2h and 4504h in `[955C]`/`[955E]` (4174h and 41A6h for a car that looks the other way); `draw_backward` takes them as a parameter now. The cars of such a camera are drawn by 8391 (slot 0, the deferred lists, slot 2, the cars of A31E in their order, slot 4) with 8553 (`scene.far_sprite`, `test_far_sprite`: 306 drawn cases identical, the camera looking down included): the far set of 11 sizes of 32 headings, and the heading is corrected as `(3FFFh - clamp(-pitch)) * correction >> 14` (not just `correction`, which the cars of the cockpit view use). With them the TV frames that the game displayed are identical to the rebuild in all 47360 pixels but where the crowd texture was drawn with a different base: the timer interrupt changes the base `[230]` while the game draws a frame, so the upper stands of a frame can be one step behind the lower ones.
- Live pixel check of the replay views (Spice86, `capture_replay.py` + `compare_pixels2.py`, the best of the 64 texture bases and of the next two screens): In Car, Behind (0, 1 and 3 pixels), Track (0) and TV (0) agree with the game in the frames it displayed; the Leader view (a race) too: the two displayed frames that were paired with a captured state differ in 0 of 47360 pixels. What differs is only what depends on time: the crowd texture, whose base the timer changes while a frame is drawn, and frames that the capture could not pair with a displayed screen. The Sky view (4) does not agree yet: 515-2952 pixels per frame; two dark dashes (colour 8) on the road that the rebuild does not draw. Excluded: the camera matrix (identical to the game's after 607C in 6 frames), the colour of the dashes 806F/827B, and the polyline 7FFF (the game never processes it: a conditional breakpoint on its first point 8900 did not fire in 60 s).
- The sound of the replay is rebuilt (`sound/replay_sound.py` = A0DD, `test_replay_sound`: 1000 whole races identical in the data segment, a mutation of a shift is found). After the camera of each step (A086-A08D) it works out the engine sounds of three cars from the places on the tape (the entry's place is of the frame that was drawn, `[2E8E]` is the next one: the difference is the car's speed): the car the camera follows (reference entry `2EAC`: ring `A854`, step `A86A`, volume `A87D`, and `A876`/`3089`/`A880` for the sound of the wind and the crowd by how much it turns) and the first moving car ahead of the camera on the list and the one behind it (two slots at `A87A`: owner `A870`, pan `A866`, step `A86C`, volume `A87C`, a ring of the last 8 factors at the pointer in `A82C`). A car that already has a slot keeps it, one that comes new takes the current slot (ahead) or the other one (behind). The factor is taken from the table `2F6A` by the speed (at most 4Ah) and the pan from the division of (lateral movement x lateral place + along movement x distance) by the distance. These are the variables `A864`-`A880` that the sound layer (`SoundLayer.car_sound`, C3B9) reads, so in the app (key I) the replay runs the same layer on the memory of the tape: the chip gets writes (checked without the player); the sound itself is not heard in the checks.
- The livery word of a car: the low byte replaces the template's colour 0Ch (the smaller parts of the sprites: wings), the high byte 09h (most of the pixels of the cars: the body; in the near sprites 40 pixels of 09h against 5 of 0Ch). The top view of the driving program draws each car with its own livery in the game's palette (`drive.livery_colours`); the player's livery word is `[9A73]`, left alone by the car initialisation (7D57) and measured as 0909h for the blue car.
