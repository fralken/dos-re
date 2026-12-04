# Reverse engineering MS-DOS programs

Goal: rebuild the C source of DOS executables from the binary alone, checking every
hypothesis against real behaviour.

## Language
Talk to the user in Italian. Everything else is in English: code, comments, identifiers,
file and folder names, program messages, documentation and commit messages.

## Tools
- Ghidra via the `pyghidra-mcp` MCP server (port 8000), Spice86 via `spice86` (port 8081).
- `scripts/start.sh ghidra [exe...]`, `scripts/start.sh spice86 exe`, `scripts/stop.sh`.
  Spice86 options: `DEBUG=1` (start paused), `ARGS="..."` (DOS arguments).
- Spice86 is built with `patches/spice86-no-cfg-autofollow.patch` (it aborted on frequent
  pauses with a window); apply it again after updating. Its output is in `work/logs/`.
- Spice86 mounts the executable's folder as C:, so work on a copy in `work/`.
- Open Watcom is in `tools/openwatcom` (`WATCOM`, `PATH=$WATCOM/binl64`, `INCLUDE=$WATCOM/h`);
  `wdis` disassembles object files. DOSBox-X and `ndisasm` are installed system-wide.

## Analysis rules
- Decompiler output is a hypothesis: confirm it with the disassembly and with emulation.
- Check non-returning calls by hand (`int 21h`, AH=4Ch): Ghidra may absorb the code
  that follows.
- Check arguments and return values (registers and stack): Ghidra may drop them or
  mistake the stack for global variables.
- Search for strings in raw bytes too: short or `$`-terminated ones are missed.
- Identify runtime library code and set it aside.
- Call `save` after renaming or commenting in Ghidra.
- For programs that exit immediately, start Spice86 with `DEBUG=1`.
- Killing Spice86 does not save the dumps.

## Status and verification
- Keep `docs/functions.md` up to date: `unknown`, `hypothesized`, `verified`.
  `verified` requires a test that was actually run, noted in the evidence column.
- Report precisely what was tested and what was not.
- One commit per coherent group of functions.

## Benchmark (`bench/`)
- Original: `bench/gems.exe`, run as `PROG LEVEL COMMANDS RESULT`.
- Rebuild goes in `bench/rebuild/`: sources, `build.sh`, `rebuilt.exe` and the linker
  map `rebuilt.map`. Functions are not `static`, one per recognised original function.
- Check: `scripts/compare.py bench/gems.exe bench/rebuild/rebuilt.exe bench/cases`
- You may add your own cases to `bench/cases`. Hidden cases exist: passing the visible
  ones is not enough, the logic must be reproduced.
- Targets: identical behaviour first, then identical instructions function by function
  (identify compiler, memory model and options).
- The original source is off limits: work only inside `dos-re` and do not look for it
  elsewhere (other folders, session histories, temporary files).

## Target: Indianapolis 500: The Simulation (1989)
Goal: understand and rebuild the **game logic** (physics, opponents, race rules, failures,
data formats). Recovering the original source or matching bytes is not a goal.
Personal study only: never publish code or data from the game.

- Facts and findings: `docs/indy500/notes.md` (the index; the topics are in the files next to it, `open-points.md` lists what is not done or not checked).
- Original files in `games/` are read-only. Work in `work/indy500/` (ignored by Git).
- Never commit game files, memory dumps, listings or generated overrides.
- Mostly assembly: do not assume C calling conventions; check registers and flags.
- A rebuilt routine is `verified` only after comparing registers and memory with the
  original in Spice86.

### Layout of `indy500/` (a package; run everything from the repository root)
- `indy500/core/`: the basics, with no knowledge of the game logic: `memory.py` (the `Memory` class: the data segment of the game with word access, the argument `m` of the
  rebuilt routines), `fixed_math`, `gamefiles`, `archive`, `bitmap`, `palette`, `shapes` (the files and pictures of the game).
- `indy500/hardware/`: emulators of the hardware, with no knowledge of the game: `ega.py` (planar video), `opl2.py` (the sound chip).
- `indy500/drivers/`: the drivers of the game rebuilt, which drive the hardware: `gfx/` (the EGA graphics driver, one module for each kind of entry: lines, fills, cars,
  cockpit, timer, sky, wipe; `gfx/__init__` gathers them), `adlib.py` (the AdLib driver), `text.py`, `palette.py`.
- `indy500/sound/`: the game's own sound routines: `layer.py` (the layer over the driver, C2E7-C640), `car_sound.py` (the engine sounds while driving), `replay_sound.py`.
- `indy500/track/`: the geometry of the oval (`track`, `plane`, `track_limits`). `indy500/physics/`: the player's car (`physics` one step, `air`, `controls`, `engine`, `motion`,
  `suspension`, `tyre_forces`, `tyres`, `wheel_slip`, `wall_response`, `barriers`). `indy500/field/`: the other cars (`cars`, `behaviour`, `special`, `crash`, `field`, `start`, `player`: what a contact with a car does to the player's).
  `indy500/race/`: the session (`settings`, `laps`, `session`, `car_choice`). `indy500/gameplay/`: the rules of the race (`rules`: the race director), `world` (the player's step), `effects` (sparks, debris and crashes), `recording` (the tape of the replay).
  `indy500/engine/`: the game without a screen or a sound: `game.py` (`Game`: the state of a session and `step`, the order of the original's loop) and `boot.py` (the state before the first session).
  `core/car_state.py` holds the addresses of the variables of the player's car that every part uses; `track/tables.py` the tables of the track.
- Dependencies between the packages go one way (core, hardware, drivers; track, physics, race, field, gameplay; engine; render3d; replay; then `frontends/`); `scripts/check_layers.py` checks it
  (and `scripts/test_indy500.sh` runs it first). `scripts/test_indy500.sh [--quick]` runs all the comparison tests.
- `indy500/render3d/`: the 3D scene: `scene` (display lists and their object processors), `clip` and `edges` (the cutting of lines and polygons as the original does it), `camera`,
  `car_sprites`, `views` (cockpit, high camera, sky), `common`, and the instruments of the cockpit (`gauges`, `status_bar`). `indy500/replay/`: the Instant Replay: `camera`, `cars`, `play`,
  `screen`, `draw`. Nothing in these packages needs Unicorn or a window.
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
  - `game/`: the full game (`python3 -m indy500.frontends.game [SETTINGS_FILE] [--no-sound] [--zoom=N]`): the view from above plus the view from the cockpit (key V, `cockpit.py`: the 3D scene
    with the dashboard, the needles and the status bar) and the Instant Replay (key I: six views, the TV band, the rolling line at the end of the tape, the sound).
  - `platform/`: what depends on the computer: `audio.py` (real-time sound: the rebuilt AdLib driver feeding the software chip, piped to aplay or pw-play; M mutes), `music.py`
    (`python3 -m indy500.frontends.platform.music [SECONDS]` plays the music; needs numpy and aplay or pw-play), `viewer.py` (browses the pictures of the archives:
    `python3 -m indy500.frontends.platform.viewer`; `--shapes` and `--planar` write the car drawings and the planar pictures: crowd, dashboards, TV band).

### Preparing the files of the game (needed to run anything in `indy500/`)
The code reads the user's own copy of the game, never data kept in this repository. Everything
it needs is in `work/indy500/run/` (ignored by Git): `INDYU.EXE` (the executable with its EXEPACK
compression removed), `INDY.1`, `INDY.2`, `DEFSET.1-3` and, if present, `SETTING.1-3`.
1. Put the original files of the game (`INDY.EXE`, `INDY.1`, `INDY.2`, `DEFSET.n`...) in a folder,
   for instance `games/indianapolis-500-the-simulation/`.
2. Install `deark` (https://entropymine.com/deark/, version 1.7.3 was used), or build the copy
   in `tools/deark`.
3. Run `scripts/prepare_indy500.sh FOLDER`: it copies the files, unpacks the executable and
   prints the SHA-256 of the original and of the unpacked executable, which must start with
   `8f068e0a31cbccb5` and `0e91361eb580b13b`.
4. Run the program (`python3 -m indy500.frontends.game` (or `topview`), needs Python 3 with tkinter) or the tests
   (`uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_laps`).
Spice86, Ghidra, `work/indy500/*.jsonl` and `work/indy500/sessions/` serve only to compare the
rebuild with the game while it runs (`indy500/live`) and to study it: the program and the tests
never need them.

