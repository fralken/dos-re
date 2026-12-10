# Menus and the opening sequence

Work in progress. Status of everything here: `hypothesized` (read in the code; nothing rebuilt or compared yet). (Index of the notes: [notes.md](notes.md).)

## Scope decisions (user, 2026-12-11)
- In scope: the opening sequence (credits with the logo and the title music, then the demo with the TV view) and the main menu.
- The copy-protection question is **not rebuilt** on purpose (in this copy Enter is enough): the rebuild goes from the opening sequence straight to the main menu. That jump is a choice of the rebuild and cannot be compared with the game.

## Where the menu code is
Instructions executed only in the `menu` session (compared with the six other sessions): 826 instructions in 19 blocks, about 2,600 bytes: in the main code segment 102A-1046, 379E-3809, B287-B29F, B323-B338, B7B5-B99D, BE26-BE94, C0ED-C1ED, C360-C368, C631-C63B; and in a second code segment, `0E5C`, 35AE-3F9F (about 1,600 bytes, biggest block 3BCC-3E91). What that second segment is has not been looked at yet.
The demo's 3D code does not appear in this list, so it also runs in the other sessions (the TV view of the replay).

## The menu engine (code segment 0000, read, not run)
- A menu is described by words in the data segment: `3206` title string, `320C`/`320E` left column and top row (text cells), `3210`/`3212` right column and bottom row, `3204` number of items, `3208` table of item strings, `320A` table of item attribute bytes (8 = a gap that the selection skips), `3202` the selected item (FFFFh = cancelled).
- `B355` draws the frame: sets the text cursor (driver entry 2Bh), clears the box with spaces (31h), sets the colour (1Fh), draws the border as lines (22h, 25h) and prints the title (5FDE prints a string).
- `B475` prints the items (the selected one in colour 0Fh) and flips the page; `B4CB` is the input loop: it reads the key table of the interrupt handler (`cs:4C89 + scan code`, bit 7 = a press) and moves the selection (down and up wrap and skip the gaps), Enter or Esc ends it.
- The menus are functions that load these words and call the three routines: the main one (items RESUME DRIVING, INSTANT REPLAY, PRACTICE, QUALIFY, RACE, TEAMS, FILE, SETUP, QUIT, from the frames of the `menu` session), the one at B859 (3 items), the one at B8BE (7 items: the garage settings with an attribute byte each), the one at B6FF (4 items: the length of the race, with laps 0Bh, 1Fh, 3Dh, C9h and the pit-stop setting 0 / 1 / 3).
