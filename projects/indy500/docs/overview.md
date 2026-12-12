# Overview: the files, the layout of the executable, the first sessions

What the game is made of, how it starts, the units and the rate of the simulation, the manual. (Index of the notes: [README.md](README.md).)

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
