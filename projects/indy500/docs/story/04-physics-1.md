# 4. The physics model I: controls, engine, air and slope

## The problem
The player presses keys; the car accelerates, shifts gear, burns fuel, gets pushed down by its wings and pulled sideways by the banking. Somewhere in 20 KB of 16-bit code there is a model of all this.
Where does it start, and what does it look like?

## The investigation
The model is not a tidy set of functions. It is **one long stretch of code that runs 15 times a second**, from the keys to the new position, with no calls to speak of: every quantity lives in a variable in
the data segment, and a block communicates with the next by leaving numbers there. So the first task was cartography. The stretch was cut into blocks at the points where a group of variables is written (the
notes keep the map), and each block was named by what it seemed to compute.

The blocks were then rebuilt one at a time, **roughly from the end of the step towards the beginning**: the walls and the motion first, then the tyre forces, the wheel slip, the engine, the suspension, the
tyres, the air, and the controls last. After the last block the whole stretch was joined into one function and compared as a whole (instalment 5).

Names are guesses until something outside the code confirms them. Three confirmations came from the game's manual:
- the banking value found in the road data, 9.14 degrees, against "9° 12'" printed in the manual;
- the fuel: the tank holds 40 gallons and the fuel variable reads about 1280 when full, so 32 units per gallon;
- the tyre temperatures: the best values found in the tyre records, converted to degrees Fahrenheit, are 239 and 249, against 240 for the soft and 250 for the medium compound in the manual.

A fourth check is our own arithmetic. Position advances by `speed / 128` units per step, and a unit is 1/6 ft (instalment 3), so the speed value 15289 is 204 mph. In the same units, the gravity constant in the
code, 110, turns out to be **1 g**: 110 velocity units per step are 22 mph per second, and 1 g is 21.9 mph/s. It looks as if the physics was written in real units and then scaled to integers.

One failure of method is worth telling. The comparisons with the running game need the emulator to pause at breakpoints. While paused, a released key may never reach the game, and the car kept steering on its
own; in two stretches of about 30 seconds the right arrow was "held" in every sample. The notes suspected this cause but did not prove it. The practical remedy, confirmed: sample one step per second instead of pausing at every step.

## The algorithm
![The nine blocks of one step of the physics, in the order the code runs them](04-step.svg)

### Controls
Keys are not read by the physics. An interrupt handler keeps a table with one byte per key, bit 0 meaning "held"; the controls read that table (the rebuild receives the set of held keys).

**Pedals.** The throttle and brake values run from 0 to C000h. The code looks like this:

```
if pedal is held:   value += 0x4000   (and cap at 0xE000)
value -= 0x2000     (when the pedal is not under speed hold)
```
Every step the pedal first rises by 4000h and then falls by 2000h, so while held it **rises by 2000h per step** and while released it falls by the same amount: from nothing to full in 6 steps, 0.4 s.
The cap at E000h, after the fall, becomes the visible maximum C000h. Braking cancels the throttle.

**Speed hold** (key C): stores the current speed plus 40 units. While it is on, the throttle is raised or lowered each step to follow it; touching a pedal cancels it.

**Steering** is a number in a signed range (limit 3200, an internal unit). A steering key adds a step to it; then, with the keys, the wheel returns toward the centre by a fixed amount each step. Both the step and
the return shrink with speed, so the steering becomes gentler as the speed grows. The two analogue modes (joystick or mouse) apply a squared response so that small movements count for less.

### Weight, slope and air
**Slope.** The road angles from instalment 3 (along and across) give a pull of gravity along each of them: `g * sin(angle)`. At the full banking of 9.14 degrees that is 0.16 g, turned by the track direction into a change of the
velocity vector.

**Weight.** The mass is the fuel plus an empty-car constant (7500), so the car gets lighter as it burns fuel. The weight is shared 60% to the rear axle, 40% to the front: 30% on each rear wheel, 20% on each front one.

**Air.** One value follows the square of the speed: `drag = speed² × factor`. Body drag has one factor; each of the two wings adds its own drag and presses on its two wheels. The press-down is scaled by how much the car points
along its velocity (the cosine of the angle between heading and velocity), so a car going backwards has none. A car that is sliding sideways also gets a turning moment from the drag.

**Grip from load.** Each wheel's grip limit is multiplied by a factor that falls with the wheel's load: `1 - (load + 700)² / 268,435,456`. Over the loads seen in play (136 to 4768) it goes from 1.00 to 0.89: the more a tyre is pressed, the less
grip it gives per unit of load, a known trait of real tyres. The factor drops to zero beyond a load of about 10,900, which never happens in play.

### Engine, gearbox, fuel
```
target = rear_wheel_speed × gear_ratio
rpm moves toward max(target, 1000), at most 250 per step
if rpm ≥ shift_up: gear += 1;  if rpm < shift_down: gear -= 1
power = A·rpm² − B·rpm³
available_force = min(power / wheel_speed, 6000)
drive_force = throttle × available_force
```
There is **no clutch and no flywheel**: the engine speed is tied to the wheels through the gear ratio and may change only by 250 per step. The power curve `A·rpm² − B·rpm³` has one hump; its peak is at `2A / 3B`,
which for the car of the first settings file is about 6000, and the automatic gearbox changes up at 5750, just before it. Dividing power by speed is the physical relation `power = force × speed`; the cap of
6000 handles standstill, where the division would explode, and the tyres then decide how much of that force can be used (instalment 5).

The force is shared between the two rear wheels (a variable moves some of it from one to the other), each limited by what its tyre can take.

**Once a second** (every 15th step) the slower quantities are updated:
- **Fuel:** a flow depending on the mixture, engine speed and ground speed; the tank loses 17 times that flow; the mass is recomputed. An empty tank stops the drive and raises an event.
- **Engine temperature:** cooled by air (more at speed), heated by the fuel flow.
- **Engine wear:** engine speed above a safe value, times the flow, times how hot the engine is, is subtracted from its health. Below zero the engine breaks: damage bit, event, no drive.

One detail reproduced on purpose: the tank is declared empty **as soon as the high word of the 32-bit fuel value is zero**, not when the whole value is. The last 65,535 units are never used. It looks like an
oversight of the original, and the rebuild keeps it.

## The checks
See the [interlude](checks.md) for the method. Unicorn: 60,000 generated states for each of the three blocks, comparing the whole data segment and the events, plus planted errors.

| Block | Unicorn | Planted errors | In the running game |
|---|---|---|---|
| Controls | 60,000 states and key combinations, identical | 27 of 27 detected | 83 steps identical |
| Weight, slope, air | 60,000 states: 59,312 identical, 688 divide faults in both | 21 of 21 detected | 162 steps identical |
| Engine, gearbox, fuel | 60,000 states, identical | all but one detected (it needs extreme values to change the result) | 106 steps identical, 1 discarded |

Not covered live: engine failure, empty tank, damage, wheel with no grip left, the second analogue mode (never seen in play) and the response curve of the third (only in Unicorn). The *names* are interpretations; the unit of the mass is
unexplained (the manual gives pounds that do not fit 7500 plus the fuel).

## Take-aways
1. **A model written for integers still hides its units.** Finding that 110 is 1 g turned the constants of the code into physics, and made the other numbers checkable.
2. **Confirm names with something outside the code.** The manual, the screens and real-world values (banking, tank size) decided which guesses to keep.
3. **Reproduce the quirks.** A cap that lands on C000h by accident of the order of operations, a tank that "empties" early: behaving like the original means keeping them.

**In the code:** `indy500/physics/controls.py` (`steering`, `speed_hold`, `pedals`), `physics/air.py` (`slope`, `weight`, `air`, `grip_for_load`), `physics/engine.py` (`engine_speed`, `shift_gears`, `force_available`,
`use_fuel`, `wear`). **In the notes:** [physics.md](../physics.md).
