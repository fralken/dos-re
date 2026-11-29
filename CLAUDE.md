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
