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
from indy500.core.fixed_math import signed

POOL, COUNT, SLOT_BYTES, SLOTS = 0xA8A6, 0xA8A4, 0x94, 0x12
POINTS, POINT_BLOCK = 0x61C0, 0xC0
ORIGIN_X, ORIGIN_Y, ORIGIN_Z, DIRECTION, SPEED, VX, VY, VZ, LIVERY, ENERGY = (
    0xA890, 0xA892, 0xA894, 0xA89E, 0xA89C, 0xA896, 0xA898, 0xA89A, 0xA8A0, 0xA8A2)
LEVEL = 0xA882
CAMERA_X, CAMERA_Y = 0x9542, 0x9544
REPLAY_WRITE, REPLAY_START, REPLAY_LIMIT, REPLAY_RESTART, REPLAY_RECORD = 0x2F46, 0x2F44, 0xFFC4, 0xE808, 0x0E
SPARKS = (0x583D, 0x568D, 0x800F, 0xC7B5)               # the points, the particles, the header and the routine of the slot
DEBRIS = (0x5845, 0x571D, 0x8002, 0xC7D4)
CRASH = (0x58D5, 0x57AD, 0x804B, 0xC7D5)
DISABLED = 0xCB85                                         # the routine of a particle that has no energy: a return


def log_replay(m):
    """9D16: the pointers of the replay buffer after a record of 7 words (the words themselves are not kept)."""
    write = (m[REPLAY_WRITE] + REPLAY_RECORD) & 0xFFFF
    if write > REPLAY_LIMIT:
        write = REPLAY_RESTART
    m[REPLAY_WRITE] = write
    if m[REPLAY_START] == write:
        start = (write + REPLAY_RECORD) & 0xFFFF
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
    for index in range(24):
        source, target = template + 8 * index, points + 8 * index
        stack[target] = m[source]
        stack[target + 2] = (m[source + 2] + m[ORIGIN_X]) & 0xFFFF
        stack[target + 4] = (m[source + 4] + m[ORIGIN_Y]) & 0xFFFF
        stack[target + 6] = (m[source + 6] + m[ORIGIN_Z]) & 0xFFFF


def header(m, slot, kind):
    m[slot], m[slot + 2] = kind[2], kind[3]


def sparks(m, stack, along, lateral):
    """C951."""
    found = allocate(m)
    if found is None:
        return
    slot, points = found
    origin(m, along, lateral)
    copy_points(m, stack, SPARKS[0], points)
    header(m, slot, SPARKS)
    source, target = SPARKS[1], slot + 4
    for _ in range(8):
        m.data[target:target + 10] = m.data[source:source + 10]
        m[target + 10] = (m[source + 10] + points) & 0xFFFF
        m.data[target + 12:target + 18] = m.data[source + 12:source + 18]
        source, target = source + 18, target + 18


def debris(m, stack, along, lateral):
    """C9D7."""
    found = allocate(m)
    if found is None:
        return
    slot, points = found
    origin(m, along, lateral)
    copy_points(m, stack, DEBRIS[0], points)
    header(m, slot, DEBRIS)
    source, target = DEBRIS[1], slot + 4
    for _ in range(8):
        m.data[target:target + 12] = m.data[source:source + 12]
        for k in (12, 14, 16):
            m[target + k] = (m[source + k] + points) & 0xFFFF
        source, target = source + 18, target + 18


def crash(m, stack, along, lateral, closing, other, colours, energy):
    """CA63."""
    found = allocate(m)
    if found is None:
        return
    slot, points = found
    m[LIVERY] = colours
    origin(m, along, lateral, direction=True)
    forward = (signed(closing) >> 3) & 0xFFFF
    speed = f.length(forward, other) >> 4 & 0xFFFF
    m[SPEED] = speed
    angle = (f.angle_of(forward, other) + m[DIRECTION]) & 0xFFFF
    cosine, sine = f.polar(speed, angle)
    m[VX], m[VY], m[VZ] = cosine, (-sine) & 0xFFFF, 0
    copy_points(m, stack, CRASH[0], points)
    header(m, slot, CRASH)
    m[ENERGY] = energy
    scale = energy >> 5
    source, target = CRASH[1], slot + 4
    for _ in range(8):
        for k, base in ((0, VX), (2, VY), (4, VZ)):
            product = signed(m[source + k]) * scale
            m[target + k] = ((product >> 16) + m[base]) & 0xFFFF
        remaining = (m[ENERGY] - 0x96) & 0xFFFF
        m[ENERGY] = remaining
        m[target + 6] = m[source + 6] if not remaining & 0x8000 else DISABLED
        m.data[target + 8] = m.data[source + 8]
        colour = m.data[source + 9]
        m.data[target + 9] = m.data[LIVERY] if colour == 0x0C else m.data[LIVERY + 1] if colour == 0x09 else colour
        m[target + 10] = m[source + 10]
        for k in (12, 14, 16):
            m[target + k] = (m[source + k] + points) & 0xFFFF
        source, target = source + 18, target + 18


def attenuate(m, level, x, y):
    """C866: the level of the sound of a crash at (x, y) as the camera hears it: unchanged within 200h, then smaller with the distance."""
    distance = f.length((y - m[CAMERA_Y]) & 0xFFFF, (x - m[CAMERA_X]) & 0xFFFF)
    level &= 0xFF
    if distance > 0x200:
        level = (((level << 8) << 1) & 0xFFFF) // distance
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
        from indy500.gameplay import recording
        recording.log_effect(m, buffer, along, lateral, closing, other, colours, energy)
    perform(m, stack, along, lateral, closing, other, colours, energy)


def perform(m, stack, along, lateral, closing, other, colours, energy):
    """C8D6: the effect itself, without the record in the log (the replay plays the log back through here)."""
    if energy < 0x96:
        sparks(m, stack, along, lateral)
        level = (energy >> 3) + 0x3C
    elif energy < 0x190:
        debris(m, stack, along, lateral)
        level = (energy >> 3) + 0x4B
    else:
        crash(m, stack, along, lateral, closing, other, colours, energy)
        debris(m, stack, along, lateral)
        level = 0x7F
    raise_level(m, attenuate(m, level, m[ORIGIN_X], m[ORIGIN_Y]))


# --- the movement of the effects: C77C at the start of every step of the game -------------------------------------------
SOUND_LEVELS = 0xA883                                     # the three levels that a bounce can raise (EFFECT_8, EFFECT_9, EFFECT_7)
SPARKS_ROUTINE, DEBRIS_ROUTINE, CRASH_ROUTINE = 0xC7B5, 0xC7D4, 0xC7D5


def age_sparks(m, slot):
    """C7B5: the first particle grows by one age (the word at +0Ch) and its size byte follows it (0 to 3)."""
    particle = slot + 4
    age = (m[particle + 12] + 1) & 0xFFFF
    m[particle + 12] = age
    size = (((age + 3) & 0xFFFF) >> 3) & 0xFF
    m.data[particle + 8] = size if size <= 3 else 3


def bounce_sound(m, stack, particle, point, speed):
    """What a bounce sounds like: a level that rises with the speed of the bounce, attenuated by the distance from the camera, in one of
    three bytes by the address of the particle."""
    level = min((speed << 4) & 0xFFFF, 0x7F)
    index = (particle + 14) & 3
    index = index - 1 if index else 0
    m.data[SOUND_LEVELS + index] = attenuate(m, level, stack[point + 2], stack[point + 4])


def halve(value):
    """INC and SAR by one."""
    return (signed((value + 1) & 0xFFFF) >> 1) & 0xFFFF


def move_particle(m, stack, particle):
    """C7E8: a particle falls (one unit of speed a step), bounces on the ground at half the speed and moves its three points."""
    vx, vy = m[particle], m[particle + 2]
    vz = (m[particle + 4] - 1) & 0xFFFF
    m[particle + 4] = vz
    point = m[particle + 12]
    stack[point + 6] = (stack[point + 6] + vz) & 0xFFFF
    if stack[point + 6] & 0x8000:                         # under the ground: back up at half the speed
        vz = (-vz) & 0xFFFF
        stack[point + 6] = (stack[point + 6] + vz) & 0xFFFF
        vx, vy, vz = halve(vx), halve(vy), halve(vz)
        m[particle], m[particle + 2], m[particle + 4] = vx, vy, vz
        stack[point + 6] = (stack[point + 6] + vz) & 0xFFFF
        if vz >= 3:
            bounce_sound(m, stack, particle, point, vz)
    stack[point + 2] = (stack[point + 2] + vx) & 0xFFFF
    stack[point + 4] = (stack[point + 4] + vy) & 0xFFFF
    for offset in (14, 16):
        end = m[particle + offset]
        stack[end + 2] = (stack[end + 2] + vx) & 0xFFFF
        stack[end + 4] = (stack[end + 4] + vy) & 0xFFFF
        stack[end + 6] = (stack[end + 6] + vz) & 0xFFFF


def move_crash(m, stack, slot):
    """C7D5."""
    for index in range(8):
        move_particle(m, stack, slot + 4 + 18 * index)


def update(m, stack):
    """C77C: every effect counts down its state word (the bit 15 stays set at 8000h: the drawing clears it) and moves; at 0 the slot is free."""
    if not m[COUNT]:
        return
    for index in range(SLOTS):
        slot = POOL + SLOT_BYTES * index
        state = m[slot]
        if not state:
            continue
        state = (state - 1) & 0xFFFF
        if not state:
            m[COUNT] = (m[COUNT] - 1) & 0xFFFF
            m[slot] = 0
            continue
        if state == 0x7FFF:
            state = 0x8000
        m[slot] = state
        routine = m[slot + 2]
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
            m[slot] &= 0x7FFF


def reset(m):
    """C765: no effect at all."""
    m[COUNT] = 0
    for index in range(SLOTS):
        m[POOL + SLOT_BYTES * index] = 0
