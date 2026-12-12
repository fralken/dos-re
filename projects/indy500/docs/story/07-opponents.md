# 7. The opponents

## The problem
Thirty-two other cars share the track with the player. They must look like drivers: stay in lanes, change them to avoid slower cars, get faster or slower, make a pit stop, now and then spin, and retire. All this in 15 steps a second, on a 1989 PC that is also drawing the picture.
How little code can do that?

## The investigation
The surprise is on the first look at the data: **the other cars have no physics.** The player's car has four tyres, an engine, a suspension. An opponent has a **record of 44h bytes**: its place on the lap, its position across the track, a speed, a lateral speed, a lean angle and their rates of change, a few drag factors and a pointer to the routine
that decides what it does. That is the whole car.

The record gave the reading of the whole system. Two lists run through the 33 records (the 32 rivals and the player's own record): a circular one in the **order of the distance round the lap**, which says who is near whom, and an open one in the **race order**, which says who leads. Every field name in the code comes from the use that the routines make of it, and the notes keep
the list, with the usual caveat: names are interpretations.

The routine that does the work is called through a pointer: a **behaviour**. The behaviours found are: a lane-following routine, one follows a car, one goes to the pits, one drives the pit queue, one is for a retired car, one for a crash (instalment 8), one for the player's record. The rebuild
keeps the idea, as a table from the behaviour's address to a Python function (`run_behaviour`).

## The algorithm
### One step of the field
Every step (`field_step`, in the order of the original):
1. The player's record is updated from the real car, so that rivals see him as one of them (instalment 8).
2. **Every car is moved** (`move`): the lateral speed changes by the lateral acceleration, the lateral position by the lateral speed, the lean angle by its rate; the distance to the line goes down by the speed, and when it goes below zero, the car has crossed the line: it is timed, loses a lap to go and may change behaviour (`crossed_line`).
3. **The lists are put back in order** (`sort`): only neighbours are swapped (our reading: that is enough because cars move by small amounts). A swap in the race order is an overtake.
4. **Four cars get their behaviour** (`car_step`), in rotation: with 32 rivals and the player's record, a car is looked at once every 8 steps (about half a second). The behaviour says where to go (a target lateral position) and sets the acceleration; then the steering moves the car to it.

### Steering by prediction
The steering (`steer`) is the part that is almost physics, and it is a small trick. The car does not aim at the target: it computes **where it will be in four steps** if it keeps its lateral speed, and accelerates by the *difference between the target and that prediction, minus eight times its lateral speed*:
```
expected = lateral + 4 * lateral_speed
lateral_acceleration = (target - expected - 8 * lateral_speed) / 64   # clamped by speed / 64
```
This is a proportional controller with a damping term: the car goes to the target without oscillating. The lean angle that the picture needs is derived from the same acceleration, plus a pull on the banked stretches; the speed loses a little to the lean and to a rolling drag taken from a table, and gains the acceleration set by the behaviour.

### Choosing a lane
Each rival follows one of **three lanes**; each lane is a table of lateral positions along the lap, sampled every 128 units of distance (`follow_lanes`, with the figure):

![Lane choice: free lanes, cars ahead and behind](07-lanes.svg)

- A car within 180 units (60 ft) behind **blocks the lane** it is in (`blocked_lanes`): a rival does not cut in front of it; cars close ahead narrow the free range. Cars farther than 90 units count only if the gap is closing. A crashed car ahead is ignored.
- Cars within 1000 units ahead exert **pressure** on the lane they are in (`pressure_from_ahead`): slower traffic ahead in a lane slows the car that follows it.
- The lane is kept if it is free; otherwise the car looks for the nearest free one, and if there is no room at all every lane gets the greatest pressure, doubled. A small table of masks encodes which lane may replace which.
- The acceleration is a base value of the car minus a laps counter minus the pressure of the lane chosen. Each car has **its own base**, drawn from the random numbers at the start (instalment 6): this is where the differences of speed between drivers come from. We did not find why the laps counter, which counts down to the next
  pit stop, is subtracted; fuel load would fit, but it is a guess.

### Incidents
Every 16 behaviour calls (about 8.5 s of play) a car has a **chance of an incident**: a random number below a limit, in 65,536. The limit is very small on the straights and **nine times larger** in the corners and at the ends of the straights, found in a table by distance. If it happens, a random amount is added to the car's lean rate, and the car goes to the crash behaviour (instalment 8).
The random numbers come from one generator seeded at the start of the session (a table of 55 words and two moving indexes).

### Pit stops and retirements
When the laps counter of a car runs out, it changes its behaviour to **the pit route** (`pit_route`). The route is a sequence of lateral targets by distance, then a braking that stops the car in the distance left to its stall (`stopping`), then a **service time** drawn at random (shorter in a race than in practice) during which the car stands still.
Cars waiting for the pit lane join a queue behind the car ahead (`join_queue`, `pit_queue`). Outside practice, a car with the finished flag **retires**; a car that stood for a long service time may retire with a **reason** drawn from a table of 11 (`retire`). A retired car's behaviour simply drops the steering: it stays where it is.

## The checks
See the [interlude](checks.md). Each part has its own test and its own live session.

| Part | Unicorn | Planted errors | In the running game |
|---|---|---|---|
| Movement, order, steering | 5,000 movements, 3,000 chained steps, 25,000 steering calls, identical | 18 of 18 | race of 11 minutes: 266 passes, 1,084 steering calls, 89 laps, 58 changes of order; identical but 6 that span several steps |
| Lane behaviour | 20,000 situations (4,886 incidents), identical | 29 of 37 (the 8 others change nothing) | 2,520 calls: 2,465 identical, 50 span two calls, **5 unexplained** |
| Special behaviours (pit, queue, retirement) | 14,000 situations and 2,500 whole calls, identical | 40 of 53 (5 equivalent, 8 at boundary values the generator never reaches) | 4,967 calls: 4,467 identical, 422 not compared (crashed cars), 78 different: 67 explained by two neighbouring records |

The unexplained cases deserve a plain word. In five calls the memory is identical and only the *returned* lateral position differs; four of them were cars in the pit-route behaviour. They were left open. The 67 explained cases are not proof by themselves: replaying the rebuild for both cars gives the original's bytes exactly, which is why they count as explained.

**Not covered live:** the "follow a car" behaviour, the pit queue, the failure reasons, the incident itself (no incident was caught: about 2% of the calls were sampled), the finish flag, and a rival overtaking the player.

## Take-aways
1. **Fake it cheaply.** Opponents with no tyres, only a speed, a lane and a lean, are enough to look and race like cars; the physics budget goes to the one car that matters.
2. **A behaviour is a pointer.** One routine address per car makes lane-following, pit stops, retirement and crashes interchangeable states of the same record.
3. **State what stays open.** Five calls disagree in a returned value and nobody knows why; the documentation says so.

**In the code:** `indy500/field/cars.py` (`move`, `sort`, `steer`), `behaviour.py` (`follow_lanes`, `blocked_lanes`, `pressure_from_ahead`), `special.py` (`pit_route`, `retire`, `run_behaviour`), `field.py` (`field_step`). **In the notes:** [opponents.md](../opponents.md).
