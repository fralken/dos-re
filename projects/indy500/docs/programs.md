# The programs

The driving programs built on the rebuild: the stylised view from above and the full game. (Index of the notes: [README.md](README.md).)

## Driving program with the other cars (`indy500/frontends/topview/view.py` and `car.py`)
`E` starts a race and `L` chooses its length (10, 30, 60 or 200 laps: the yellow flag from 30 laps, damage from 60), with the
32 other cars: each step runs the physics, the laps (312F), the field (8732) and the flags.
The cars are drawn from their records (blue; grey when crashed or retired), the place and the
laps left are shown, and the yellow and last lap flags are announced. A race without a
qualifying puts the player last. Only the cars in the circular list are drawn (the others
are parked, with old values in their records); the map shows them all. User report: it works.
Seen without the window: 2250 steps of a simple driver
(10 laps race) run in about a second, with a crash among the other cars.

## Driving program (`indy500/frontends/topview/view.py` and `car.py`)
Top-down view driving only the rebuilt logic at 15 steps per second; starts from a standing
car recorded in `work/indy500/*.jsonl`. Track edges, grass border and barriers are drawn
from the rebuilt geometry. Car size on screen is an addition, not game logic.
The car settings use the game's keys (`indy500/frontends/topview/setup.py`) and survive a restart; the
panel shows tyre temperatures and wear. The units shown (psi, degrees F, gallons) are the
readings described above. Checked without the window: 30000 random key presses and steps
without an error; 10 s from rest on the straight reach 151 mph with boost 1 and 168 with
boost 9.
Checked without the window: the inverse used for drawing agrees with 2D01 within 2 units of
`along` and 1 of lateral; steering left turns toward the infield; 20000 steps of random
input without a stop of the rebuild (about 3300 steps per second).
User report after driving it: the car handles well and the track looks right (the straights
look narrow seen from above, which is hard to judge from the cockpit). The line drawn at
`along` 0 is not the finish line: in the game it lies past the middle of the main straight,
at the scoring tower.

Sessions (`session.py`, `laps.py`): practice starts in the pit box, qualifying from its
rolling start; lap times, qualifying average and ranking and the pit box are the rebuilt
ones, and the pit board opens on the calls of 3B89. Additions: the plane position at a
start (7B25 not rebuilt; the drawing inverse gives the four positions recorded in `live23`
exactly), the practice start on the straight (O; P is the pause of the game), the result box. `laps_and_pit` runs after
`world_step`: 30B2-312E, between the two in the original, writes only 9586-9590 and 9596
(read in the code). Checked without the window: pit board, fuel change kept over a restart,
panels locked outside the box in qualifying, and a whole qualifying attempt by a simple
automatic driver (average 1:44.49, place 33).
User report after driving the version with sessions: it works.

Lap counting (31BA-32CB, see the laps section above): a lap is counted when
`along` crosses 1B13h = 6931 going forward (previous and current at least 1000), 70% of the
main straight, which agrees with the report; `959C` counts the laps and the crossing time
is interpolated. `drive.py` draws the line there. Next to it,
32D1-32F6: standing with lateral below 75 and `along` 6931-7079 is the pit box
(`9855` = FFh).

## The full game (`indy500/frontends/game/view.py`, `cockpit.py`, `menu_screen.py`)
`python3 -m indy500.frontends.game [SETTINGS_FILE] [--no-sound] [--no-menu] [--won] [--zoom]`: the program starts as the original does, with the credits and the title music, then the demo (a simulated race shown with
the cameras of the replay; Esc ends it) and the main menu. Practice, Qualify and Race start the sessions in the **view from the cockpit** (the 3D scene with the dashboard and the status bar); the key V
toggles to the view from above, I starts the Instant Replay, Esc opens the menus again (the engine sound stops at once), H lists the keys.
- The File menu loads and saves the car settings and the instant replay (`REPLAY`); when the player wins a race the title music starts at the finish and Esc shows the three screens of the victory ceremony before the menu.
- `--no-menu` skips the credits and the menus and starts in the view from above; `--won` pretends that the player has won, two seconds into every session, to see the ceremony; `--zoom` makes the graphic
  screen as large as the window allows, and follows the window when it is resized (without it, 3 times the 320x200 screen; a larger picture takes longer to make, and the game may stutter on a
  slow machine). The picture stays in the middle of the window when it is resized.
- Details of what each part does and how it was compared: [menu.md](menu.md), [replay.md](replay.md), [graphics.md](graphics.md) and [sound.md](sound.md).
