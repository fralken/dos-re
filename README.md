# dos-re: reverse engineering of MS-DOS real mode programs

A workspace to study DOS programs (16-bit real mode, EXE/COM): find out what the code does, rebuild it in a readable language, and check every hypothesis against the original.
It holds the tools and the method; each program under study is a project in `projects/<name>/`.

```
dos-re/
  README.md            this file
  CLAUDE.md            the rules for the assistant (language, analysis rules, how the projects are organised)
  scripts/             the tools: start/stop Spice86 and Ghidra, the client of Spice86, comparison of Spice86 sessions
  patches/             patches to the tools (Spice86)
  tools/               the tools themselves, downloaded or built here (ignored by Git)
  work/                scratch files, dumps, logs, captures: one subfolder for each project (ignored by Git)
  games/               the original files of the programs under study, read-only (ignored by Git)
  projects/<name>/     one folder for each program: its CLAUDE.md, notes (docs/), scripts and code
```
See "Organising a project folder" below for what goes in a project.

## 1. Set up the tools (Linux)
What was used (other versions probably work). Everything lands in `tools/`, except what the system provides.

| Tool | What for | How |
|---|---|---|
| **Ghidra** (12.2) with **pyghidra-mcp** 0.3.0 | static analysis: disassembly, decompiler, names and comments, driven from the assistant through MCP | download Ghidra from <https://github.com/NationalSecurityAgency/ghidra/releases>, unpack in `tools/ghidra_<version>`; it needs a JDK (21 or later; 25 was used); pyghidra-mcp runs through `uvx` (see `scripts/start.sh ghidra`) |
| **Spice86** (v16.1) | an emulator with an MCP server: run the program, breakpoints, read memory and registers, dumps of the code executed | clone <https://github.com/OpenRakis/Spice86> in `tools/Spice86`, apply `patches/spice86-no-cfg-autofollow.patch` (`git apply`), `cd tools/Spice86/src/Spice86 && dotnet build -c Release` (needs the .NET SDK 10; `scripts/start.sh` expects `bin/Release/net10.0/Spice86.dll`) |
| **uv** | Python environments; the tests of a project run with Unicorn (`uv run --with unicorn`) | <https://docs.astral.sh/uv/> |
| **deark** (1.7.3) | unpack EXEPACK executables (`deark -m exepack`) and other formats | <https://entropymine.com/deark/>: install it, or build it in `tools/deark` |
| **Open Watcom v2** | build and compare test programs; `wdis` disassembles object files | a snapshot from <https://github.com/open-watcom/open-watcom-v2/releases>, unpacked in `tools/openwatcom` (`WATCOM`, `PATH=$WATCOM/binl64`, `INCLUDE=$WATCOM/h`) |
| **DOSBox-X**, **nasm** (`ndisasm`) | run DOS programs by hand; quick disassembly | from the distribution |

Start and stop the servers: `scripts/start.sh ghidra [exe...]` (port 8000), `scripts/start.sh spice86 exe` (port 8081; `GUI=1` shows the window, `DEBUG=1` starts paused, `ARGS="..."` DOS arguments,
`TIME=0.5` half speed), `scripts/stop.sh`. Output and PIDs are in `work/logs` and `work/run`. Spice86 mounts the folder of the executable as `C:`: work on a copy under `work/`.
The assistant reaches both servers through MCP: register them once for this folder in Claude Code (`claude mcp add --transport http pyghidra-mcp http://127.0.0.1:8000/mcp` and `claude mcp add --transport http spice86 http://localhost:8081/mcp`); `scripts/spice86_client.py` is the same connection from a script (`python3 scripts/spice86_client.py list` lists the tools).

## 2. The method
The aim is to **understand and rebuild**, not to copy: every claim about the program is a hypothesis until it has been checked.
1. **Get the program and identify it.** Copy the original files to `games/<name>/` (read-only). Note the hashes. If the executable is packed (EXEPACK, LZEXE...), unpack it and note the hash of the result.
2. **Look at it from outside.** The layout (segments, relocations, entry point), the strings, the files it reads and writes, how it starts. Ghidra gives the first map; `ndisasm` and raw bytes
   catch what Ghidra misses (short strings, code reached through tables). The decompiler output is a hypothesis: check it with the disassembly.
3. **Watch it run.** Start it in Spice86 (`DEBUG=1` if it exits at once); take dumps of the code executed (`spice86dumpCfgBlocks.json`) in several sessions that do different things
   (`scripts/compare_sessions.py` shows what each session adds): the code that runs when you do X is the code that does X. Killing Spice86 does not save the dumps.
4. **Choose a routine and rebuild it.** Read its assembly (no C calling conventions: check the registers, the flags and the stack), write it as a function on a memory image (the data
   segment of the program) in the language of the project, name the variables by what they do, and write the original offsets in the docstring.
5. **Check it against the original, two ways.**
   - *In Unicorn:* load the original code, run the original routine and the rebuilt one on many generated states (including limit values), and compare the memory and the registers. Plant an error
     in the rebuild to see that the test finds it. This is the main proof: it is fast and exact.
   - *In Spice86:* set breakpoints at the entry and the exit of the routine in the running program and compare what it did with what the rebuild does on the same state. It confirms the real use
     (the game runs slowly in the emulator and cannot be driven precisely: do not rely on situations that need exact timing).
6. **Write down what you know.** Notes by topic with a status for each routine (`unknown`, `hypothesized`, `verified`: `verified` only when a test was actually run, with the evidence), and a list of
   the open points: what is not done, what is not checked. Report exactly what was and what was not tested.
7. **Keep the code in layers.** Rebuilt logic that knows nothing of the screen, of the hardware or of the tools; then the drivers and the emulated hardware; then the programs. A script that checks the
   direction of the dependencies keeps it that way.
8. **One commit per coherent group of functions.** Never commit the files of the program, memory dumps, listings or anything derived from the original (that is why `games/`, `work/` and `tools/` are ignored).

Things learned the hard way: too many breakpoints at once make the Spice86 server time out (use one at a time, with a condition when possible); a CPU that throttles makes the emulated game pause (turn the
power saving off); when the sampled situation cannot be reproduced live, generate it in Unicorn.

## 3. Organising a project folder
One folder for each program, `projects/<name>/`. A shape that has worked (adapt it, but keep the separations):

```
projects/<name>/
  CLAUDE.md            the goal and what is allowed, the layout of the code, how to prepare the files, the rules of this project
  docs/
    README.md          the index of the documentation: the status words, one line for each topic file and folder
    open-points.md     what is not done and what is not checked yet: the list to come back to
    <topic>.md         one file for each topic (the files and the layout of the executable, a subsystem, a data format...)
  scripts/             prepare the files of the program, run the tests, check the dependencies, analyse a session
  <package>/           the code (below)
    README.md          how to run it, what each package is
```
**Where the program's files go.** Never inside the project: the originals in `games/<name>/` (read-only), what the work derives from them (the unpacked executable, the files the code reads, dumps,
captures, scratch scripts) in `work/<name>/`; the preparation script is what makes `work/<name>/run/` from `games/<name>/`. The code finds them from the root of the repository, not from the
folder it is run from.

**The code, in layers.** Each package depends only on the ones before it; the order below is a starting point:
1. *basics*: the image of the data segment (one class with word access that every rebuilt routine takes), integer arithmetic as the program does it, the reading of its files and archives;
2. *hardware*: emulators of what the program drives (video card, sound chip), knowing nothing of the program;
3. *drivers*: the program's own drivers, rebuilt (graphics, sound), which drive that hardware;
4. *logic*, one package for each context (the geometry, the physics, the rules, the behaviour of the other actors...), working on the data segment and never on a screen;
5. *engine*: the program without a screen or a sound: its state and its step, in the order of the original's main loop;
6. *presentation*: what draws and what plays (the scene, the instruments, the sound routines), built on the engine;
7. *frontends*: the programs that show it (windows, audio output, tools for the pictures): everything that depends on the computer is here;
and, next to the layers, `tests/` (comparisons with the original code in Unicorn) and `live/` (comparisons with the running program in Spice86; they run without Unicorn). `tests/` and `live/` may import
everything; nothing imports them. A small script lists the allowed direction of the imports and fails on the others; the tests run it first.

**Conventions that make the rest easier**
- One module for each group of routines of the original; the docstring says which (`0000:xxxx-yyyy`) and what its status is; a name is an interpretation until a test says otherwise.
- The rebuilt routine works on the data segment image (`m[address]` words, `m.data[address]` bytes) and keeps the original's variable addresses as named constants, so that a test can compare the whole segment.
- A test for each routine: generated states (including limit values), the original code and the rebuild on the same state, the whole memory compared; and a planted error to see that the test fails.
- A script that runs all the tests (with a quick mode) and prints one line for each.
- The notes by topic, with the status of each routine and the evidence; the open points in one file; the commands to run everything in the `CLAUDE.md` of the project.

## 4. Start a new project
1. `mkdir projects/<name>` and the files above, even if they are nearly empty at first.
2. Put the original files in `games/<name>/`; write the script that copies what the rebuild reads, and unpacks the executable, into `work/<name>/run/` and prints the hashes.
3. Open the executable in Ghidra (`scripts/start.sh ghidra <exe>`) and run it in Spice86 (`scripts/start.sh spice86 work/<name>/run/<exe>`); begin with steps 2 and 3 of the method.
4. Keep everything in the package of the project at first. When a second project needs something the first already has (an emulator of the video card or of the sound chip, the connection to Spice86, the
   loading of the original code in Unicorn), take it out into a shared package at that point.
