# 8. Contacts and crashes

## The problem
Two cars touch. A light rub should swap a little speed and nothing more; a hard hit should send both cars spinning, bring out debris and, for the player, shake the screen, bend the steering and perhaps damage a wheel. Rivals have no physics (instalment 7) and the player has a lot of it.
How do the two worlds meet?

## The investigation
The meeting point is a design decision, and the code makes it visible: **the player exists twice.** One is the real car of instalments 4 and 5, with four tyres. The other is a **record** like the ones of the 32 rivals, with a position, a speed, a lateral speed and a lean (`sync_record` copies the first into the second at every step).
All contacts happen between **records**, which is cheap and uniform; afterwards, the real car **takes the speed and direction of its record** (`response`).

The effects of a crash:
- the effects of a crash (sparks, debris, a burst of particles) are made by one routine that takes six words: where, how fast, whose colours, how much energy;
- three kinds of caller reach it: the player's wall contact (`impact_effect`, instalment 5), the walls of the crashed rivals, and the contacts between cars.

**A mishap worth knowing.** While comparing the whole field with the original in Unicorn, a test run that went astray in the original **wrote over its own code** and corrupted the runs after it. The test now restores the code after every fault. It is an example of why the checks must be isolated from each other.

## The algorithm
![The player exists twice; the size of a hit; how long an effect lives](08-contact.svg)

### Who is tested
Once a step, the player's record and every **crashed** car are tested against the cars within 40 units (about 13 ft) ahead and behind in the circular list (`contacts`, `crashed_contacts`). In the code, healthy rivals are not tested against each other (our reading: their lane choice keeps them apart, and only a crash matters). A short list of pairs already handled this step (up to 32)
prevents a pair from being treated twice (`pair_known`).

### The contact
Two cars **touch** when their lateral positions, corrected by their lateral speeds, differ by less than 270h: roughly the width of a car, if the lateral unit is 1/6 ft as in instalment 3 (`collide_near`). Then the **closing speed** is computed, half the speed gap divided by 4, plus the lateral speed gap:
```
if closing < A0h:                      # light touch
    swap the lateral speeds if they oppose the side of the contact
    share the speeds if they oppose along the track
    halve the lean rates
else:                                  # hard hit
    twist both cars (lean rates)
    exchange lateral speeds and speeds, weighted by the distance between the cars
    the other car goes into the crash state
    ask for an effect
```
The weights are computed from the distance along and across between the cars. A speed that becomes negative is cut to zero for a rival, not for the player.

### A car in a crash
The crash state (`crash_start`) puts the car in a list of crashed cars, notes a reason, and asks the camera to show it for 300 steps (20 s). While crashed, a car runs a different routine (`crash_motion`): its lean rate is pushed toward the side it leans, its speed falls by a **drag that comes from the tyre grip curve** of instalment 5 and from tables by speed, and when the speed
reaches zero everything stops. It no longer steers. Another routine keeps it between the walls (`crashed_wall`): at a wall its speed is cut, its lean is turned, and sparks are asked for. In a race with the yellow-flag rule, crashed cars are towed away later (instalment 6).

### The real car answers
After a contact the real car takes the speed and angle of its record (`response`): the length and angle of the record's speed (with the lateral speed multiplied by 8, to bring it to the same scale), plus the direction of the road. In addition:
- with the damage option on, a closing speed of FAh or more damages wheels, chosen from a table by the **octant** of the hit (a stronger table from 258h), like the wall hits of instalment 5, with the same two events;
- the camera is shaken, and the steering and the yaw rate jolted, by random amounts **proportional to the closing speed** (`jolt`), the steering clamped to ±C80h.

### The effects
One routine makes the effect of a hit from its **energy** (see the figure, panel B): sparks under 150, debris under 400, a crash above, always with debris (`effect`, `perform`). A pool of **18 slots** holds the effects; if all are in use, a new one is simply not made. A crash throws **8 particles** with the velocity of the hit scaled by the energy; each has its own streak.
Every step (`update`) a particle loses one unit of vertical speed, so it follows a parabola; under the ground it bounces back up at **half the speed**, and a bounce of speed 3 or more raises a sound level. Sparks live 15 frames, debris 2 and a crash 75 (panel C). The loudness of a crash is raised with the energy and **reduced with the distance from the camera beyond 200h**. How the effects are drawn is in instalment 11.

## The checks
See the [interlude](checks.md). Contacts are the weakest part of the verification, and the notes say so (`hypothesized`).

| Part | Unicorn | Planted errors | In the running game |
|---|---|---|---|
| Contact test, light and hard hits, crash start | 6,000 cases of each routine, identical (1,416 with effects) | included below | — |
| Crashed cars, walls, player's response, record sync | 2,000 cases of each, identical (635 with sparks, 365 with events) | 90 changes over the crash, wall and player routines: all detected except boundary values that change nothing | — |
| The whole field step | 40 random fields of 40 steps: 1,600 steps identical (284 with sparks, 142 crashed cars) | — | 9 calls caught, 7 identical; the other 2 span about a million cycles and are not one call |
| Creation and movement of effects | 500 + 1,000 cases; 7,200 steps of 60 random sets of effects, identical at every step | — | — |

In the running game, the contacts have **never been run**: the tool exists and was not used. The only live comparison of the field was a race played by hand, which stopped after nine samples because the emulator, loaded and hot, timed out. Seven of the nine calls were identical; the notes do not say whether any involved a contact.
Also not covered: the crash sound level and the effect routine itself, which is only compared by its arguments in the field tests.

## Take-aways
1. **Do the expensive thing once.** Rivals are cheap records; the player gets a cheap record too, for contacts, and the real car only receives the result.
2. **Order of magnitude decides the effect.** One number, the energy, picks sparks, debris or a crash, and sets their loudness: the game gets variety with one comparison.
3. **Say what is not proved.** The contacts between cars were verified only in Unicorn on generated cases; they are the first thing to check live if the project continues.

**In the code:** `indy500/field/crash.py` (`collide_near`, `crash_start`, `crash_motion`, `crashed_wall`), `field/player.py` (`contacts`, `response`, `sync_record`), `gameplay/effects.py` (`perform`, `update`). **In the notes:** [opponents.md](../opponents.md), [crash-effects.md](../crash-effects.md).
