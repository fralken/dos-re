# 13. The opening, the menus and the ceremony

## The problem
Everything so far was about the race. But a game does not start in a race: it shows credits, plays a tune, runs a demo, waits at a menu, lets you load a file, and when you win it shows a ceremony.
These parts look like decoration. They were the last to be rebuilt, and they held three surprises: the demo is not a video, the menu is a tiny engine, and the "end of the race" is not a screen of the game but a flag that waits for a key.

## The investigation
**The method changes: look at the whole program, not at a routine.** For the physics one picks a routine and compares it. For the menus there is no routine to start from, so the first step was to run the game in several kinds of sessions (a race, a replay, the menu...) and
keep the instructions that run **only** in the menu session: 826 instructions in 19 blocks, about 2,600 bytes. That is the whole menu code, found by subtraction.

**The credits are a script.** A screen of credits is a record of text with a position and a colour; a list of records, a delay in timer ticks and a deadline make the whole sequence. Any key jumps to the end of the list (`menus.opening.step`).
The logo is four bands of a picture painted by the same driver entry that paints the other pictures, with 4-bit pixels (`drivers.gfx.picture.draw_picture`). The checks compared the four planes of both pages after every record: identical.

**The menu is an engine.** A menu is not code but *words in the data segment*: where its box is, how many items, which strings, which items are dim. Three routines (`menus.menu`: `draw_frame`, `draw_items`, and the loop of the keys) serve all of them; the menus themselves are only tables
(`menus.screens`). So the rebuild has one engine and a list of descriptions, and what each Enter does is the program's business (`frontends.game.menu_screen`).
A trap here: reading the video memory of the running game *disturbs* it, because the key loop copies one page over the other through the latches of the chip all the time. The comparisons were made to read when the game is quiet and to take screenshots when they were enough.

**The demo is a race that is being run.** One would guess a recorded tape. It is not: the replay flag is on in the data from the start, the session is a race, the 33 cars exist, and the game *simulates* a race while showing it with the cameras of the replay.
Six sections of 150 frames each show the TV, the sky, the track, the view behind, the view from the car and the TV again; in the last section the player's car is told to crash. After 900 frames the race starts again.
The cars are driven by the same field step as in a real race (instalment 7), seeded by the tick counter at the start: the same seed gives the same demo, so it can be **compared frame by frame**.
That is what made it checkable: starting the game, reading its tape while it played, and finding the seed by trying the values around the tick counter. Three runs agree on every frame compared (`engine.demo`, `replay.demo`).

**The ceremony hangs on a flag.** The rule that the player wins is in the race director (instalment 6); what the director does is set a bit in a variable. The menu loop looks at that bit: if it is set, it shows three screens of two pictures each,
repainted with the colours of the car the player drove (two colours of the picture are replaced), each waiting for a key, then goes to the menu. The pictures were compared with the original entry in Unicorn for the three cars and with screenshots of the running game: identical (`Cockpit.render_ceremony`).
The surprise was in what **does not** exist: nothing in the code takes the game from the finish line to the menu by itself. The way is a key (Esc). Videos of the game, the user noticed, show the title tune starting *at the finish*, and indeed the effect that the director plays for a winner switches the music.

## The algorithm
![From the start to the menu](13-flow.svg)

### The opening
`start` and `step` run the credits on a clock of 60 ticks a second; a key or the end of the script goes on. If the credits end by themselves the demo begins, with the music going; Esc ends the demo; the main menu is then drawn over a black screen with the palette of the menus (found by looking at it: a wrong palette looked fine on its own).

### The demo
`Demo.step` is the step of a race with the player's car driven by a fixed rule and the crash planted in the last section; `replay.demo.frame` records the frame on the tape of the replay and draws it with the camera of the section.
Effects are logged and played as in a replay, so the sparks of the crash appear. Two mistakes found by the user in a window are instructive: the player's car was drawn in the wrong colour (its livery word in the record is the blue car's), and
the dashboard kept the TV band of the demo when the player went on to drive (the video model must forget what it had drawn).

### The files of the File menu
Loading or saving the settings of a car, or an instant replay, is a file in a fixed format. The replay file is the tape itself: the ring of 300 frames, the entries of the cars, a few words, the log of the effects. The file stores **addresses** that are valid only in the game's own segment,
so the loader relocates them (`replay.file.load`, `save`). A bad file must be refused without damage: too short, the tape starts again (`forget`).

### The sound at the changes of scene
Each screen decides who has the sound: the car engine, the title music, nothing. The program has a single audio output with a *source*; passing it from one source to another (`AudioOutput.take`, `use_car`) had to key the old notes off and start the new source from its own first write.
Before that was done the music stuttered after the engine, and the engine went on fading after Esc. The rule is the original's: leaving a session calls the routine that stops the engine at once (`SoundLayer.stop_car_sounds`) and driving again starts it.

## The checks
See the [interlude](checks.md).

| Part | Unicorn | In the running game |
|---|---|---|
| Credits, logo | | the four planes of both pages after each of the first records: identical |
| Menu engine, main menu, submenus | | drawn as the game draws them (planes and screenshots); the keys and the flow of the program are not compared |
| Pictures of the ceremony | the original entry, three cars, both pages: identical | screenshots: identical in the picture and in the band (colours at most 1 apart) |
| The demo | | the tape: 271, 299 and 295 frames of three runs identical; the log of the hits identical |
| The file of the replay | a file saved by the rebuild loads back; the game's own file loads and is written back byte for byte | never compared with a file written by the original |
| The music at the finish, the order of the screens | | the user's reading of videos and tries; not compared |

**Not matching yet.** In the demo, three dark dashes of the crash differ from a screenshot of the game (579 pixels): not studied. What happens after the demo restarts at 900 frames was not compared. The copy-protection question that the original asks before the menu is **not rebuilt**, on purpose: the program goes from the credits straight to the menu.
Every "flow" claim here (which key does what, when a sound starts) is the reading of the code and of what the user saw, and is called so in the notes.

## Take-aways
1. **Find code by subtraction.** When there is no routine to start from, run the program in different situations and keep what runs only in one of them.
2. **Data can be the program.** The credits, the menus and the demo's schedule are tables read by a small engine; rebuilding the engine once and the tables as data was shorter than rebuilding each screen.
3. **Make a nondeterministic part deterministic by finding its seed.** The demo looks random; its seed is a counter you can read, and with it a whole simulation could be compared frame by frame.

**In the code:** `indy500/menus/` (`opening`, `menu`, `screens`), `indy500/engine/demo.py`, `indy500/replay/demo.py` and `file.py`, `indy500/frontends/game/menu_screen.py`, `Cockpit.render_ceremony`. **In the notes:** [menu.md](../menu.md), [open-points.md](../open-points.md).
