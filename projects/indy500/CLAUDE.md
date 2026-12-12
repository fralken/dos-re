# Indianapolis 500: The Simulation: the project

The rules and the tools common to all the projects are in the `CLAUDE.md` of the root of the repository (dos-re). Commands below are run from `projects/indy500/`.

## Target: Indianapolis 500: The Simulation (1989)
Goal: understand and rebuild the **game logic** (physics, opponents, race rules, failures,
data formats). Recovering the original source or matching bytes is not a goal.
Personal study only: never publish code or data from the game.

- Facts and findings: `docs/README.md` (the index; the topics are in the files next to it, `open-points.md` lists what is not done or not checked).
- Original files in `games/` are read-only. Work in `work/indy500/` of the repository root (shared `work/`, ignored by Git).
- Never commit game files, memory dumps, listings or generated overrides.
- Mostly assembly: do not assume C calling conventions; check registers and flags.
- Number style in the code: hexadecimal for addresses and offsets (of the data segment, of a car record), for bit masks, flags and angles, and for codes (colours, characters of text
  (`ord("0")` for a digit), chip registers, opcodes, event and reason codes) (`WORD`, `SIGN`, `MAX_SIGNED`, `DWORD` in
  `core/fixed_math.py` name the masks of a 16 and 32 bit value); decimal for the quantities of the game (limits, weights, places on the lap, pixels, counts, times); every address and record
  offset gets a name. Changes of style must leave the tests identical (they are run before the commit; one module for each commit).
- A rebuilt routine is `verified` only after comparing registers and memory with the
  original in Spice86.

### Layout of `indy500/` (a package; run everything from `projects/indy500/`)
- `indy500/core/`: the basics, with no knowledge of the game logic: `memory.py` (the `Memory` class: the data segment of the game with word access, the argument `m` of the
  rebuilt routines), `fixed_math`, `gamefiles`, `archive`, `bitmap`, `palette`, `shapes` (the files and pictures of the game).
- `indy500/hardware/`: emulators of the hardware, with no knowledge of the game: `ega.py` (planar video), `opl2.py` (the sound chip).
- `indy500/drivers/`: the drivers of the game rebuilt, which drive the hardware: `gfx/` (the EGA graphics driver, one module for each kind of entry: lines, fills, cars,
  cockpit, timer, sky, wipe; `gfx/__init__` gathers them), `adlib.py` (the AdLib driver), `text.py`, `palette.py`.
- `indy500/sound/`: the game's own sound routines: `layer.py` (the layer over the driver, C2E7-C640), `car_sound.py` (the engine sounds while driving), `replay_sound.py`.
- `indy500/track/`: the geometry of the oval (`track`, `plane`, `track_limits`). `indy500/physics/`: the player's car (`physics` one step, `air`, `controls`, `engine`, `motion`,
  `suspension`, `tyre_forces`, `tyres`, `wheel_slip`, `wall_response`, `barriers`). `indy500/field/`: the other cars (`cars`, `behaviour`, `special`, `crash`, `field`, `start`, `player`: what a contact with a car does to the player's).
  `indy500/race/`: the session (`settings`, `laps`, `session`, `car_choice`). `indy500/gameplay/`: the rules of the race (`rules`: the race director), `world` (the player's step), `effects` (sparks, debris and crashes), `recording` (the tape of the replay).
  `indy500/engine/`: the game without a screen or a sound: `game.py` (`Game`: the state of a session and `step`, the order of the original's loop) `boot.py` (the state before the first session) and `demo.py` (the demo of the opening: a race simulated while it is shown).
  `indy500/menus/`: the menu engine (`menu.py`), the credits script (`opening.py`) and the descriptions of the menus and their messages (`screens.py`); they draw through the graphics driver, and
  the program in `frontends/game/menu_screen.py` drives them.
  `core/car_state.py` holds the addresses of the variables of the player's car that every part uses; `track/tables.py` the tables of the track.
- Dependencies between the packages go one way (core, hardware, drivers; track, physics, race, field, gameplay; engine; render3d; replay; then `frontends/`); `scripts/check_layers.py` checks it (and that no module binds a constant (a name in capitals) twice: a second binding would hide the first)
  (and `scripts/test_indy500.sh` runs it first). `scripts/test_indy500.sh [--quick]` runs all the comparison tests.
- `indy500/render3d/`: the 3D scene: `scene` (display lists and their object processors), `clip` and `edges` (the cutting of lines and polygons as the original does it), `camera`,
  `car_sprites`, `views` (cockpit, high camera, sky), `common`, and the instruments of the cockpit (`gauges`, `status_bar`). `indy500/replay/`: the Instant Replay: `camera`, `cars`, `play`,
  `screen`, `draw`, `demo` (the demo as a replay), `file` (the instant replay file). Nothing in these packages needs Unicorn or a window.
- The packages above are the rebuilt game logic (the old `sim/` is gone); they import nothing from `live`, `tests` or `frontends`.
- `indy500/live/`: comparisons with the original running in Spice86 (MCP port 8081). They run
  with the system `python3` (no Unicorn): `python3 -m indy500.live.live_laps LOG.jsonl`.
  They never import from `tests`. `link.py` is the connection to Spice86 (and the images that
  remember which bytes the rebuild writes); `sampler.py` is the loop of the comparisons that
  sample a routine at its entry and exit (a comparison sets ENTRY, EXIT, REBUILD, WRITTEN).
- `indy500/tests/`: comparisons with the original bytes in Unicorn:
  `uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_laps [cases]`.
  `machine.py` loads the original code in Unicorn; `scenarios.py` builds random fields of
  cars; `generated.py` generates game states from the game files; `adlib_oracle.py` runs the
  AdLib driver of the game and records its writes to the sound chip.
- `indy500/frontends/`: the programs, built on the packages above (they depend on them, never the other way round):
  - `topview/`: the stylised view from above (`python3 -m indy500.frontends.topview [SETTINGS_FILE] [--no-sound]`): physics, gameplay and the sound, without the 3D scene and the replay
    (`car.py` the `Car`: a `Game` with the panel and the messages, `setup.py` the settings panel and its keys, `help.py` the list of the keys (key H in the programs), `view.py` the window; `check_layers.py` forbids `render3d` and `replay` here).
  - `game/`: the full game (`python3 -m indy500.frontends.game [SETTINGS_FILE] [--no-sound] [--no-menu] [--won] [--zoom]`): the view from above plus the view from the cockpit (key V, `cockpit.py`: the 3D scene
    with the dashboard, the needles and the status bar) and the Instant Replay (key I: six views, the TV band, the rolling line at the end of the tape, the sound), and the credits and the menus first (`menu_screen.py`, on the engine of `menus/`; `--no-menu` skips them and starts in the view from above; `--zoom` enlarges the graphic screen to the window; `--won` shows the victory ceremony without winning).
  - `platform/`: what depends on the computer: `audio.py` (real-time sound: the rebuilt AdLib driver feeding the software chip, piped to aplay or pw-play; M mutes), `music.py`
    (`python3 -m indy500.frontends.platform.music [SECONDS]` plays the music; needs numpy and aplay or pw-play), `viewer.py` (browses the pictures of the archives:
    `python3 -m indy500.frontends.platform.viewer`; `--shapes` and `--planar` write the car drawings and the planar pictures: crowd, dashboards, TV band).

### Preparing the files of the game (needed to run anything in `indy500/`)
The code reads the user's own copy of the game, never data kept in this repository. Everything
it needs is in `work/indy500/run/` of the repository root (ignored by Git): `INDYU.EXE` (the executable with its EXEPACK
compression removed), `INDY.1`, `INDY.2`, `DEFSET.1-3` and, if present, `SETTING.1-3`.
1. Put the original files of the game (`INDY.EXE`, `INDY.1`, `INDY.2`, `DEFSET.n`...) in a folder,
   for instance `games/indianapolis-500-the-simulation/`.
2. Install `deark` (https://entropymine.com/deark/, version 1.7.3 was used), or build the copy
   in `tools/deark` (of the repository root).
3. Run `scripts/prepare_indy500.sh FOLDER` (from `projects/indy500/`): it copies the files, unpacks the executable and
   prints the SHA-256 of the original and of the unpacked executable, which must start with
   `8f068e0a31cbccb5` and `0e91361eb580b13b`.
4. Run the program (`python3 -m indy500.frontends.game` (or `topview`), needs Python 3 with tkinter) or the tests
   (`uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_laps`).
Spice86, Ghidra, `work/indy500/*.jsonl` and `work/indy500/sessions/` serve only to compare the
rebuild with the game while it runs (`indy500/live`) and to study it: the program and the tests
never need them.

