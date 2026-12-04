"""Rebuilt logic: the sound variables of the player's engine and of the nearest cars (3360-362F).

Each frame the game sets what the sound layer (sound/layer.py) smooths and plays: the engine of
the player's own car (pitch from the revolutions, level from the speed byte 9844), and the sound
of two other cars, the first one ahead along the lap and the first one behind, each in a slot of
two (`A87A` says which slot is the car ahead; a car keeps its slot from frame to frame so that its
sound does not jump). The pitch of a car is a Doppler-like value made from its distance and from
how fast it moves along the line of sight (`2F6A` table by its speed byte), its level from the
distance. Not studied: the meaning of the constants, only what they compute.
"""
from indy500.field import cars as c
from indy500.physics import engine
from indy500.race.laps import PLAYER
from indy500.core.fixed_math import DATA_SEGMENT, _table

RPM = engine.RPM
OPTIONS_WORD, ENGINE_LEVEL = 0x9853, 0x9844
GEARING = 0x348A
SPEED_TABLE = _table(DATA_SEGMENT, 0x2F6A, 0x4B, "H")
POSITION, STEP, ENGINE_LEVEL_OUT, ACTIVE = 0xA864, 0xA86A, 0xA87D, 0xA87A
# per slot (0 or 2): the variables the sound layer smooths and plays
TRACKED, RING_COUNT, RING_POINTER, SUM, BASE = 0xA870, 0xA828, 0xA82C, 0xA824, 0xA866
SLOT_STEP, SLOT_LEVEL = 0xA86C, 0xA87C
HEARD_SIDE, SPEED_BYTE = 0x985C, 0x9864
REFERENCE = 0x99A0
RETIRED, GAP_SIGN = 0x34, 0x43
AHEAD_LIMIT, BEHIND_LIMIT = 0x7D0, -0x7D0


def signed(value, bits=16):
    value &= (1 << bits) - 1
    return value - (1 << bits) if value >> (bits - 1) else value


def divide(dividend, divisor):
    """idiv: signed 32 by signed 16, quotient truncated toward zero; faults like the CPU."""
    if divisor == 0:
        raise ZeroDivisionError("divide fault")
    quotient = abs(dividend) // abs(divisor)
    if (dividend < 0) != (divisor < 0):
        quotient = -quotient
    if not -0x8000 <= quotient <= 0x7FFF:
        raise ZeroDivisionError("divide fault")
    return quotient


def lap_distance(m, car, other):
    """49D0: signed distance round the lap, twice (the last 4D58 of the lap wrap round)."""
    difference = signed((m[car + c.ALONG] >> 1) - (m[other + c.ALONG] >> 1))
    sign = -1 if difference < 0 else 1
    value = abs(difference) & 0xFFFF
    if signed(value) >= 0x26AC:
        value = (value - 0x4D58) & 0xFFFF
    return signed(sign * signed(value) << 1)


def sound_of_car(m, player, other, distance):
    """3405-3448: (pitch value, level divisor, speed index word) for a car near the player."""
    m[HEARD_SIDE] = 1 if m.data[other + GAP_SIGN] & 0x80 else 0
    speed = m[other + c.SPEED]
    m.data[SPEED_BYTE] = speed >> 8
    closing = signed(((speed - m[REFERENCE]) & 0xFFFF) >> 8, 8)
    across = signed(m[other + c.LATERAL] - m[player + c.LATERAL]) >> 5
    along = signed(m[other + c.LATERAL_SPEED] - m[player + c.LATERAL_SPEED]) >> 5
    total = signed(along * across + distance * closing, 32)
    scale = abs(across) + abs(distance) + 1
    scale = signed(scale)
    pitch = (-(divide(total, scale) - 0xD3)) & 0xFFFF
    index = min(m.data[SPEED_BYTE], 0x4A)
    return pitch, scale, SPEED_TABLE[index]


def play_slot(m, slot, other, pitch, scale, base):
    """3471-362B: the common end: keep a ring of the last eight values and give the step."""
    ring = m[RING_POINTER + slot]
    position = (ring + m[RING_COUNT + slot]) & 0xFFFF
    oldest = m[position]
    m[SUM + slot] = m[SUM + slot] - oldest + base
    m[position] = base
    m[RING_COUNT + slot] = (m[RING_COUNT + slot] + 2) & 0xE
    value = (pitch * m[SUM + slot]) >> 8 & 0xFFFF
    if m[HEARD_SIDE] & 1:
        value >>= 1
    value = (value - m[BASE + slot]) & 0xFFFF
    value = signed(value) >> 2
    m[SLOT_STEP + slot] = value
    m.data[SLOT_LEVEL + slot] = 0x6C
    if scale >= 0x12C:
        m.data[SLOT_LEVEL + slot] = 0x7D64 // scale


def start_slot(m, slot, other, pitch, base):
    """346E-3496 / 35AF-35D8: a car new to the slot: fill its ring with its base value."""
    ring = m[RING_POINTER + slot]
    for index in range(8):
        m[ring + 2 * index] = base
    cx = (base << 3) & 0xFFFF
    m[BASE + slot] = ((pitch * cx) >> 8) & 0xFFFF
    m[SUM + slot] = cx


def engine_and_nearby(m):
    player = PLAYER
    rpm = m[RPM]
    value = (rpm * 3) & 0xFFFF
    if m[GEARING] == 0:
        value = (value - (value >> 2)) & 0xFFFF
    value = (value - m[POSITION]) & 0xFFFF
    m[STEP] = signed(value) >> 2 & 0xFFFF
    m.data[ENGINE_LEVEL_OUT] = ((m.data[ENGINE_LEVEL] >> 4) + 0x73) & 0xFF
    if m.data[OPTIONS_WORD] & 0x20:
        m.data[ENGINE_LEVEL_OUT] = 0
        m[POSITION] = 0x800
    slot = m[ACTIVE]
    m.data[SLOT_LEVEL + slot] = 0
    ahead = None
    car = player
    while True:                                   # the first live car ahead in the list
        car = m[car + c.PREVIOUS]
        if car == player:
            break
        if m.data[car + RETIRED] == 0:
            ahead = car
            break
    if ahead is not None:
        distance = lap_distance(m, player, ahead)
        if 0 <= distance < AHEAD_LIMIT:
            pitch, scale, base = sound_of_car(m, player, ahead, distance)
            slot = m[ACTIVE]
            if ahead != m[TRACKED + slot]:
                other = slot ^ 2
                if ahead == m[TRACKED + other]:
                    m[ACTIVE] = slot = other
                    m[TRACKED + slot ^ 2] = 0
                else:                         # a new car takes the place of the one in the slot
                    start_slot(m, slot, ahead, pitch, base)
            m[TRACKED + slot] = ahead
            play_slot(m, slot, ahead, pitch, scale, base)
    slot = m[ACTIVE] ^ 2
    m.data[SLOT_LEVEL + slot] = 0
    behind = None
    car = player
    while True:                                   # the first live car behind
        car = m[car + c.NEXT]
        if car == player:
            break
        if m.data[car + RETIRED] == 0:
            behind = car
            break
    if behind is not None:
        distance = signed(lap_distance(m, player, behind) - 1)
        if distance < 0 and distance > signed(0xF830):
            pitch, scale, base = sound_of_car(m, player, behind, distance)
            slot = m[ACTIVE]
            if behind == m[TRACKED + slot]:
                m[TRACKED + slot] = 0
            slot ^= 2
            if behind != m[TRACKED + slot]:
                start_slot(m, slot, behind, pitch, base)
            m[TRACKED + slot] = behind
            play_slot(m, slot, behind, pitch, scale, base)
