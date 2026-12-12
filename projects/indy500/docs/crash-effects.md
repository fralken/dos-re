# The effects of a crash

Sparks, debris and the full crash: how they are created, how they move and how they are drawn. (Index of the notes: [README.md](README.md).)

## The effects of a crash: creation (`gameplay/effects.py`)
- C8D1 makes an effect for a hit from six words pushed by the caller: along the track, lateral place, two words of the closing velocity, the colours of the two
  cars (the livery bytes `[si+19h]`) and the energy. The callers: 2FB0-300E for the player's contact (`world.impact_effect`, the energy is `95F6`), and 978C, 97E5,
  9B3D (the wall and the contacts of the other cars: `field.field_step` already returned their arguments). 9D16 first logs the call in the replay buffer
  (segment `[2C20]`: only its two pointers `2F46`/`2F44` are kept here).
- 18 slots of 94h bytes at `A8A6` (the count `A8A4`): the word of state (800Fh sparks, 8002h debris, 804Bh crash), the routine that moves it (C7B5, C7D4 -
  nothing, C7D5), 8 particles of 18 bytes; the 24 points of 8 bytes of a slot are in the stack segment at `61C0` + C0h a slot. CB86 finds the first free slot (18 means
  none and nothing is made). The place of the hit is the plane position of the point of the track (9414, the plane variables are restored).
- Energy under 96h: sparks (points `583D`, particles `568D`, processor `6F20`); under 190h: debris (`5845`, `571D`, processors `6D6D`); above: a crash (`58D5`, `57AD`,
  processor `6912`, particles thrown with the velocity of the hit, scaled by the energy over 32, rotated by the direction of the road; a particle that has no energy left
  after 96h each is a return `CB85`; the colours Ch and 9 of the template become the livery bytes) and the debris as well. The sound level of the crash, `A882`, is
  raised to (energy / 8 + 3Ch, 4Bh or 7Fh) and lowered with the distance from the camera beyond 200h (C866).
- `test_effects.py` (500 cases, the whole data segment and the points identical to the original) and `test_impact_effect.py` (1000 cases). The driving program now makes the
  effects and moves them (below).

## The effects of a crash: movement (`effects.update`)
- C77C runs at the start of every step of the game (1249, in the replay mode 121D too): each used slot's state word counts down; the bit 15 that the creation sets
  (800Fh, 8002h, 804Bh) is cleared by the drawing of the frame (C88D, C8B3: `clear_flags`), so a slot lives 15 frames for sparks, 2 for debris and 75 for a crash
  after the one of the creation; 8000h exactly stays (the SUB overflows and the state is put back). At 0 the slot is freed (`A8A4` - 1).
- The routine of the slot (word +2): C7B5 sparks: the age of the first particle (word +0Ch) grows and its size byte (+8) is min((age + 3) / 8, 3); C7D4 debris: nothing;
  C7D5 crash: C7E8 for each of the 8 particles: the speed in z falls by one a step, the point of the particle moves by (vx, vy, vz) and the two points of its streak with it; under the
  ground (z < 0) the particle goes up at half the speed (INC, SAR) and a bounce at speed 3 or more raises a sound level (`A883`-`A885`, by the address of the particle: the level
  is min(16 * speed, 7Fh) seen from the camera, C866).
- `test_effects_update.py`: 7200 steps of 60 random sets of effects, the whole data segment and the points identical to the original at every step (3266+ steps with a bounce
  sound, all the effects end).

## The effects of a crash: drawing (`Scene.draw_effects`, `point_object`, `disc`)
- C88D (called after the mirrors, in the cockpit branch, and in the other branch of the frame) draws each used slot (C8BE): the 8 particles are objects of 18 bytes at slot + 0Ah, each
  starting with the address of its processor and drawn as a display-list object: `6D6D` the polygons of the debris, `6912` the lines of the streaks of a crash, `CB85` nothing
  (a particle without energy), `CDF2` nothing (the empty particles of the sparks: only the first one of a spark effect is a disc), and the new `6F20`.
- 6F20 draws a disc of the colour (high byte of the first word of the object) and the size index (low byte, the size byte that C7B5 grows from 0 to 3 as the spark ages) at the
  projection of a point of the stack segment: 63EC projects it (depth > 4, the column and the size by `side * A0h / depth`, the row `3Eh - up * 3Eh / depth`, the size
  parameter halved if bit 0 of `9922`) and 6FB5 rasterises the circle by midpoint steps (decision 3 - 2r, + 4x + 5 or + 4(x - y) + 10) into the left edge table, makes the right edge
  the mirror about the column and fills with the pattern word of the table at `220Ch` (FFFFh solid, AA55h, 8822h, 8008h: the disc thins as it ages: smoke-like) through entry 43h,
  which takes the pattern in AX (low byte on the even rows, high on the odd; entry 40h gives 55AAh). `test_point.py` runs the game code and the driver together: 500
  cases (253 drawn), the four planes and the data segment identical but for scratch words.
- From the cockpit the sparks of the player's own contact start at the camera and are not seen (depth < 5); those of other cars and the debris are.
