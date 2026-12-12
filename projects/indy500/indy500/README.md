# indy500: a rebuild of Indianapolis 500: The Simulation (1989), for study

The game logic, the graphics and the sound of the game, rebuilt from the executable and checked against it. It reads your own copy of the game (nothing of it is stored here)
and needs Python 3 (the programs need `tkinter`; sound needs `numpy` and `aplay` or `pw-play`; the tests need `uv` and Unicorn).

## Run (from `projects/indy500/`)
1. Prepare the files of the game: `scripts/prepare_indy500.sh FOLDER` (see `CLAUDE.md` of the project, "Preparing the files of the game"); they go to `work/indy500/run/` of the repository root.
2. `python3 -m indy500.frontends.game` the full game: the credits, the demo and the menus first, then the car seen from the cockpit; V switches to the view from above, I is the Instant Replay, Esc the menus, H lists all the keys.
   Options: `--no-menu` (start driving in the view from above), `--no-sound`, `--zoom` (the graphic screen as large as the window allows, otherwise 3 times the 320x200 screen), `--won` (show the victory ceremony without winning).
   `python3 -m indy500.frontends.topview` the stylised view from above only.
3. `scripts/test_indy500.sh --quick` runs the comparison tests with the original code (Unicorn); without `--quick` each test runs its own number of cases.
   `python3 scripts/check_layers.py` checks that the packages depend on each other in the allowed direction.

## The packages (each depends only on the ones above it in this list)
| Package | What it is |
|---|---|
| `core` | the data segment (`Memory`), integer trigonometry, the files and archives of the game, the addresses of the car state |
| `hardware` | the EGA video memory and the OPL2 sound chip as hardware (they know nothing of the game) |
| `drivers` | the game's own drivers, rebuilt: the EGA graphics driver (`gfx/`), the AdLib driver, text, palettes |
| `track` | the geometry of the oval |
| `physics` | the player's car: controls, engine, wheels, tyres, suspension, air, walls |
| `race` | the session: settings, laps and pit box, the choice of the car |
| `field` | the other cars: movement, behaviour, contacts and crashes |
| `gameplay` | the rules of the race, the step of the player's car, the effects of a crash, the recording for the replay |
| `engine` | the game without a screen or a sound: the state of a session and its step, and the demo of the opening (a simulated race) |
| `sound` | the game's sound routines: the layer over the driver, the engine sounds, the sound of the replay |
| `menus` | the menu engine, the credits of the opening and the descriptions of the menus (they draw through the drivers) |
| `render3d` | the 3D scene: display lists, clipping and polygon edges as the original does them, camera, cars, views, dashboard |
| `replay` | the Instant Replay: cameras, cars, playback, screen, the demo as a replay, the replay file of the File menu |
| `frontends` | the programs: `topview`, `game`, and `platform` (window images, audio output, music, the viewer of the archives) |
| `tests` / `live` | comparisons with the original code in Unicorn / with the running game in Spice86 |

Documentation: `docs/README.md` of the project (the index of the notes by topic and of the story in instalments), with `open-points.md` for what is left to do.
