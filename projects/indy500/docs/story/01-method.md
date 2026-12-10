# 1. The method and the tools

## The problem
*Indianapolis 500: The Simulation* is a 1989 racing game: a single executable and two data files, no source, no documentation of how it works inside. The question of this project: **can the logic of the game (the physics of the car, the track, the opponents, the rules, the sound, the pictures) be rebuilt in a readable language, and can every claim about it be checked against the original?**
The aim is to understand, not to copy: the rebuilt code is written from scratch, names its variables by what they do, and **never contains the game's files, tables or pictures**. The game's own files are read at run time from the user's copy.

## The investigation
### The tools
Four tools do the work; each answers a different question.

| Tool | Question | How it is used |
|---|---|---|
| **Ghidra** | What does this code look like? | static analysis: a disassembly and a decompiler, with names and comments, driven by the assistant through a server (MCP) |
| **Spice86** | What does the program do when it runs? | an emulator of a 1980s PC, with a server: run the game, stop at an address, read memory and registers, record which instructions ran |
| **Unicorn** | Does my routine do what the original does? | a CPU emulator used as a library: run *one* original routine on memory that we prepare, and the rebuilt routine on the same memory, and compare everything |
| **deark** | What is inside this file? | unpacks the compression of the executable |

The work was done by a person together with an AI assistant (Claude Code), which drives Ghidra and Spice86 through their servers, reads and writes code, and runs the tests. The rules that keep it honest are written down for the assistant too: *decompiler output is a hypothesis*; a routine is `verified` only after a **test that was actually run**; every report says what was and what was not tested.

### First look from outside
The executable is 159,511 bytes and **packed** (EXEPACK, a compression that unpacks itself at start). `deark` unpacks it to 197,008 bytes; the notes keep the first bytes of the hashes of both, so that anyone who prepares the files can tell they have the same ones.
Ghidra finds 287 functions, and only 4 of them begin with the usual preamble of a compiled C function: the game is **mostly written in assembly** (an inference, and a good warning: no C calling conventions, check the registers).
The code occupies the first part of the image; the second part holds the graphics driver and more code; then data and stack.

### Which code does what? Compare sessions
Where is the physics? There is no symbol, no string, no name. The first useful tool was **sessions**: play the game in Spice86 with the recording of executed instructions on, and compare. Seven sessions were made (a menu, solo driving without contacts, solo driving with a contact, a crash, two races, a qualifying). The set of instructions that run in *every* session is 14,327; in *at least one*, 20,311.
**The code that runs when you do X, and not when you don't, is the code that does X.** The instructions seen in the two sessions with a contact and in none of the five others were 47, and 22 of those were in one routine: a segment-intersection test, the first foothold: in the code, that test is called by the walk over the track boundaries, which calls the response to a wall when it hits (instalments 3 and 5).
It was also a lesson in caution: some other candidates of that comparison turned out *not* to be specific to contacts, since they ran in a session with no contact either; instalment 8 explains what those routines do.

### Then, one routine at a time
After the first foothold, the same cycle repeats for every routine. Reading it, writing it as a Python function on an image of the game's data segment, writing the original offset in its docstring, comparing it in Unicorn with thousands of generated states, comparing it in Spice86 with the running game, noting the result. The [interlude](checks.md) explains how the comparison works and how to read its output.

![The rebuild by day of work](01-days.svg)

The history of the repository shows the order in which things were done, in six days of work (not necessarily consecutive days). The physics came first, then the race, the other cars, the sound, the pictures, the 3D scene and the replay; the last commits put the code in layers.

## The algorithm
There is no algorithm in this instalment, but there is a *method*, in eight points (the full version is in the README of the repository):

1. **Identify the program** (hashes); unpack it if needed.
2. **Look from outside**: layout, strings, files, how it starts.
3. **Watch it run** in the emulator and compare sessions.
4. **Choose a routine and rebuild it** as a function on the data segment; no C conventions.
5. **Check it two ways**: in Unicorn, with generated states and planted errors (the proof); in Spice86, in the running game (the confirmation).
6. **Write down what you know**, with a status for each routine, and what you do not.
7. **Keep the code in layers**, with a script that enforces the direction of the dependencies.
8. **One commit per coherent group**; never commit the program's files or anything derived from them.

Two choices of design are worth saying now. First, **a rebuilt routine works on an image of the game's own data segment** (a 64 KB array with word access), and keeps the original's variable addresses as named constants. That is not elegant, but it makes the strongest test possible: after running the original and the rebuild on the same memory, **the whole segment can be compared**.
Second, **layers**: the logic knows nothing of the screen; the hardware emulators know nothing of the game; the programs sit on top of both. This is why the same logic runs in a window, in a test and in the replay.

## The checks
The method is checked by its own results, which the other instalments report: the same table in each, with what the tests proved and, **in the same breath**, what they did not.
What the method cannot do is also known: the game runs slowly in the emulator and cannot be driven precisely, so situations that need exact timing are generated in Unicorn instead; some behaviours were never seen (a long race to the flag, a whole contact checked live); the **names** are always interpretations, because only the behaviour can be compared.
The list of what is open is kept in the notes (`open-points.md`).

## Take-aways
1. **Use different instruments for different questions.** Static reading, running, and comparing are three tools; none replaces the others.
2. **Differences between sessions find the code.** One does not search for a function: one makes the program do something, and then does not.
3. **Say what is a hypothesis.** The notes use three words, `unknown`, `hypothesized`, `verified`, and `verified` has a precise meaning.

**In the code:** `scripts/` (start and stop the servers, compare sessions), `indy500/tests/` and `indy500/live/` (the two kinds of comparison), `indy500/core/memory.py` (`Memory`, the image of the data segment). **In the notes:** [overview.md](../overview.md); [README of the repository](../../../../README.md) for the setup of the tools.
