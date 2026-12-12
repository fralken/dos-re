# Rebuilding a 1989 racing simulator: the story in instalments

How the game logic of *Indianapolis 500: The Simulation* was recovered from its DOS executable, and how its algorithms work. For a reader who can program but knows neither x86 assembly nor DOS.
The [documentation](../README.md) says what is known (its index lists the topic files); these instalments say how it was found and why it works.

| # | Instalment | Status |
|---|---|---|
| 1 | [The method and the tools](01-method.md) | done |
| 2 | [Reading a 1989 program](02-reading.md) | done |
| — | [Interlude: how the checks are made](checks.md) | done |
| 3 | [The track](03-track.md) | done |
| 4 | [The physics model I: controls, engine, air, slope](04-physics-1.md) | done |
| 5 | [The physics model II: wheels, tyres, walls, one whole step](05-physics-2.md) | done |
| 6 | [The race: settings, laps, pits, rules](06-race.md) | done |
| 7 | [The opponents](07-opponents.md) | done |
| 8 | [Contacts and crashes](08-crashes.md) | done |
| 9 | [Sound](09-sound.md) | done |
| 10 | [Graphics I: the EGA](10-ega.md) | done |
| 11 | [Graphics II: the 3D scene and the cockpit](11-cockpit.md) | done |
| 12 | [Instant Replay](12-replay.md) | done |
| 13 | [The opening, the menus and the ceremony](13-menus.md) | done |
| 14 | [Epilogue: architecture, open points, lessons](14-epilogue.md) | done |

Words used in all of them: [glossary.md](glossary.md).

## Writing rules
- 1,000 to 1,500 words. One idea per paragraph; details that only serve the reconstruction stay in the notes, with a link.
- Fixed shape: **The problem** (what one sees in the game), **The investigation** (starting point, wrong turns, how it was found), **The algorithm** (a diagram, few formulas, at most 20 lines of
  pseudocode), **The checks** (what was tested and what was not), **Take-aways** (three points, and where to look in the code).
- Every number comes from the code, a test or a note. An inference is called an inference. A step of the investigation that was not written down is not reconstructed from imagination.
- A routine is named by its **Python function**, never by its offset: the reader has no listing. The docstring of the function gives the offset.
- Figures are drawn for the story (SVG, checked by looking at them). No screenshots, sprites, table contents or listings of the game.
