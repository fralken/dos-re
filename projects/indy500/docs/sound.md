# Sound

The sound devices and the launch options, and the sound system of the game (the driver of the AdLib card, the layer over it, the engine sounds). (Index of the notes: [README.md](README.md).)

## Sound devices and the launch options (read in the code, status `hypothesized`)
- The command line is read at 0741-07D3 (the PSP at 80h); each letter after `/` (any case)
  sets a bit of the word `0270`: V, E, C (with 1 or 2), T, M = video adapters (VGA, EGA, CGA,
  Tandy, MCGA; bits 1, 2, 4 + 400h/800h, 8, 10h), and for the sound A = 20h, P = 40h, R = 80h,
  S = 200h. The rest of a word is ignored: `/ad` is just `A`. RUNME.BAT runs `indy.exe /ad`.
- 095D detects a Tandy (BIOS signature) and, if no sound letter was given, sets bit 100h.
- C1ED (sound start, called at 08AA) chooses the driver from the bits: R -> item 1, A -> item
  2, none of 20h/80h/100h with the others clear or P -> item 3, Tandy -> item 4. The item is
  read from INDY.1 (a table of 34 offsets, items 1 to 4 of 2209, 2693, 1163 and 2498 bytes,
  compressed; the first 4 bytes are the size when unpacked) into the segment 2FC7h (relative
  to the load segment) by the loader in the first segment (0139h opens an item, 0192h reads
  it, 01A8h allocates). The music data (item 0, 6688 bytes) goes to a second segment
  (`A820`). A table of twelve far pointers at `3950` (3 bytes apart) holds the entry points
  of the driver; `call far [3978]` starts it.
- Driver contents (ports seen in the packed items and in the unpacked AdLib driver in a
  session memory dump): item 1 the MPU-401 (330h, 331h: Roland), item 2 the AdLib (388h; the
  Sound Blaster plays it too, its FM chip being the same), item 3 the PC speaker (timer
  42h, 43h and 61h), item 4 the Tandy (C0h). No digitised sound was found. S (200h) adds 2
  to `A886` and 1 to `A887` and its use is not known. CTVDSK.DRV in the folder (Creative
  Voice driver, 1992) is not named in the executable and belongs to the later files.
- The archives (`indy500/core/archive.py`, `indy500/tests/test_archive.py`): a table of 32-bit
  offsets (INDY.1: 33 items, INDY.2: 160, the last offset being the file size) and, for
  each item, its unpacked size (32 bits) and a stream of the LZSS method: a ring of 4096
  bytes filled with spaces and written from 4078, flags bytes read from the lowest bit, a set
  bit a literal, a clear bit two bytes (position low byte, then position high 4 bits and length
  less 3), lengths 3 to 18 (loader 0000-01C3, unpacking CBB3-CDEF). All 193 items unpack to
  their size and use their packed bytes exactly; the AdLib driver (INDY.1 item 2, 3648 bytes)
  equals the copy in the memory of a session except 111 bytes in data areas (variables).

## The sound system (read in the code, status `hypothesized`)
- Two layers. The game's own layer is in C1ED-C640: the handler of the timer interrupt calls
  `C3A3` (from 116B and 11D4), which calls the routine whose address is in `A822`: `C2E6`
  (nothing), `C3B4` (the music: tick of the sequencer of the driver) or `C3B9` (the sound of
  the cars: it smooths the sound variables `A864`-`A880` and calls the driver). The driver
  is in the segment of its own loaded by C1ED (see the sound devices above). The twelve
  jumps at its start are called as far calls through the table `3950`: 0 tick of the
  sequencer, 1 start the music (CX = segment of the music, item 0 of INDY.1), 2 stop it,
  3 prepare the effects (called by C5A7), 5 update the engine sounds (from C472 with DI, SI, BP,
  BL, BH, DL, DH and AX read from `A864`-`A880`), 6-9 one-shot effects (DL = the strength, taken
  and cleared from `A882`, `A883`, `A884`, `A885`: `A882` is the crash level), 10 nothing and 11
  reset of the chip.
- The AdLib driver (3648 bytes, item 2 of INDY.1) is a sequencer of the 9 FM channels of the
  OPL2 (the ports 388h and 389h, with the delay loops that the chip needs) and a few effects
  made with 4 of the channels. It was run in Unicorn (`indy500/tests/adlib_oracle.py`): the
  reset writes 181 registers, the start of the music 165, 1200 ticks of the title music 3429, an
  update of the engine sounds 12 (the frequencies A0-A3 and B0-B3 of four channels and the
  levels 43h and 44h), a one-shot effect 3.
- Rebuilt in `indy500/drivers/adlib.py` (the driver keeps its tables and variables in its own code
  segment, so the rebuild works on a copy of the same 3648 bytes at the same addresses):
  reset (21h), stop (06h), start and stop of the engine sounds (09h, 0Ch), update (0Fh) and the
  four one-shot effects (12h-1Bh). The engine sounds are channels 0-3 of the chip: four
  frequencies (rpm and the like, scaled by a word per channel in a table at 340h: 1590h for
  three channels, 243h for the fourth, so frequency = value * scale >> 13, with the octave
  bits taken out in B0+) and four levels (the carrier's level is `((v >> 1) ^ 3Fh)`). The
  effects are small scripts (388h, 393h, 39Eh, 3A9h): 83h = a note (length, start frequency,
  step), 81h/82h = repeat the note n times (82h also re-keys the note), 80h skips a byte, 85h
  restarts, 84h ends. Compared with the original in Unicorn (`indy500/tests/test_adlib.py`:
  writes to the ports and the whole block after each of 15000+ random calls, 40 runs half of them
  with random scripts and instruments): identical; 9 planted errors in the rebuild all detected.
- The music sequencer (start 03h, tick 00h, with the instrument loader BC6) is also rebuilt. The
  music is item 0 of INDY.1: a word at 0 with the offset of the first message (it is also
  the loop point), a byte per voice at 22h-2Ah saying which channel of the music that voice
  plays (9 = drums), then MIDI-like messages each followed by a wait in ticks (0 = the next
  one at once; running status is used): 9n note on (velocity 0 = off), 8n off, Cn program change,
  En pitch bend (two 7-bit bytes; the bend multiplies the frequency of the voice
  `(f * bend) >> 13`, with 2000h as no bend), An/Bn/Dn ignored (two data bytes skipped), FCh
  followed by 80h = loop, otherwise the music ends. A note takes the first free voice of its
  channel, or the voice that has been sounding longest; the volume of the note comes from the
  velocity (`level - velocity/4`), the pitch from a table of 96 words at 26h with the
  transposition of the instrument (byte 9). Drums (channel 9) have a fixed pitch and a voice
  per note number (table 22Eh). Compared with the original in Unicorn
  (`indy500/tests/test_adlib_music.py`): 4000 ticks of the game's own music and 40 random (400 ticks each)
  musics with random instruments, writes and block identical after every tick; 19 of 20
  planted errors detected (the one that survives is equivalent: the state it depends on never
  occurs).
- The game's layer over the driver (C2E7-C640) is rebuilt in `indy500/sound/layer.py` and compared
  with the original code in Unicorn (`indy500/tests/test_sound_layer.py`: 3000 random cases,
  calls to the driver and the whole data segment identical; 21 of 21 planted errors detected).
  The flags `A886` (bit 0 engine level muted, 1 sound off, 2 music running, 3 music wanted),
  the counters `A887`/`A888` (nested requests to stop and start) and the dispatch word `A822`
  (idle C2E6, music tick C3B4, car sounds C3B9) are changed by the routines C4AF (to music), C4C2,
  C4CD, C4DD (start the music when the counter reaches 0), C4FD, C52A, C540 (leave the music and
  start the car sounds: reset of the chip if the music ran, engine start) and C5B2 (stop).
  The car sounds step (C3B9, every timer tick) adds the steps `A86A`, `A86C`, `A86E` to three
  positions `A864`, `A866`, `A868`, keeps `A87F` as a saturated sum of itself and `A880`, every
  30 ticks adds a random wander (-1024..1024) in `A878` to the base `A876`, and calls the
  driver update with the three positions (limited to 0800h-7FFFh), the sum limited to
  1C00h-2400h, the levels `A87D` (0 when `A886` bit 0), `A87C`, `A87E`, `A87F`; then the one-shot
  effects `A882` (crash), `A884`, `A883`, `A885` are passed to the driver and cleared.
- The options of the sound (in the same test, with the real 4F52): Ctrl+S while driving (C368-C3A2) goes from on to low (bit 0: the engine
  muted, SOUND LOW), from low to off (bit 1, SOUND OFF, the car sounds stopped: C5B2, one more stop in `A887`), from off to on (SOUND ON, C540);
  C360 gives the option (`A886` & 3: 0 on, 1 low, 2 off) and the item of the Setup menu (C32D, AX the option) presses Ctrl+S until it is in force.
  In the programs the option stays from a session to the next (the layer of a new session starts with it); M is the program's own switch.
- The engine of the player and the two nearest cars (3360-362F, every frame, rebuilt in
  `indy500/sound/car_sound.py`, compared with the original in Unicorn on 3000 random fields with
  the cars at the limits of the hearing range: whole data segment identical; 22 of 24 planted
  errors detected, the other two are equivalent). The engine: `A86A` is a quarter of the gap
  between `3 * rpm` (three quarters of it with the first gearing) and the smoothed `A864`; the
  level `A87D` is `(9844 >> 4) + 73h`. For other cars: the first live car ahead in the list
  (distance 0..2000 along the lap, in units of 2) and the first live car behind (distance -1999..-1)
  take one of two slots (`A87A` is the active one); the pitch is `-(c / (|d| + |x| + 1) - D3h)` with
  `c = d * closing speed + y * x` (x, y the lateral position and speed gap divided by 32), scaled
  by a table indexed by the car's speed byte (`2F6A`), with a ring of eight values to smooth it; the
  level is `7D64h / (|d| + |x| + 1)` (6Ch if close).
- In the driving program (`indy500/frontends/platform/audio.py`) the frame calls `car_sound.engine_and_nearby`
  after the field step, a timer of 60 Hz runs `SoundLayer.timer`, and a second thread renders the
  writes of the driver with the software OPL2 and pipes the samples to aplay or pw-play. The effects
  of the hits (C8D1, `gameplay/effects.py`) and the options of the sound (Ctrl+S, the Setup menu) are in.
- Who sets the sound variables (the rest is not rebuilt): `A876` and `A87F`/`A880`
  tyre squeal (physics/tyre_forces.py), `A882` (crash, blowout and failure marks, in physics/tyres.py and
  physics/engine.py), the engine and other cars sound in A4C0-A622 (uses the per-car table at 2F4C and
  the distance to the viewed car), 3380-339A (`A86A`, `A87D`), 2815 (`A880`), the effects in
  C8D1.. (`A882`) and the initial values in A0FE-A11F.
- From the game to the chip (`tests/test_sound_chip.py`): a race driven by the rebuilt game (the engine and the nearby cars every step, the
  effects of the hits) and then its Instant Replay, with the layer ticked four times a step; every call to the driver goes to the original AdLib driver in
  Unicorn and to the rebuilt one: 2400 steps and 600 frames of the replay, three seeds, about 120 000 writes to the chip each, identical (updates, resets,
  crashes, effects 8 and 9; effect 7 did not occur, it is in the random sequences of `test_adlib`). The game and the layer are compared with the original
  in their own tests; here they give real values.
- The chip: `indy500/hardware/opl2.py` is a software OPL2 written from the published description
  (not bit-exact: the envelope is computed in dB in blocks of 64 samples; the rhythm mode is
  absent because the game does not use it). The tremolo (210 steps of 64 samples, 1.1 or 4.9 dB) and the vibrato (8 steps of 1024
  samples; the change of the frequency number is `(fnum >> 7 & 7)`, halved on odd steps and
  again with the low depth) follow the chip's own counters. The engine's instrument has both on; with
  the vibrato of an earlier, smoother model the user heard it as a wobble. `indy500/frontends/platform/music.py` runs the rebuilt driver at 60
  ticks a second (the timer of the game: PIT divisor 4DAEh, with the BIOS tick chained every 3.3
  ticks) into it. Rendering is about three times faster than real time.
- To rebuild: the game's sound variables (from the physics: rpm, tyre squeal, the other cars
  by distance, the crash level), the driver (sequencer, instruments and effects), then the
  OPL2 itself to make a sound. Only the second can be compared with the original, through the
  writes to the chip.

## Live comparison of the nearby cars in a race
`python3 -m indy500.live.live_car_sound LOG.jsonl` samples the original routine 3360-3715 in Spice86 (a 10-lap race, the player's car on the grid among the others, Up held): 28 samples, the sound variables that the rebuilt `car_sound.engine_and_nearby` writes (the slots A820-A89F, `985C`, `9864`) were **identical** to the original's in the 23 that were compared, among them samples with a car heard ahead (level 15 and 17). So the variables of the Doppler pitch are right in a real race; the layer that smooths them (`sound/layer.py`) and the driver were compared before. Not found: why the effect sounds wrong in the program (reported by the user); the frame rate is a suspect (the layer adds the step at every one of 60 ticks, the step is a quarter of the gap per game step: with 15 steps a second the gap closes in one step, with another rate it overshoots or lags).
