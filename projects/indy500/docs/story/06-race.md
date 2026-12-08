# 6. The race: settings, laps, pits, rules

## The problem
A car that drives is not yet a game. Something must set the car up before the start, count the laps and time them, rank a qualifying lap among 32 rivals, arrange a grid, and tell the field when to slow down behind a crash. None of it is physics, and none of it lives in the physics code.
Where is it, and how is it organised?

## The investigation
The game has three sessions: **practice**, **qualifying** and **race**. A single variable says which one is running, and the other routines test it. So the rules are not in one place, and that variable is the thread to follow.

Three findings shaped the work:
- **A settings file is a list of keystrokes.** A file of 27 words holds the car's setup. The loader copies each word into the variable named by a table, and then "presses the keys" of items 23 down to 1, as if the player had chosen each one by hand, with the same test of whether that change is allowed here
  (`load_settings`). The setup screen, the files and the pit changes are one mechanism.
- **The initial state needs no recording.** At first the tests used states captured from a game in play. The data segment of the executable already holds the initial values; a settings file gives the car; the start of a session places everything (`start_session`).
  The 23 bytes that still differed from a recorded car were all counters that depend only on how long the car has been running.
- **The rebuild was one lap short, and the comparison did not show it.** The menu stores the laps of the race *plus one*, because the cars start behind the line and the first crossing takes one away. Our rebuild stored the laps without the extra one: a race of 10 laps lasted 9 and the status bar counted from 0 to 9.
  The tests passed, since they take the value from the state they are given. It showed in the status bar, and it is a reminder that a test only proves what it looks at.

## The algorithm
### Setup and pit changes
Each item (fuel, wings, tyre compound, tyre pressure, shocks, camber, gears, anti-roll bars, boost) is a small record: a variable, a range, a step and what applying it does (`apply`, `change`, `confirm`). Two examples show the idea. Choosing **fuel** in steps of 5 gallons up to the tank size
sets the tank, and the mass becomes fuel plus the empty-car constant (instalment 4). Choosing a **compound** mounts a *new* tyre: its heating factor, best temperature, grip limit and wear counter are read from tables (`new_tyre`), and its pressure starts as the
setting scaled by temperature (instalment 5). Outside practice, changes are allowed only **in the pit box**, and in a race the shocks, camber and gears cannot be changed at all.

The pit box is a rule, not a place on the map: a car **standing still** (speed zero), with lateral position below 75 and a distance along the lap in a short stretch near the line, is "in its box" (`pit_box`). Arriving opens the pit board, leaving closes it. In qualifying, stopping in the box **loses the attempt**.

### Time and laps
The game runs at 15 steps a second but shows hundredths of a second. The clock adds 10 hundredths in two steps out of three, which averages 6.67 per step, exactly 100 every 15 steps (`clock`). The lap time is then **interpolated at the line**: when the car crosses, the code computes how far past the line it is
and subtracts the corresponding fraction of a step (about 7 hundredths per full step), so the time does not depend on where the 15 steps a second happened to fall (`count_lap`):
```
crossing = moved from before the line to after it (either direction)
if crossing is forward and the previous crossing was forward too:
    time = lap_time - (distance_past_line * 7 / movement)
    speed = 90,000,000 / time      # 2.5 miles, in hundredths of a second and of a mile per hour
    keep last and best
else: restart the lap timer       # first crossing of a session, or going backwards
```
The two forward crossings in a row are what makes the first lap after the start, or after reversing over the line, not count.

### Qualifying
The player makes laps; the first is not timed, the next four are, and their **average** is the result. The 32 rivals have **fixed qualifying speeds**, spaced at equal steps from 195.32 mph up to 227.56 mph (`qualifying_result`).
The player is inserted in a linked list of the cars ordered by speed, in front of the first car that is faster, and the grid place is 33 minus the number of cars he is faster than. These are the same numbers that arrange the grid of the race.

### The start of a session
The start (`start_session`) places the car from a record: in practice in the pit box, in qualifying already moving on the track (speed 15,000, about 200 mph), in a race in its grid place. It clears the timers, chooses a gear for the speed, gives a healthy engine, puts in the fuel of the setting, and mounts **new tyres, at a different temperature in practice
(149 F) and in the other sessions (229 F)**. Damage from contacts is on in qualifying and off in practice.
A race puts the 32 cars in rows of three, each row further back and slower than the one before, in the order of the qualifying list (`setup_field`); practice scatters the rivals along the lap, each place with a 23 % chance; qualifying leaves the player alone on the track.
The random numbers of the whole game come from one seed, a table of 55 words filled by a small recurrence (`seed_random`).

### Three cars
The garage chooses a car (red, blue or yellow), and with it a settings file and a set of engine constants (`choose`). The red car's engine has different constants and runs 3/4 of the revolutions in the sound. The blue and yellow cars share the constants that the executable has as initial values, which is why the
first steps of the rebuild used only that set.

### The rules of a race
Every step of a race the "race director" looks at the flags (`director`). The state machine is small (see the figure):

![The yellow-flag cycle](06-yellow.svg)

- The **finish** of the player shows the standings, and if he is the leader the winner effect.
- Without the yellow-flag rule (an option of the race, active only in long ones) a crash only shows the flag for 75 steps (5 seconds).
- With the rule, 75 steps after a crash the **yellow** starts (`caution_start`): every car queues behind the leader, if enough laps remain, some are sent to the pits at random, and the cars' behaviours change from "drive" to "follow".
  The **player's throttle is capped** by a behaviour assigned to his own car, which measures the gap to the car ahead and closes the cap as it narrows (`caution_player`): this is how the game keeps the player in line, rather than by controlling the car.
- The crashed cars are **towed away** one by one, but only once the player is 2,000 units (about 670 ft) from them (`tow_away`).
- When the leader reaches a **restart zone** near the line, the flag turns green and the behaviours go back (`green_flag`). The white flag is shown when the leader has one lap left.

## The checks
See the [interlude](checks.md). **Settings, laps and the pit** are the best covered.

| Part | Unicorn | Planted errors | In the running game |
|---|---|---|---|
| Laps, clock, pit box, session start | 95,974 single steps (4,026 divide faults in both), 10,000 qualifying results, 49,950 session starts, 126,800 chained steps with 129 completed attempts | 38 of 39 detected (the other cannot change the result) | 414 of 418 samples identical; the other four span several steps and match exactly when the rebuild is applied two or three times |
| Car settings and pit changes | 200,000 key presses: 191,961 identical, 5,025 divide faults in both, 3,014 not compared | 27 of 28 | 96 + 48 key presses, all identical in the bytes the routine writes except a few explained by steps running in between |
| Settings file | practice, qualifying and race | 4 of 4 | — |
| Plane, start and rules | 40,000 positions, 600 starts, 4,000 cases of flags, tow and green | about 40, all but 4 (three change nothing, one needs a random number exactly at a limit) | not compared |

**Honestly not covered**: the qualifying average and the ranking, losing an attempt in the box, and anything in a race were compared **only in Unicorn**: no whole race was ever played end to end (open points). The notes therefore call the rules of the race `hypothesized` and the lap code `verified` only for what the live sessions covered.
In one live session the game clock advanced only 0.23 s per second of real time (cause not determined), and the open points say that the game runs too slowly in Spice86 to drive a whole race.

## Take-aways
1. **Rules live where the variable is read.** The state of a session is a handful of bytes, and following their readers draws the map of the rules.
2. **Unify mechanisms.** One list of keystrokes serves the keyboard, the files and the pit stops: the original did it, and the rebuild keeps it.
3. **A test checks what it looks at.** The lap that was one too few passed every test: the checks must include what the player sees.

**In the code:** `indy500/race/` (`laps.py`, `session.py`, `settings.py`, `car_choice.py`), `indy500/field/start.py`, `indy500/gameplay/rules.py`, `indy500/engine/boot.py`. **In the notes:** [race-and-session.md](../race-and-session.md).
