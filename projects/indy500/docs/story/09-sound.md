# 9. Sound

## The problem
The game has music and sounds: engines that rise and fall with the revs, other cars that pass with a change of pitch, tyres that squeal, crashes. In 1989 these did not come from recorded samples. They came from a **sound card**, which has no memory for recordings: it is a chip that makes tones when it is told what to do.
What did the game tell the chip, and how can one check a sound that exists only in the air?

## The investigation
**Which sound card?** The launch line (`indy.exe /ad`) reads a letter that selects a driver: one for the MPU-401 (a MIDI interface for Roland modules), one for the AdLib card, one for the PC speaker, one for the Tandy. The drivers are not part of the executable: they are four small items in a data file, which the game loads at start.
No recorded sound was found anywhere. The AdLib driver is the one that was rebuilt: the card used a chip called **OPL2**, and the notes record that the Sound Blaster plays it too, its FM chip being the same.

**Opening the file.** The two data files are archives: a table of offsets and, for each item, its size and a stream compressed with a classic method (a ring buffer of 4,096 bytes with literals and back-references). A small unpacker was written and **all 193 items unpack to the size they declare**. The AdLib driver (3,648 bytes) that came out is the same as the copy found in the memory of a running game,
except 111 bytes of variables. That is the check that the right bytes had been found.

**The oracle for sound.** One cannot compare the sound that two programs make; but one can compare what both **tell the chip**. The chip is driven through two ports: write a register number, then write a value. The original driver was run in Unicorn with the port writes recorded (`adlib_oracle.py`), and that list of writes, in order, is the reference.
For instance: resetting the chip writes 181 registers; starting the music 165; 1,200 ticks of the title music 3,429. If the rebuild produces the same list, it would make the same sound on a real chip.

## The algorithm
![From game variables to sound](09-layers.svg)

### The sound layer
The game's own part sits between the game and the driver (`SoundLayer`). A **timer interrupt at 60 Hz** calls it (the timer was reprogrammed; the BIOS clock is chained every 3.3 ticks). It does one of three things according to a variable: nothing; one tick of the music; or the sound of the cars (`SoundLayer.car_sound`).
The sounds of the cars are a handful of variables written by the game logic, and the layer **smooths them** so that the pitch glides instead of jumping: each position gets a step added at every tick, and every 30 ticks a random wander of up to ±1024 is added to the base of one of the continuous sounds, so it is never perfectly still. Then it hands the driver three
frequencies, their sum and four levels (the fourth, the tyre squeal, is a saturated sum).

### The engines
The driver uses four of the nine channels of the chip for the engines. Their frequencies come from numbers scaled by a word per channel (`AdlibDriver.update`): about frequency = value × scale / 8,192, with the octave bits split off as the chip wants. The level of the carrier is `(v >> 1) ^ 3Fh`: the chip's attenuation counts the other way.

*The player's engine* (`engine_and_nearby`): the pitch follows three times the engine speed, but only a quarter of the gap per step, so it chases the revs; the level comes from the throttle (our reading of the variable).

*The two nearest cars*: the first car ahead and the first behind within range each take a slot. Their pitch is `-(c / (|d| + |x| + 1) - D3h)` with `c = d × closing speed + (lateral gap) × (lateral speed gap)`, where d is the distance along the track and x the distance across. Our reading is that this is the **radial speed** of the other car, the rate at which the distance is changing,
so the pitch drops as it passes: a Doppler effect, made with a handful of integer operations (`sound_of_car`). The level is `7D64h / (|d| + |x| + 1)`: it falls with the distance. A ring of the last eight values smooths the pitch.

### One-shot effects
Four effects (the crash and the marks of a burst tyre or a failure, and the bounces of a particle of a crash) are written as **small scripts** the driver executes note by note (`AdlibDriver.effect_channel`): a note (length, start frequency, step), repeat it n times, restart, end. The strength is set by a variable (the crash level, for instance, is raised by the energy of the hit, instalment 8, and falls with the distance from the camera).

### The music
The music is one item of 6,688 bytes in a **MIDI-like format**: messages for note on and off, change of instrument, pitch bend, each followed by a wait in ticks; running status is used; a marker loops. The sequencer (`AdlibDriver.tick`, `note_on`) gives a note the first free voice of its channel, or the voice that has been sounding longest, takes the loudness from the velocity and the pitch from a table, and loads instruments
into the chip. The drums are not the chip's rhythm mode, which the game does not use: they are ordinary channels with a fixed pitch for each drum.

### The chip
Each **operator** is a sine wave with an envelope (attack, decay, sustain, release); two operators make a channel, one modulating the frequency of the other (FM) or adding to it. The software chip (`OPL2.render`) is **written from the published description of the chip, not copied from it**: its envelope is computed in decibels in blocks of 64 samples, and the rhythm mode is missing. It *sounds like* the chip; it is not a bit-exact copy.

## The checks
See the [interlude](checks.md). The comparison is the list of writes to the chip, and the memory of the layer.

| Part | Unicorn | Planted errors |
|---|---|---|
| AdLib driver: reset, engines, effects | 15,000+ random calls, writes and the whole driver block identical after each | 9 of 9 detected |
| Music sequencer | 4,000 ticks of the game's own music and 40 random musics of 400 ticks, writes and block identical after every tick | 19 of 20 (the other cannot occur) |
| Sound layer | 3,000 random cases, calls to the driver and the whole data segment identical | 21 of 21 |
| Engines of the player and nearby cars | 3,000 random fields at the limits of hearing, identical | 22 of 24 (the two others are equivalent) |
| Sound of the replay | 1,000 whole races, identical in the data segment | one planted error (a shift) found |

**What the checks cannot say.** A comparison of writes proves that the driver is right, not that the chip sounds like the real one. For that the user listened: the replay sound was heard and judged right, and the music can be played on its own (`music.py`). One defect was found that way: with an earlier, smoother model of the vibrato, the engine sounded as a **wobble**. The chip's vibrato was then rewritten to follow the chip's own counters.
Not yet heard against the real game: the one-shot effects and the options of the sound menu. The other three drivers (MPU-401, speaker, Tandy) were not rebuilt.

## Take-aways
1. **Compare the right interface.** A sound cannot be compared, but a list of register writes can. Choosing the point where two programs can be compared is half of the work.
2. **Pitch is arithmetic.** Smoothing, a ring of eight values, a speed-ratio over a distance: the Doppler effect of a passing car costs a division.
3. **A model has to be listened to.** The one component with no oracle, the chip, is the only one that was settled by ear.

**In the code:** `indy500/sound/layer.py` (`SoundLayer`), `car_sound.py` (`engine_and_nearby`, `sound_of_car`), `replay_sound.py` (`update`), `indy500/drivers/adlib.py` (`AdlibDriver`), `indy500/hardware/opl2.py` (`OPL2`), `indy500/core/archive.py`. **In the notes:** [sound.md](../sound.md).
