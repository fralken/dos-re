# Interlude: how the checks are made

Every instalment ends with a section called "The checks". This page explains once what stands behind it: which commands are run, what they compare, and how to read what they print. The method is the same
for the track, the physics, the opponents, the sound and the graphics.

## The idea: two oracles
A rebuilt routine is *right* only if it does what the original does. The original is available in two forms, and each answers a different question.

| Oracle | What it is | Answers | Weakness |
|---|---|---|---|
| **Unicorn** | a CPU emulator used as a library: it runs the original machine code of *one routine* on memory we prepare | "does the rebuild give the same result on any input, including strange ones?" | the input is invented: it may be a state the game never reaches |
| **Spice86** | an emulator running the *whole game*, with breakpoints and memory reading | "does the rebuild agree with the game on states that really occur?" | slow, hard to drive precisely, few samples |

Unicorn gives breadth (hundreds of thousands of cases, corners included), Spice86 gives realism (a few hundred true calls). A routine is called `verified` in the notes only with evidence of the kind that fits it,
and the notes say what was *not* covered.

## 1. The differential test in Unicorn
![A random state is given to the original and to the rebuild; their results are compared](checks-loop.svg)

Each test is a Python module in `indy500/tests/` named `test_<topic>.py`. The shape is always the same; take the lateral limits (`test_track_limits.py`) as the example.

1. **Load the original.** The code of the unpacked executable is written into the emulator's memory, the data and stack segments are set up (`tests/machine.py` does this for all tests).
2. **Generate an input.** A random generator with a fixed seed (500) builds a state. Same seed, same sequence: a failure can be repeated. About a third of the states are *arbitrary 16-bit words*, to reach
   situations no sane game would; the rest are *plausible* values near the interesting boundaries (a position a few units from a wall, the point where the lap counter wraps).
3. **Run the original.** The inputs are written to the memory addresses the routine reads; the registers are set; the emulator runs until the routine's exit address, where a hook stops it. Before the run the
   output variables are filled with a marker value (`A5A5`), so that a write that *should not* happen is noticed.
4. **Run the rebuild** on the same state.
5. **Compare.** What is compared depends on the routine: its outputs, or, for the larger ones, the **whole 64 KB data segment** plus the list of events the routine reports. Whatever the original changes, the
   rebuild must change identically, and nothing else.
6. **Faults count too.** If the original divides by zero or overflows a division, the emulator reports an error; the rebuild raises an exception in the same cases. "Fault in both" is a pass; "fault in only one" is a failure.
7. **Cut out what is not part of the test.** Routines that are rebuilt elsewhere, or not at all, are replaced in the emulator by an immediate return (for instance the one that raises sound events, which the test
   records instead). The test is then about this routine and nothing else.

For tests on the *whole step* of the game, random inputs would be mostly nonsense. `tests/generated.py` builds realistic states instead: it starts a session from the game's own files, drives the rebuilt car
for a random number of steps with random keys (hot tyres, used fuel), and hands the memory image to both sides; `tests/scenarios.py` does the same for fields of cars. The states are produced by the
*rebuild*, but this does not matter: the question is only whether the two sides agree on them.

## 2. The commands
Everything is run from `projects/indy500/`. The files of the game must be prepared (see the project's `CLAUDE.md`).

| Command | What it does |
|---|---|
| `uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_track_limits [N]` | one test, `N` cases (each test has its own default: 200,000 here, 100,000 for the wall response) |
| `scripts/test_indy500.sh --quick` | all tests, 20 cases each: enough to see that nothing broke |
| `scripts/test_indy500.sh` | all tests with their full number of cases, four at a time (`JOBS=8` for more) |
| `scripts/test_indy500.sh test_track test_world` | only the named tests |
| `python3 scripts/check_layers.py` | not a comparison: checks that packages import each other only in the allowed direction (the script above runs it first) |

## 3. Reading the output
A passing test prints a count and a summary of the kinds of case it saw:

```
2000 cases identical: {'no hit': 786, 'outer': 547, 'inner': 563, 'fault': 104}
```
The breakdown is not decoration. A test that passed 1,000,000 cases of which 999,990 were "no hit" proves little; the summary shows that every branch of the routine (outer wall, inner wall, fault) was exercised. When a
class does not appear, the generator needs work.

The runner condenses each test to one line and ends with a total, and its exit status is the number of failures:

```
PASS test_track_limits: 20 cases identical: {'no hit': 11, 'outer': 5, 'inner': 4}
PASS test_wall_response: 20 cases: {'identical': 20, 'with damage': 9}
2 passed, 0 failed
```
A failing test stops at the first difference and shows both sides, here with an error planted on purpose:

```
case 2 differs: State(track_angle=23931, along=191, lateral=616, prev_along=24, ...)
 original (10, 40315, 64868, 0)
 rebuilt  (10, 40316, 64868, 0)
```
The reading is immediate: depth and shift agree, the wall angle is off by one. Tests of larger routines list the addresses of the differing bytes (`address: original != rebuild`), which points at the variable.

Cases that could not be compared are **counted and reported, never dropped silently**: "not compared (still in contact after 300,000 instructions)", "79,785 led outside the tables". That is why the table of
checks in each instalment has such notes: they are part of the result.

## 4. Planted errors: does the test see anything?
A test that always passes is worthless. So after a test passes, a deliberate mistake is put into the rebuilt code (a `>` for a `>=`, a constant off by one, a swapped sign) and the test is run again: it must fail.
The output above comes from exactly this: one unit added to the value of a quarter turn.

The count "25 of 31 planted errors detected" in the track instalment is this measure. An error that *survives* is examined: either the test cannot see it (it needs a better generator), or the mistake changes nothing
observable (at that boundary the two comparisons give the same answer), and the note says which. The practice is manual; it is not an automatic script, and the instalments say how many were planted.

## 5. The check in the running game
The second oracle is the game itself, run in Spice86 while a person plays. The programs are in `indy500/live/`, they use only the system `python3` and talk to the emulator through its MCP server (port 8081).

```
python3 -m indy500.live.live_track_limits LOG.jsonl
```
They all follow the loop in `live/sampler.py`:

1. Put breakpoints at the **entry** and at the **exit** of the routine.
2. When the game stops at the entry, read the game's variables (a few blocks of memory); when it stops at the exit, read them again.
3. Give the *entry* image to the rebuilt routine. Its result must agree with the *exit* image in every byte the routine writes (the list `WRITTEN` of the comparison).
4. Other bytes may differ for innocent reasons (the timer interrupt runs in between); they are recorded as "other changes" and not counted as differences.
5. Release the breakpoints and let the game run for a second, so that it stays playable, then repeat.

Two safeguards keep wrong comparisons out. A pair is kept only if entry and exit belong to the **same call**: same stack pointer and a plausible number of cycles in between; otherwise it is `discarded`. And each pair
is written to a log line with the verdict, so a difference can be examined afterwards, offline.

The result is three counters: `identical`, `different`, `discarded`. Typical sentence in the notes: "87 calls identical, one pair discarded". A difference is investigated until it is explained; in the track
instalment, the two differences among 481 samples were attributed to pairs from different calls, and the notes say that this is **not proven**.

Some checks of the pictures follow the same idea with pixels: the screen of the game is read from emulator memory and compared byte by byte with the screen the rebuild draws (see the graphics and replay instalments).

## 6. What the checks do not prove
- Agreement on the cases tried; not on all inputs. Hence the effort to choose awkward ones.
- Unicorn tests do not show that a state ever occurs in play; the live comparisons are few.
- The *names* of variables and routines are our reading, never tested: only behaviour is.
- A routine that is only used by code not yet rebuilt is checked in isolation, not in its context; the tests of the whole step cover this gap.
