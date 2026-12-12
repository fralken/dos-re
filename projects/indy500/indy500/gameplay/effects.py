"""The effects of a crash: sparks, debris and the full crash (original 0000:C8D1 and its helpers).

A crash calls C8D1 with the place of the car on the track, two words of the closing velocity, the livery colours of the cars and the energy
of the hit. There are 18 effect slots of 94h bytes (`A8A6`, the count in `A8A4`): a header word (the state), the routine that moves the effect
and 8 particles of 18 bytes; each effect also has 24 points of 8 bytes in the stack segment (`61C0` + C0h a slot) that its particles
refer to. The energy chooses the kind: under 96h sparks (the points of `583D`, the particles of `568D`), under 190h debris (`5845`, `571D`),
above both the debris and a crash of 8 particles thrown with a speed that follows the energy (`58D5`, `57AD`, the colours of the two cars).
The sound level of the crash (`A882`) rises with the energy and falls with the distance from the camera.

The original also logs the call in the replay buffer (9D16); here only the two pointers of the buffer are kept.
"""
from indy500.core import fixed_math as f
from indy500.track import plane
from indy500.core.fixed_math import MAX_SIGNED, SIGN, WORD, signed
from indy500.gameplay import recording

POOL, COUNT, SLOT_BYTES, SLOTS = 0xA8A6, 0xA8A4, 148, 18
POINTS, POINT_BLOCK = 0x61C0, 192
ORIGIN_X, ORIGIN_Y, ORIGIN_Z, DIRECTION, SPEED, VX, VY, VZ, LIVERY, ENERGY = (
    0xA890, 0xA892, 0xA894, 0xA89E, 0xA89C, 0xA896, 0xA898, 0xA89A, 0xA8A0, 0xA8A2)
LEVEL = 0xA882
CAMERA_X, CAMERA_Y = 0x9542, 0x9544
REPLAY_WRITE, REPLAY_START, REPLAY_LIMIT, REPLAY_RESTART, REPLAY_RECORD = 0x2F46, 0x2F44, 0xFFC4, 0xE808, 0x0E
SPARKS = (0x583D, 0x568D, 0x800F, 0xC7B5)               # the points, the particles, the header and the routine of the slot
DEBRIS = (0x5845, 0x571D, 0x8002, 0xC7D4)
CRASH = (0x58D5, 0x57AD, 0x804B, 0xC7D5)
DISABLED = 0xCB85                                         # the routine of a particle that has no energy: a return
# a slot: the state word, the routine that moves it, then 8 particles of 18 bytes
STATE, ROUTINE, PARTICLES, PARTICLE_BYTES, PARTICLE_COUNT = 0x00, 0x02, 0x04, 18, 8
# a particle: its velocity, then the object the scene draws (its processor, the size byte, the colour byte), the point of a spark (or a word
# kept), and the age of a spark or the three points of a piece of debris
VX_OFFSET, VY_OFFSET, VZ_OFFSET, OBJECT, SIZE, COLOUR, SPARK_POINT, AGE = 0x00, 0x02, 0x04, 0x06, 0x08, 0x09, 0x0A, 0x0C
CORNERS = (0x0C, 0x0E, 0x10)
# a point in the stack segment (24 a slot): a word kept, x, y, height
POINT_X, POINT_Y, POINT_Z, POINT_BYTES, POINT_COUNT = 0x02, 0x04, 0x06, 8, 24


def log_replay(m):
    """9D16: the pointers of the replay buffer after a record of 7 words (the words themselves are not kept)."""
    write = (m[REPLAY_WRITE] + REPLAY_RECORD) & WORD
    if write > REPLAY_LIMIT:
        write = REPLAY_RESTART
    m[REPLAY_WRITE] = write
    if m[REPLAY_START] == write:
        start = (write + REPLAY_RECORD) & WORD
        m[REPLAY_START] = REPLAY_RESTART if start > REPLAY_LIMIT else start


def allocate(m):
    """CB86: the first free slot and its points, or None when there are 18."""
    if m[COUNT] == SLOTS:
        return None
    for index in range(SLOTS):
        slot = POOL + SLOT_BYTES * index
        if m[slot] == 0:
            m[COUNT] += 1
            return slot, POINTS + POINT_BLOCK * index
    return None


def origin(m, along, lateral, direction=False):
    """The place of the crash on the plane (x, y, height), kept in `A890`-`A894`; the plane variables are left as they were."""
    saved = [m[a] for a in (plane.X, plane.Y, plane.HEIGHT, plane.DIRECTION)]
    plane.track_to_plane(m, along, lateral)
    m[ORIGIN_X], m[ORIGIN_Y], m[ORIGIN_Z] = m[plane.X], m[plane.Y], m[plane.HEIGHT]
    if direction:                                         # only the crash needs the direction of the road
        m[DIRECTION] = m[plane.DIRECTION]
    for address, value in zip((plane.X, plane.Y, plane.HEIGHT, plane.DIRECTION), saved):
        m[address] = value


def copy_points(m, stack, template, points):
    """24 points of the template, each a word that is kept and the offsets from the place of the crash."""
    for index in range(POINT_COUNT):
        source, target = template + POINT_BYTES * index, points + POINT_BYTES * index
        stack[target] = m[source]
        for offset, origin_of in ((POINT_X, ORIGIN_X), (POINT_Y, ORIGIN_Y), (POINT_Z, ORIGIN_Z)):
            stack[target + offset] = (m[source + offset] + m[origin_of]) & WORD


def header(m, slot, kind):
    m[slot + STATE], m[slot + ROUTINE] = kind[2], kind[3]


def sparks(m, stack, along, lateral):
    """C951: sparks: the particles of the template, each pointing to its point of the slot."""
    found = allocate(m)
    if found is None:
        return
    slot, points = found
    origin(m, along, lateral)
    copy_points(m, stack, SPARKS[0], points)
    header(m, slot, SPARKS)
    source, target = SPARKS[1], slot + PARTICLES
    for _ in range(PARTICLE_COUNT):
        m.data[target:target + SPARK_POINT] = m.data[source:source + SPARK_POINT]
        m[target + SPARK_POINT] = m[source + SPARK_POINT] + points
        m.data[target + AGE:target + PARTICLE_BYTES] = m.data[source + AGE:source + PARTICLE_BYTES]
        source, target = source + PARTICLE_BYTES, target + PARTICLE_BYTES


def debris(m, stack, along, lateral):
    """C9D7: debris: the particles of the template, their three corners pointing to the points of the slot."""
    found = allocate(m)
    if found is None:
        return
    slot, points = found
    origin(m, along, lateral)
    copy_points(m, stack, DEBRIS[0], points)
    header(m, slot, DEBRIS)
    source, target = DEBRIS[1], slot + PARTICLES
    for _ in range(PARTICLE_COUNT):
        m.data[target:target + CORNERS[0]] = m.data[source:source + CORNERS[0]]
        for corner in CORNERS:
            m[target + corner] = m[source + corner] + points
        source, target = source + PARTICLE_BYTES, target + PARTICLE_BYTES


def crash(m, stack, along, lateral, closing, other, colours, energy):
    """CA63: a crash: 8 pieces thrown from the place with the velocity of the hit, each faster by the energy, the later ones disabled when the
    energy runs out (150 each); the colours 0Ch and 09h of the template become the two colours of the livery."""
    found = allocate(m)
    if found is None:
        return
    slot, points = found
    m[LIVERY] = colours
    origin(m, along, lateral, direction=True)
    forward = (signed(closing) >> 3) & WORD
    speed = f.length(forward, other) >> 4 & WORD
    m[SPEED] = speed
    angle = (f.angle_of(forward, other) + m[DIRECTION]) & WORD
    cosine, sine = f.polar(speed, angle)
    m[VX], m[VY], m[VZ] = cosine, (-sine) & WORD, 0
    copy_points(m, stack, CRASH[0], points)
    header(m, slot, CRASH)
    m[ENERGY] = energy
    scale = energy >> 5
    source, target = CRASH[1], slot + PARTICLES
    for _ in range(PARTICLE_COUNT):
        for offset, base in ((VX_OFFSET, VX), (VY_OFFSET, VY), (VZ_OFFSET, VZ)):
            product = signed(m[source + offset]) * scale
            m[target + offset] = (product >> 16) + m[base]
        remaining = (m[ENERGY] - 150) & WORD
        m[ENERGY] = remaining
        m[target + OBJECT] = m[source + OBJECT] if not remaining & SIGN else DISABLED
        m.data[target + SIZE] = m.data[source + SIZE]
        colour = m.data[source + COLOUR]
        m.data[target + COLOUR] = m.data[LIVERY] if colour == 0x0C else m.data[LIVERY + 1] if colour == 0x09 else colour
        m[target + SPARK_POINT] = m[source + SPARK_POINT]
        for corner in CORNERS:
            m[target + corner] = m[source + corner] + points
        source, target = source + PARTICLE_BYTES, target + PARTICLE_BYTES


def attenuate(m, level, x, y):
    """C866: the level of the sound of a crash at (x, y) as the camera hears it: unchanged within 200h, then smaller with the distance."""
    distance = f.length((y - m[CAMERA_Y]) & WORD, (x - m[CAMERA_X]) & WORD)
    level &= 0xFF
    if distance > 512:
        level = (((level << 8) << 1) & WORD) // distance
    return level & 0xFF


def raise_level(m, level):
    if level >= m.data[LEVEL]:
        m.data[LEVEL] = level


def effect(m, stack, along, lateral, closing, other, colours, energy):
    """C8D1: the effect of a hit of that energy at that place."""
    buffer = getattr(m, "replay", None)                  # the recording of the replay of a car that has one
    if buffer is None:
        log_replay(m)
    else:
        recording.log_effect(m, buffer, along, lateral, closing, other, colours, energy)
    perform(m, stack, along, lateral, closing, other, colours, energy)


def perform(m, stack, along, lateral, closing, other, colours, energy):
    """C8D6: the effect itself, without the record in the log (the replay plays the log back through here)."""
    if energy < 150:
        sparks(m, stack, along, lateral)
        level = (energy >> 3) + 60
    elif energy < 400:
        debris(m, stack, along, lateral)
        level = (energy >> 3) + 75
    else:
        crash(m, stack, along, lateral, closing, other, colours, energy)
        debris(m, stack, along, lateral)
        level = 127
    raise_level(m, attenuate(m, level, m[ORIGIN_X], m[ORIGIN_Y]))


# --- the movement of the effects: C77C at the start of every step of the game -------------------------------------------
SOUND_LEVELS = 0xA883                                     # the three levels that a bounce can raise (EFFECT_8, EFFECT_9, EFFECT_7)
SPARKS_ROUTINE, DEBRIS_ROUTINE, CRASH_ROUTINE = 0xC7B5, 0xC7D4, 0xC7D5


def age_sparks(m, slot):
    """C7B5: the first particle grows by one age (the word at +0Ch) and its size byte follows it (0 to 3)."""
    particle = slot + PARTICLES
    age = (m[particle + AGE] + 1) & WORD
    m[particle + AGE] = age
    size = (((age + 3) & WORD) >> 3) & 0xFF
    m.data[particle + SIZE] = size if size <= 3 else 3


def bounce_sound(m, stack, particle, point, speed):
    """What a bounce sounds like: a level that rises with the speed of the bounce, attenuated by the distance from the camera, in one of
    three bytes by the address of the particle."""
    level = min((speed << 4) & WORD, 127)
    index = (particle + CORNERS[1]) & 3
    index = index - 1 if index else 0
    m.data[SOUND_LEVELS + index] = attenuate(m, level, stack[point + POINT_X], stack[point + POINT_Y])


def halve(value):
    """INC and SAR by one."""
    return (signed((value + 1) & WORD) >> 1) & WORD


def move_particle(m, stack, particle):
    """C7E8: a piece falls (one unit of speed a step), bounces on the ground at half the speed and moves its three corners: the first one
    falls first (it alone is tested against the ground), the other two move with the speed after the bounce."""
    vx, vy = m[particle + VX_OFFSET], m[particle + VY_OFFSET]
    vz = (m[particle + VZ_OFFSET] - 1) & WORD
    m[particle + VZ_OFFSET] = vz
    point = m[particle + CORNERS[0]]
    stack[point + POINT_Z] = (stack[point + POINT_Z] + vz) & WORD
    if stack[point + POINT_Z] & SIGN:                   # under the ground: back up at half the speed
        vz = (-vz) & WORD
        stack[point + POINT_Z] = (stack[point + POINT_Z] + vz) & WORD
        vx, vy, vz = halve(vx), halve(vy), halve(vz)
        m[particle + VX_OFFSET], m[particle + VY_OFFSET], m[particle + VZ_OFFSET] = vx, vy, vz
        stack[point + POINT_Z] = (stack[point + POINT_Z] + vz) & WORD
        if vz >= 3:
            bounce_sound(m, stack, particle, point, vz)
    stack[point + POINT_X] = (stack[point + POINT_X] + vx) & WORD
    stack[point + POINT_Y] = (stack[point + POINT_Y] + vy) & WORD
    for corner in CORNERS[1:]:
        end = m[particle + corner]
        for offset, speed in ((POINT_X, vx), (POINT_Y, vy), (POINT_Z, vz)):
            stack[end + offset] = (stack[end + offset] + speed) & WORD


def move_crash(m, stack, slot):
    """C7D5: the pieces of a crash fall and bounce."""
    for index in range(PARTICLE_COUNT):
        move_particle(m, stack, slot + PARTICLES + PARTICLE_BYTES * index)


def update(m, stack):
    """C77C: every effect counts down its state word (the bit 15 stays set at 8000h: the drawing clears it) and moves; at 0 the slot is free."""
    if not m[COUNT]:
        return
    for index in range(SLOTS):
        slot = POOL + SLOT_BYTES * index
        state = m[slot]
        if not state:
            continue
        state = (state - 1) & WORD
        if not state:
            m[COUNT] = m[COUNT] - 1
            m[slot] = 0
            continue
        if state == MAX_SIGNED:
            state = SIGN
        m[slot] = state
        routine = m[slot + ROUTINE]
        if routine == SPARKS_ROUTINE:
            age_sparks(m, slot)
        elif routine == CRASH_ROUTINE:
            move_crash(m, stack, slot)


def clear_flags(m):
    """C88D after drawing each effect (C8B3): the bit 15 of the state is cleared, so that the next step counts it down to the end."""
    if not m[COUNT]:
        return
    for index in range(SLOTS):
        slot = POOL + SLOT_BYTES * index
        if m[slot]:
            m[slot] &= MAX_SIGNED


def reset(m):
    """C765: no effect at all."""
    m[COUNT] = 0
    for index in range(SLOTS):
        m[POOL + SLOT_BYTES * index] = 0
