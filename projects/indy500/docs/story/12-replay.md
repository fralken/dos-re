# 12. Instant Replay

## The problem
Press a key after a crash and the game shows the last seconds again, from a choice of six cameras: in the car, behind it, a camera by the track, the TV, the sky, the leader. You can pause, go fast forward and back; at the end of the tape a white line rolls down the screen.
A game that stores a video would need megabytes. This one has kilobytes. What does it store?

## The investigation
**It does not store pictures.** The memory of the replay is a separate segment of 64 KB. Its main part, a ring of **300 frames**, holds for each frame only **three words for each of the 33 cars**: where it is along the lap, where it is across the track, in which direction it points: 198 bytes a frame (figure, panel B).
One frame is recorded at every step of the game (the recording is called at the end of the field step, instalment 7), so 300 frames are 20 seconds. The replay is a **re-rendering**: it takes those numbers, puts the cars in the same scene engine of instalment 11, and draws them from a camera that is not the driver's.
That explains why the replay can show the same crash from six points of view for the price of the tape.

**The hits have their own log.** Sparks and debris (instalment 8) are not in the ring, because they are events, not positions. A log of 14-byte entries (when, how much energy, whose colours, where, the other car's velocity) sits in the same segment; when the replay passes the frame of a hit,
it *makes the effect again* through the same routine that made it the first time. The two ends of the log are kept in step with the ring: an entry whose frame is about to be overwritten is cancelled (`log_effect`, `record_frame`).

**A detail that decides exactness: the sort.** To draw the cars, the replay needs them in order along the lap. It sorts the entries with a quicksort, and the **order of cars with equal places is whatever that algorithm gives**. A different sort would draw the same cars, mostly in the same order, but could differ on ties, and a pixel comparison would notice.
The rebuild reproduces the original algorithm (`replay.cars.sort`).

## The algorithm
![The tape and what a frame holds](12-tape.svg)

### Recording
At every step `record_frame` copies from each car record three words (place along, lateral place, direction) into the ring at the write position, advances it, wraps it at the end, counts the frames up to 300, and cleans the log of effects whose frame is about to be lost. In a race there is also a small list of **cars the camera follows** (the crash view), counted down each frame; if it runs out, the camera follows the leader.

### The step of the replay
Each frame of the replay (`step` in `replay/play.py`) does, in the order of the original: the end of the tape, the keys, the movement of the tape, the cars, the camera, the effects and the sound. The tape movement (`move`) is a small state machine on a state word with bits for **pause**, **fast** and **backward**: forward moves one frame, fast four,
paused none, backward goes back. When the head reaches the newest frame it jumps to the oldest (unless the tape is held) and starts again. A pointer into the log of hits follows the head: going fast forward **passes over** the entries of the frames it skips (`skip_logged`), going backward **takes entries back** (`rewind_logged`), so the sparks you see belong to the frames you see.

### The cars
For each frame, the replay builds an entry per car (`replay.cars.start`, `build`): its place on the tape, its record, its three words. It sorts them along the lap, links them in that order, finds the car that the camera passes (`nearest`) and makes the list of cars near enough to draw (`visible`): the same list format the live scene uses, so one scene engine serves both.

### The six cameras
Each camera is a small **program** (`replay/camera.py`: `in_car`, `behind`, `track_view`, `tv`, `sky`, `leader`) that sets three things: a **target** (a place on the lap, a lateral place, a direction), and three **flags**: look at the car, follow the slope of the road, look up at it from a height.
One routine (`finish`) turns them into the camera record: position (through the plane conversion of instalment 3), height, heading, pitch and roll, and the direction of the road. The cameras by the track use a table of fixed places by part of the lap: the camera stays where it is while the car passes, then jumps to the next one,
and the table has special places near the finish line. The rate at which the picture "moves" is computed for the sound and the wheel variables.

### The screen and the end of the tape
The header (`replay/screen.py`) is text of the status bar: CAMERA, REPLAY, VIEW and the six names, the current one in white. The band of the TV view is a picture copied once at the start. At the end of the tape the main loop draws the next frame into the hidden page and then brings it in with the **rolling white line** of instalment 10 (`wipe_line`), two scan lines a frame, about 60 frames.

### The sound
The replay also plays sound (`sound/replay_sound.update`): the **speed** of each car, needed for the engine pitch, is not in the tape: it is the difference between the places of two consecutive frames. The camera's own car and the first moving cars ahead and behind each take a sound slot, like in instalment 9.

## The checks
See the [interlude](checks.md).

| Part | Unicorn | In the running game |
|---|---|---|
| Recording | the test of the ring and the log | — |
| Cameras | 2,000 random cases, identical | the camera block, the camera record and the pointers of the tape identical in the frames of every view |
| Cars (sort, list) | 80 whole races, identical | the entries and the list of cars to draw identical |
| Tape movement, end of tape, speed | 1,500 random cases | |
| Keys | 1,000 cases, identical except P and Ctrl-S | not compared |
| Sound | 1,000 whole races, identical in the data segment | writes to the chip checked without the player; the sound itself was listened to by the user |
| Pixels | | In Car, Behind, Track, TV and Leader frames agree to 0-3 pixels; the crowd differs (the timer moves it while drawing) |
| End of tape | 300 cases of the line | 0 of 32,000 bytes differ |

**Differences found and kept.** When the original runs the step twice before drawing, which it does now and then, the first word of the camera block is 2 and the rebuild gives 1: it is not used by the scene, and it is noted rather than hidden.
**Not matching yet**: the Sky view differs by 515 to 2,952 pixels per frame, two dark dashes on the road. The sound of the replay was compared in the data and listened to, not compared on the chip. The message that **P** shows on screen and Ctrl-S are not rebuilt, and the keys and the sound were not part of the live comparison.

## Take-aways
1. **Store the cause, not the effect.** 198 bytes a frame are enough because the scene engine already knows how to draw cars from their positions; the replay is the simulation's output replayed through its renderer.
2. **Exact means exact in the ties.** Equal places make the order depend on the sort algorithm; to be identical, the algorithm has to be identical.
3. **Reuse is the test.** The replay passed through the camera, scene, effects and sound code of the rest of the game, so every comparison of the replay also checked them.

**In the code:** `indy500/gameplay/recording.py` (`record_frame`, `log_effect`), `indy500/replay/` (`play.py`, `camera.py`, `cars.py`, `screen.py`, `draw.py`). **In the notes:** [replay.md](../replay.md).
