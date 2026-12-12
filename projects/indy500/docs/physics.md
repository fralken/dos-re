# The physics of the player's car

First reading of the code of the car (one step of the physics) and the routines rebuilt from it: controls, engine, wheels, tyres, suspension, air. (Index of the notes: [README.md](README.md).)

*First reading of the code, all hypotheses unless marked.*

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
