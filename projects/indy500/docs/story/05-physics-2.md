# 5. The physics model II: wheels, tyres, walls, one whole step

## The problem
Instalment 4 ended with a number: the force the engine could deliver. Between that number and the car actually moving there is a tyre, and a tyre is where a racing simulator is won or lost.
How does the game decide how hard a wheel can push sideways, what a wall does to the car, and how everything fits in one step?

## The investigation
**Four wheels, in a fixed order.** The code is full of arrays of four words. Which word belongs to which wheel? The order (rear left, rear right, front left, front right) came from the damage bits: the code that
replaces a damaged wheel's forces by plain drag tests bit 0, 1, 2 or 3 and touches the element of that number. Two further clues agreed: the yaw torque and the wall normals put elements 1 and 3 on the right, and in one live session exactly the branches for bits 1 and 3 ran while a front right tyre burst.

**The walls are a small island.** Only two places in the code reach the response to a wall (the track limits and the barriers, instalment 3) and its inputs are three numbers: depth, shift along the wall, wall direction. That made it easy to test alone.
The rest followed the order of instalment 4, from the end of the step backwards.

**A quirk found by comparison.** The work done by each tyre adds two 32-bit products with two 16-bit additions and **loses the carry between the words**. Only a comparison with the original bytes can reveal such a thing, and the rebuild now loses the carry on purpose (`resistance_and_work`).

## The algorithm
![Sideways grip against slip angle, and the friction circle](05-tyre.svg)

### One wheel, one step
1. **Where is the wheel moving?** The velocity of a wheel is the velocity of the car plus the rotation about the centre: the yaw rate times a lever (a factor for the rear axle, another for the front), pointing perpendicular to the line from the centre
   to the wheel (`wheel_velocities`). The angle between the wheel's direction and its own velocity is the **slip angle**; front wheels include the steering. The speed is split into a part along the wheel and a part across it.
2. **How much sideways force can it give?** A table, read with linear interpolation every 100h of angle (about 1.4 degrees), gives the grip for a slip angle (`grip_for_angle`). It is the classic tyre curve (panel A): zero for no slip, a peak at
   about 10 degrees, then a fall to roughly 60% of the peak (our own reading of the table, not a number from the game's documentation). Slide too far and the grip is smaller than at the limit. The result is scaled by the wheel's grip limit and capped by the force that would exactly cancel the sideways velocity in
   one step (`stopping_force`): a tyre never pushes back harder than needed to stop sliding (our inference: this keeps the model from jittering around zero).
3. **How much does it still have to give?** The grip limit is the product of several factors, each applied in a different block:

   | Factor | Where it comes from |
   |---|---|
   | load on the wheel | instalment 4 (grip from load) and the suspension, below |
   | temperature | `1 − 2·|mean − best|`, at its best when the tyre is at its working temperature (`temperature_and_wear`) |
   | pressure | the further from the ideal, the less grip (`pressure_grip`) |
   | surface | on grass or kerb, about 0.4 (`road_surface`) |

4. **The friction circle.** Each wheel is asked for a sideways force (from the slip) and an along force (from the engine or the brakes). If their combined size exceeds the limit, **both are cut in the same proportion**, keeping the direction (panel B, `limit_forces`).
   The grip spent on braking is missing for steering, the usual reason why a braking car turns less.
5. **Details.** Rolling resistance is added; in reverse the rear wheels get a fixed backward force; a damaged wheel only drags (`damaged_wheels`). The rear wheels carry the drive and 3/4 of the brake, the front wheels only the brake.

### The tyres live
Every 10 steps (`heat_tyre`, `cool_tyre`, `wear_tyre`) each tyre keeps **three temperatures** across its width. The work done by the tyre in the last steps heats it; uneven heating from the wheel angle and from the pressure moves heat between
the centre and the edges; the three values even out; the air cools it, more with speed. **Wear** grows with the heat and with the square of how far the hottest point is above the working temperature; when the counter runs out the tyre bursts: damage bit, event, the wheel only drags.

Every 40 steps (`pressure`) the pressure moves one sixteenth of the way towards a value proportional to the temperature, and the rolling resistance is recomputed from it (`resistance = constant / pressure`: an inflated tyre rolls more easily).
The effect is slow and physical: a cold tyre grips less, a hot one wears out, a high pressure rolls fast but grips less. The names rest on how the values behave in the code; none was checked on a screen of the game.

### Where the weight is
The suspension block (`suspension`) places the four wheels on the track from the position and the angle between car and road (`place_wheels`), asks what surface is under each (`road_surface`: asphalt, kerb or grass, with a table of bumps),
and moves the weight. The total sideways force divided by 5 and the total along force divided by 8 are the targets of four **weight transfers** (`weight_transfer`), which approach their target with damping and decay by one unit
per step. The load of a wheel is its base load plus or minus the transfers, never negative (`wheel_loads`). So braking loads the front, a left turn loads the right wheels, and these loads in turn change the grip of the tyres.

### The rigid body
Now the forces are known and the car is a rigid body (`step` in `physics/motion.py`):
```
rotate the front forces by the steering angle
sum the forces: along, across, per side, per axle
velocity += rotate(total_force, heading) * 256 / mass
yaw_rate  += (rear_across*rear_arm - front_across*front_arm + (right - left)*half_track) / mass
heading   += yaw_rate
position  += 2 * velocity            (ignored for components within 12)
velocity and yaw_rate each lose one unit toward zero
```
The last line is a drag of one unit per step (our inference: it keeps a coasting car from sliding for ever). Below speed 1000 a change of sign of the yaw rate is halved, so a slow car does not oscillate.

### The wall
When the car is beyond the edge of the asphalt (instalment 3) the track code hands the response three numbers: the **depth** of the penetration, the **shift along the wall** and the wall's **direction** (`respond_to_wall`):
```
shift = min(shift, depth)
push  = depth along the wall normal + half of shift along the wall
impact = max(impact, (|push_x| + |push_y|) * 16)
heading and yaw_rate get two corrections that depend on the angle between car and wall
position += push; velocity += push * 128
```
So a wall does not "stop" the car: it pushes it out and adds velocity away from the wall, and turns it. Steering is zeroed. With the damage option on, an impact of 250 or more damages wheels from a table by direction (a heavier table from 600).

### One whole step
The pipeline of instalment 4, in the order of the code (`physics_step`): controls, weight and air, tyres, suspension, wheel slip, engine, tyre forces, motion. Each block leaves its results in variables that the next one reads: this is why joining them was
only a matter of calling them in order, and why a swapped pair is caught at once by the whole-step test. Not in the step: where the car is on the track and the walls (instalment 3), which run after it.

## The checks
See the [interlude](checks.md) for the method. Each block was verified on its own and then the whole step was verified.

| Block | Unicorn | Planted errors | In the running game |
|---|---|---|---|
| Wall response | 200,000 states, identical | 6 of 6 detected | 65 calls identical |
| Wheel slip and brakes | 60,000 states: 56,958 identical, 3,042 divide faults in both | all but two that cannot change the result | 201 steps identical |
| Tyre forces | 60,000 states, identical | 11 of 11 detected | 695 steps identical |
| Tyres | 60,000 states: 53,955 identical, 6,045 divide faults in both | 27 of 27 detected | 302 steps identical |
| Suspension | 30,000 states plus 851,968 direct calls of the surface routine | all but one that cannot change the result | 99 steps identical |
| Motion | 200,000 states: 186,892 identical, 13,108 divide faults in both | not noted | 371 steps identical |
| **Whole step** | 100 runs of 200 steps and 1,662 runs of 20 steps, 53,240 steps, identical | 4 of 4 detected (a block dropped, blocks swapped, calls lost) | 190 steps in 39 bursts identical |

A "divide fault" is a state where the original's division overflows; the rebuild must fail in the same states, and does.

What is **not** covered live: the wall damage branch ran once (the heavy table and the event only in Unicorn); no tyre wore out in play (the burst through wear only in Unicorn); the wheel with no load; the surface for the stretches of track outside the part driven; damage of the right wheels.
In 144 pairs of consecutive steps the only inputs from outside the step were the position on the track, the track angles and a flag of the tyre sound: the rest comes from the step itself.

## Take-aways
1. **Fixed order, fixed layout.** The order of the wheels and of the blocks is part of the model. When the data layout is found (four wheels, one 36-byte record each), half of the code reads itself.
2. **A simulator is a chain of small, plausible laws.** A tyre curve with a peak, a friction circle, a transfer of weight, a one-unit drag. None is complicated; together they make a car that slides.
3. **Verify the pieces, then the chain.** Each block was identical alone, but only the whole-step test, with planted errors, proves that they are joined as the original joins them.

**In the code:** `indy500/physics/wheel_slip.py`, `tyre_forces.py`, `tyres.py`, `suspension.py`, `motion.py`, `wall_response.py`, `physics.py` (`physics_step`). **In the notes:** [physics.md](../physics.md), [track-and-walls.md](../track-and-walls.md).
