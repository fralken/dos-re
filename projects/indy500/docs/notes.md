# Indianapolis 500: The Simulation, notes

Facts and findings about the game (read in the code, measured in the running game) and about the rebuild, by topic. The code is in `indy500/` (the layout of the packages is in
`CLAUDE.md`); every rebuilt routine says in its docstring which routine of the original it is (`0000:xxxx` are offsets of the code segment, `DS:` of the data segment).

**Status words** used in the headings: `verified` = compared with the original (in Unicorn with generated cases and/or in the running game: the evidence is in the section);
`hypothesized` = read in the code or observed, not (fully) compared. Names of variables and routines are interpretations.

| File | What is in it |
|---|---|
| [open-points.md](open-points.md) | What is not done or not checked yet: **start here for later improvements** |
| [overview.md](overview.md) | The files of the game, the layout of the executable, the first sessions, the manual, the step rate and the units |
| [track-and-walls.md](track-and-walls.md) | Track geometry, the lateral limits, the barriers and the wall response, with the live sessions |
| [physics.md](physics.md) | The player's car: one step of the physics, controls, engine, wheels, tyres, suspension, air |
| [race-and-session.md](race-and-session.md) | Laps and pit box, the start of a session, the rules of a race, the settings and the pit changes, the choice of the car |
| [opponents.md](opponents.md) | The other cars: movement, driving behaviour, special behaviours, contacts and crashes |
| [crash-effects.md](crash-effects.md) | Sparks, debris and the full crash: creation, movement, drawing |
| [sound.md](sound.md) | The sound devices, the AdLib driver, the game's sound layer, the engine sounds |
| [graphics.md](graphics.md) | The pictures in the archives, the EGA driver, the 3D scene (display lists, clipping, polygon edges, sky), the cars, the cockpit instruments |
| [replay.md](replay.md) | The Instant Replay: recording, playback, cameras, keys, end of tape, sound, comparisons with the game |
| [story/](story/README.md) | The same work told in instalments, for a reader new to it |
| [menu.md](menu.md) | The menus and the opening sequence (work in progress) |
| [programs.md](programs.md) | The driving programs built on the rebuild |

How the tests work: `scripts/test_indy500.sh [--quick]` runs the comparisons with the original code in Unicorn (`indy500/tests/`); the comparisons with the running game in Spice86 are in
`indy500/live/`. Neither the files of the game nor dumps or listings are kept in the repository.
