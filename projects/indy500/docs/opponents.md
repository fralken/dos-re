# The other cars (the field)

Movement and order of the cars, how they choose where to drive, their special behaviours, contacts and crashes, and the step of the whole field. (Index of the notes: [README.md](README.md).) The sections are in the order of the work: where one says "not yet" or "not rebuilt", a later section of the same file supersedes it.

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
  lists in order; then (rebuilt later in `field/crash.py`) 96D5 and 981A for the cars in the list at `99AC`, 985E
  (unless byte 0272 is 1), 89BA for 4 cars a step in rotation (`9A30`), 88E5 for the player
  record, 9D63.
- 89BA calls the behaviour of the car, which returns the target lateral, then 89BF-8A65
  steer toward it and update the speed. The player record's behaviour: 8918.
- Behaviours seen assigned: 8A66 driving (chooses among three lines at SS:53B0, 561C,
  5888, avoiding occupied ones), 8C8F, 8F0A, 8918, 910C, 9614 (rebuilt later: see the sections below).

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
  behaviour 9614 (rebuilt later, in `field/crash.py`).
- 910E: free range of lateral positions `9A42`-`9A44` from the cars within 180 units ahead
  (the previous in the list, three at most) and the lanes blocked by cars within 180 behind
  (the next in the list; target within 340h of a lane); a crashed car (behaviour 9614) is ignored
  among the cars ahead; cars farther than 90 count only if they close in (the car on the one ahead,
  the one behind on the car). ALONG counts down to the line, so the previous in the list is the car
  ahead (an earlier version of these notes had the two the other way round).
  9200: pressure of the traffic ahead on each lane (cars within 1000 ahead,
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
return address, so 89BA ends without steering), 9614 (crash, rebuilt in `field/crash.py`) or 8918 (the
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
not rebuilt at that time: 9% of the calls, many cars had crashed), 78 different. Of the 78, 67 changed the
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
