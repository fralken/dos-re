# Race, session and settings

Laps and pit box, the start of a session and the rules of a race, the settings files and the initial state, the car settings and the pit changes, the choice of the car. (Index of the notes: [README.md](README.md).)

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
  The result stays until the next attempt: the start of a session (7CED) leaves `9A4E`, `9A54` and the words `+3Ah`, `+3Ch`,
  `+3Eh` of the records, so a practice between the qualifying and the race does not change the grid. The rebuild makes the data
  segment again at every session, so `laps.keep_qualifying` carries these words (also to a new team: 0BE26 does not touch them);
  before, a race after any other session put the player last.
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
`9851`, written by 3B89 (the function keys: below). Compared live only in Unicorn, status `hypothesized`: qualifying
average, completion and ranking (7AC4), losing an attempt in the box, anything in a race.

Between samples the game clock advanced 0.23 s per second of real time (this machine, GUI,
breakpoints active; cause not determined).

The function keys (3B89, `settings.function_key`, status `verified` in Unicorn: `tests/test_function_key.py`, 3000 cases, whole data segment identical):
the scan code (F1 3Bh to F10 44h, and 45h for the pit board) picks a byte of the table at `1562` and stores it in `9851` (F1 0 the lap information,
F2 1 the standings, F3 2 fuel...); for the standings `9857` (the middle row of the three) is the place of the player in the race (`9A52`) or on the
grid (`9A54`), kept between 2 and 32. The game presses F1 itself at every timed lap of a qualifying attempt (call 3Bh of 31B5) and F2 at its end
(3Ch), so the standings open in the status bar when an attempt is complete. The programs follow these calls and have the keys F1 and F2 (before,
the calls were only messages and the standings never opened in the cockpit).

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

## The car: setup file, engine and dashboard (`race/car_choice.py`)
- The garage menu (BE26) loads the default setup of the car, stores the car in `348Ah` and calls 379E. BAE6 takes `car + 3` as the index in the table of file
  names at 358Bh: DEFSET.2 for the car 0 (the red dashboard), DEFSET.1 for 1 (blue), DEFSET.3 for 2 (yellow); the table starts with SETTING.1-3.
- 379E sets the constants of the engine, two sets: the red car (`348Ah` = 0) `97A6..97B2` = 470h, 109Ah, 76Ch, 7C2h, 3F60h, 122Ah, 48h and the flags 91h of the
  player's record (+43h); the blue and the yellow car 352h, 1676h, 9C4h, 5C0h, 29DFh, 1770h, 12h and 11h (the values that the executable has as its initial
  ones, which is why the rest of the rebuild used only this set). The sound also depends on it (3369: the red engine runs 3/4 of the revolutions).
- The driving program has the key K for the garage: it starts the session again with the setup and the engine of the next car. The tests of the whole
  step now generate the states of the three cars with their engine (`tests/generated.py`): 36000 steps of the whole physics step are identical to the original,
  the red engine included.

## The length of a race: the laps plus one (`A518`)
- The menu stores the laps of the race plus one in `A518` (3Dh for 60, C9h for 200) and every car starts with that number of laps left (`[car+4]`): the cars start
  behind the line, so the first crossing, at the start, takes one away. The status bar prints `OF A518-1` and `LAP A518 - laps left` (1 on the first lap after the start).
  The rebuild stored the laps without the one, so a race of 10 laps lasted 9 and the bar went from 0 to 9; `boot.start_session` now stores laps + 1
  (the tests of the start and the laps are unchanged: they take the value from the state).
