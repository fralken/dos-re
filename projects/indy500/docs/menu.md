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

## The command line and the keys (the command card, p. 1 and 13; read in the user's copy)
- Arguments (any order, separated by spaces): graphics `/C` CGA, `/C1` CGA composite palette 1, `/C2` palette 2, `/E` EGA, `/M` MCGA, `/T` Tandy, `/V` VGA; sound `/A` "the Sound Blaster driver" (an OPL2 FM chip: this is the driver rebuilt in `drivers/adlib.py`), `/R` the Roland driver, `/P` the internal PC speaker, `/S` starts with the sound off. The game detects the graphics mode by itself; it detects the sound driver only for Tandy, so without an argument the sound is the PC speaker. The entry code of the program (0700-07D4) reads these letters from the command tail.
- Start: title screen, Space goes to the demo (not on machines with less than 430 KB free), Esc leaves it; then the picture of a winning car and the question, then the main menu. In the menus Space or the Down key move the highlight down, Backspace or Up move it up, Enter selects, Esc goes back to the main menu.
- Main menu: Resume Driving, Instant Replay, Practice, Qualify, Race, Teams (March/Cosworth, Lola/Buick, Penske/Chevrolet), File (load/save the three car settings and an instant replay), Setup (sound on / engine off / sound off; graphics detail auto, low, medium, high), Quit (asks Y).

## The credits (read in the code, the running game seen at the title screen; `hypothesized`)
- The credit screens are a small script. `DS:038C` is the delay of a screen in timer ticks (F0h = 240), `038E` the deadline, `0390` the script pointer and `0392` a flag. The script is the list of words at `0393`: a first record `03C1` (blank), `03C1`, `03C2` (the screen "PRESENTED BY THE INDIANAPOLIS MOTOR SPEEDWAY AND ELECTRONIC ARTS"), `0468`, `050A`, `05AC`, `05EF`, `0632`, `0675`, `06B8`, `06FB` (the credits, the last one "PLEASE WAIT."), then 0.
- The routine at 0A39 (called from the loop at 0B87 until the script is at its end or the flag is set) does one step: a key in the BIOS keyboard buffer sets the pointer to the end of the script; otherwise, when the tick counter `9865` reaches the deadline, it takes the next record, prints it (0B56 with the string printer 5FDE), sets the deadline to now plus `038C`, and flips the page (driver entries 16h, 10h, 6Ah).
- The records are text: 0Dh ends a line, `01 col row` moves the cursor, `02 colour` sets the colour, 00 ends. Printed by driver entries 31h (a character), 2Bh (the cursor), 1Fh (the colour); `600A` is the same through entry 67h (another page).
- Not yet read: where the logo picture and its palette are drawn (before the loop), what the demo does after Space, and the end of the credits (0AB5-0B22: it waits for a key and Enter).
