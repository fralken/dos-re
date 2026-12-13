# Open points

What the rebuild does not do yet or has not checked: the list to come back to for later improvements. (Index of the notes: [README.md](README.md).)

Not done yet, planned to complete the work: nothing of the planned list (the menus, the opening, the demo and the victory ceremony are rebuilt); see the points below.

Menus (details in `menu.md`)
- The copy-protection question is **not rebuilt on purpose** (user's decision): the credits go straight to the main menu.
- The File items of the instant replay are rebuilt from the code but not compared with the running game (a file written by the original was not made). Where the original returns after
  Enter is read for Teams and for loading a settings file (back to driving, or the main menu before any session: B316) and for Race (back to driving); for Setup it was not read, and
  the item that the main menu selects after loading a settings file before any session (the rebuild: File) neither. The graphics detail of Setup has no effect.
- The item selected when the main menu opens is read in B226: Practice before any session, Instant Replay after Escape while driving, Resume Driving if bit 1 of `986D`
  (the replay is running) is set; whether the menu can open with that bit set was not seen.
- The demo: at the counter 798 three dark dashes of the effects of the crash differ from a screenshot of the game (579 pixels, not studied); what happens when the demo restarts after 900 frames was not compared.
- The instant replay file was never compared with one written by the original; the ceremony flow and its music are the rebuild's reading (the pictures are compared).
- The nearby cars' sound variables equal the original's in a live race (28 samples, `live_car_sound`), but the user reports a wrong Doppler effect in a race: not found (the rate of the steps is the suspect).
- The credits, the main menu and its submenus are compared with the running game for the drawing only (`live_menu`, `live_opening`); the keys, the flips of the pages and the sequence in the program are not.

Gameplay and physics
- Behaviours of the other cars: all the behaviours seen are rebuilt (`field/special.py`, `field/crash.py`: the pit route, the pit queue, the retired car, the crash, the walls and the contacts of the crashed cars); what is not covered live is listed in `opponents.md` (the follow behaviour, the pit queue, the failure reasons, the incident itself). About 9 % of the calls in a live sample were of crashed cars and were not compared then.
- Contacts and hits were compared with the original only in Unicorn with generated cases and in a few live samples (the game runs too slowly in Spice86 to drive it): no whole live race compared.
- Burst tyre: which tyre and which of the two bits is not known (see the tyre notes).
- Causes never found: the abort of `live5` (starting early was not the only condition), the car that stays still for minutes (lost key release during a pause?).

Graphics
- Replay, Sky view: 54-70 pixels of 47360 differ in the frames the game displayed: two dark dashes (colour 8) on the road that the rebuild does not draw. Excluded: the camera matrix, the colour of the dashes 806F/827B, the polyline 7FFF, the static objects of colour 8, the effects. Next try: stop the game at each call of the line entry 25h of the driver (one breakpoint at a time: more of them make the Spice86 server time out) and read the points.
- The pixel comparison with the game was done on the replay (all views but Sky agree, besides the crowd texture whose base the timer changes while a frame is drawn); the cockpit view was compared with the oracle before the exact lines, polygons and sky disc (97-99 %) and not again.
- Near sprites of the cars (entry 4Ch, routines 1234 and 1333): rebuilt only in part.
- Mirrors: the conditions 8223 and 826E set the byte `A51E` (`PIT_STRETCH`) to FFh for a car on the stretch of the pits (place below 100Eh or from 91AAh), and 8498 then leaves that car out of the mirrors; the rebuilt conditions (`car_sprites.predicate`) do not write it, so the rebuild shows those cars in the mirrors (found by reading the code, not seen in the game; `test_mirror_sprite` keeps the byte at 0).
- The screen message of the pause key of the replay (4F52, 3811) and Ctrl-S (the tape saved to disk) are not rebuilt.
- The end-of-tape wipe is checked against the game byte for byte; the frame that the first row reveals is the one the loop draws after the step that ended the tape (checked in the pages, not in the rebuilt picture).

Sound
- The sound of the replay was listened to by the user (ok) and compared in the data with Unicorn (1000 races) and with Spice86 (the variables that the timer does not move); not compared on the sound chip itself.
- Sound options and menu, and the one-shot effects that are rarer than the ones rebuilt, are not done.

Not checked
- The liveries of the red and the yellow car (`car_choice.LIVERY`): assumed from the blue one (0909h measured in the game).
- A long race to the flag (pit stops, flags, damage, retirements) played from start to end in the app.

Housekeeping: see the end of this file.

## Housekeeping
Done: the sources are in packages by context (`core`, `hardware`, `drivers`, `track`, `physics`, `race`, `field`, `gameplay`, `engine`, `sound`, `render3d`, `replay`, `menus`, `frontends`) and
`scripts/check_layers.py` keeps their dependencies one way; `scripts/test_indy500.sh` runs all the tests; the notes are split by topic; the programs list their keys (key H); the comparison tools
for the replay frames and the end of the tape are in `indy500/live/` (`replay_frames.py`, `replay_wipe.py`); `indy500/README.md` describes the packages; the build output of `bench/rebuild/` is ignored.

To do: the other captures that are still in `work/indy500/` (the objects drawn in a frame, the calls of the driver, the oracle that runs the original scene code in Unicorn) are throw-away scripts of
single investigations; move the ones that are needed again to `indy500/live/`. The `capture` commands of the two new tools were not run again after they moved (Spice86 was not running): the
`state`, `pixels` and `check` commands were.

Layout: the project lives in `projects/indy500/` (package, notes, scripts, its own `CLAUDE.md`); `work/`, `games/` and `tools/` are shared at the root of the repository. The generic pieces that a second
project could reuse (the emulators of the EGA and the OPL2, `core/memory.py`, the reader of the executable in `core/fixed_math.py`, `live/link.py` and `live/sampler.py`, the loading of the original
code in Unicorn in `tests/machine.py`) stay in the package until a second project needs them; then they go to a shared package.

- The ceremony music is the title tune (the user believes so too; not compared with the running game).
