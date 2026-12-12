# 14. Epilogue: architecture, open points, lessons

## The problem
After thirteen instalments the question is: what exists now, how much of it can be trusted, and what would one do differently? An honest answer needs three things: a map of the code, a list of what is not done, and the lessons that apply beyond this game.

## The investigation
**What was built.** A set of Python packages that reproduce the logic of the game, a software model of the two chips it drives (video and sound), and two programs on top of them: a stylised view from above, and the full game with the view from the cockpit and the Instant Replay.
At the time of writing the rebuilt logic is about 14,000 lines of Python in 14 packages (the programs included); the comparisons with the original are about 7,300 lines in 69 test programs, plus about 2,400 lines of live comparisons for the live comparisons. Everything reads the user's own copy of the game; nothing of it is in the repository.

**What was built last:** the opening (credits and title music), the demo, the menus with their files, and the victory ceremony (instalment 13). With them the full game program starts as the original does and drives from the cockpit. Nothing of the planned list is left.

## The algorithm
### The architecture
![The layers of the code](14-layers.svg)

The shape came late (the last commits of the history put the code in layers). Three of its properties matter:
- the **logic knows nothing of the screen**, so the same step runs in a window, in a test and in the replay (instalments 4 to 8, and the demo of 13 runs the same step);
- the **hardware models know nothing of the game** (`Ega`, `OPL2`), so they could be checked on their own (instalments 9 and 10);
- the **tests import the code, never the other way round**, and a script that the tests run first rejects imports in the wrong direction.

### The surprises
Looking back, a few findings were not what a reader would first guess. Each has its instalment:
- **110 is one gravity**, and the physics was written in real units and then scaled to integers (4);
- **the pedals ramp by a fixed amount per step, and the engine has no clutch or flywheel**: its speed is tied to the wheels (4);
- **the opponents have no physics**, and **the player exists twice**, once as a car and once as a record (7, 8);
- **the replay stores 198 bytes a frame**, not pictures (12);
- **the turning tyres are a palette trick** (10);
- **a world made of data**: the track is a tree of lists drawn by small routines (11);
- **a bug that the original has and the rebuild keeps**: the lost carry, the tank that empties early, the 8000h absolute value (2, 4, 5).

## The checks
The table summarises *how much* each area was verified. The detail, and the limits, are in each instalment.

| Area | Instalment | Compared with the original |
|---|---|---|
| Track, walls | 3 | over a million generated inputs in Unicorn; hundreds of passes in the running game |
| The car's physics | 4, 5 | each block 30,000 to 200,000 states; the whole step 53,240 steps; hundreds of live steps |
| Race, laps, settings | 6 | Unicorn: from thousands to hundreds of thousands of cases; the rules of the race **only** in Unicorn |
| The other cars | 7 | Unicorn and live (thousands of calls), with unexplained cases noted |
| Contacts, crashes | 8 | **only** Unicorn and generated cases; a few live samples of the field |
| Sound | 9 | the driver by its writes to the chip; the chip by ear |
| EGA driver | 10 | planes compared in Unicorn; some exhaustive checks |
| 3D scene, cockpit | 11 | the picture pixel by pixel: 0 to a few pixels apart in the frames compared (the crowd and the Sky view aside) |
| Instant Replay | 12 | Unicorn and live; the Sky view still differs |
| Menus, demo, ceremony | 13 | the drawing of the menus and credits and the pictures of the ceremony pixel for pixel; the demo's tape frame by frame; the flow and the music not compared |

The common property of the checks is that they compare *everything* (the whole data segment, the four planes, the writes to the chip), so an error that the author did not think of is still found. A second property is that each check was **tried against a planted error** before it was believed.

### What is open
The list is kept in `open-points.md`, from where the main points come:
- the **Sky view** of the replay: two dashes on the road, 54 to 70 pixels of 47,360;
- **contacts**: compared in the running game only in a few samples; no whole race;
- the **near sprites** of cars, partly rebuilt; the **mirrors** with cars behind never compared with a frame;
- **sound**: the rarer one-shot effects and the options of the sound menu; the chip checked by ear only;
- the **burst tyre** (which tyre, which bit), and **causes never found** of two live anomalies (an abort and a car that stayed still);
- **not played end to end**: a long race with pit stops, flags, damage and retirements;
- **menus, demo, ceremony**: the flow (what each key does, when the music starts) is the rebuild's reading; the replay file was never compared with one the original wrote; three dark dashes in the demo's crash;
- **assumed**: the liveries of the red and yellow car are copied from the blue one's measurement.
The names of variables and routines are interpretations everywhere.

## Take-aways
1. **Make the original the oracle.** Everything in this project that is trusted is trusted because it was compared with the original code, not because it was read well.
2. **Compare everything, and test the test.** Whole memory instead of the result one expects; a planted error to prove that the check can fail.
3. **Keep the list of what you do not know.** The most useful page of the documentation is the one that says what has not been checked: it tells a new reader where to work, and an old one where not to trust.

If you want to run it: the README of the repository sets up the tools, the `CLAUDE.md` of the project says how to prepare your own copy of the game, and `indy500/README.md` lists the packages and the commands.

**In the code:** `scripts/check_layers.py` (the dependencies), `scripts/test_indy500.sh` (all the comparisons), `indy500/README.md` (the packages). **In the notes:** [open-points.md](../open-points.md), [README.md](../README.md).
