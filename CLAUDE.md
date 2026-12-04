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
- Keep a table of the functions and their state: `unknown`, `hypothesized`, `verified` (in the notes of the project).
  `verified` requires a test that was actually run, noted in the evidence column.
- Report precisely what was tested and what was not.
- One commit per coherent group of functions.

## Projects
- Each program under study is a folder in `projects/<name>/` with its own `CLAUDE.md` (goal, layout, how to prepare its files), its notes (`docs/`), its scripts and its code. Read the
  `CLAUDE.md` of the project you work on.
- Shared by all the projects: `scripts/` (the tools: start Spice86 and Ghidra, the client of Spice86, comparison of sessions), `patches/`, `tools/` (downloaded: ignored),
  `work/` (scratch files, dumps, logs and captures; one subfolder for each project, `work/<name>/`; ignored), `games/` (the original files of the games, read-only; ignored).
- `README.md` explains how to set the tools up and the method to follow to start a new project.
- Projects so far: `projects/indy500/` (Indianapolis 500: The Simulation, 1989).
