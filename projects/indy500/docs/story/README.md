# Rebuilding a 1989 racing simulator: the story in instalments

How the game logic of *Indianapolis 500: The Simulation* was recovered from its DOS executable, and how its algorithms work. For a reader who can program but knows neither x86 assembly nor DOS.
The [notes](../notes.md) say what is known; these instalments say how it was found and why it works.

| # | Instalment | Status |
|---|---|---|
| 1 | [The method and the tools](01-method.md) | to review |
| 2 | [Reading a 1989 program](02-reading.md) | to review |
| — | [Interlude: how the checks are made](checks.md) | to review |
| 3 | [The track](03-track.md) | pilot, to review |
| 4 | [The physics model I: controls, engine, air, slope](04-physics-1.md) | to review |
| 5 | [The physics model II: wheels, tyres, walls, one whole step](05-physics-2.md) | to review |
| 6 | [The race: settings, laps, pits, rules](06-race.md) | to review |
| 7 | [The opponents](07-opponents.md) | to review |
| 8 | [Contacts and crashes](08-crashes.md) | to review |
| 9 | [Sound](09-sound.md) | to review |
| 10 | [Graphics I: the EGA](10-ega.md) | to review |
| 11 | [Graphics II: the 3D scene and the cockpit](11-cockpit.md) | to review |
| 12 | [Instant Replay](12-replay.md) | to review |
| 13 | Epilogue: architecture, open points, lessons | to write |

Words used in all of them: [glossary.md](glossary.md).

## Writing rules
- 1,000 to 1,500 words. One idea per paragraph; details that only serve the reconstruction stay in the notes, with a link.
- Fixed shape: **The problem** (what one sees in the game), **The investigation** (starting point, wrong turns, how it was found), **The algorithm** (a diagram, few formulas, at most 20 lines of
  pseudocode), **The checks** (what was tested and what was not), **Take-aways** (three points, and where to look in the code).
- Every number comes from the code, a test or a note. An inference is called an inference. A step of the investigation that was not written down is not reconstructed from imagination.
- A routine is named by its **Python function**, never by its offset: the reader has no listing. The docstring of the function gives the offset.
- Figures are drawn for the story (SVG, checked by looking at them). No screenshots, sprites, table contents or listings of the game.
