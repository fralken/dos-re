"""Rebuilt logic: one step of the player's car on the track (original 0000:1297-30B1).

The physics step, then the bookkeeping that follows it, the position on the track with the
collisions, and the direction of the road for the next step. It leaves out what the original
does between a contact and the direction of the road (the call of 0000:C8D1, not studied)
and the branch taken when byte 0272 is 1.
"""
from indy500.field import cars as c
from indy500.physics.barriers import PREVIOUS_ALONG, PREVIOUS_LATERAL, collisions
from indy500.physics.controls import HOLD_SPEED, PIT_FLAGS
from indy500.physics.physics import physics_step
from indy500.core.car_state import ALONG_LAP, LATERAL
from indy500.track.track import track_direction
from indy500.core.car_state import DAMAGE_FLAGS, IMPACT, SPEED
from indy500.gameplay import effects
from indy500.core.fixed_math import SIGN, WORD

STALL_SPEED = 0x64
STALL_EVENT = 0x28


def after_motion(m):
    """2CCC-2D00: report a damaged car that has almost stopped; keep the old position."""
    events = []
    damage = m.data[DAMAGE_FLAGS]
    if m[SPEED] < STALL_SPEED and damage and (damage & 0x1F or not m.data[PIT_FLAGS] & 1):
        events.append(STALL_EVENT)
    m[PREVIOUS_ALONG], m[PREVIOUS_LATERAL] = m[ALONG_LAP], m[LATERAL]
    m[IMPACT] = 0
    return events


def after_collisions(m):
    """2FB0-2FBD: a contact switches the speed hold off."""
    if m[IMPACT]:
        m[HOLD_SPEED] = 0


PLAYER = 0x9A5A
LAP_START, LAP_BYTES, HALF_LAP = 6930, 39600, 19800


def impact_effect(m):
    """2FBE-300E: the arguments that the original gives to C8D1 after a contact of the player's car (None without a contact): the place
    along the track and the lateral place (times 16), the difference of the directions and of the lateral places, the colours of the
    car and the energy of the hit (`95F6`)."""
    energy = m[IMPACT]
    if not energy:
        return None
    lateral = (m[LATERAL] << 4) & WORD
    offset = (lateral - m[PLAYER + c.LATERAL]) & WORD
    along = (-((m[ALONG_LAP] - LAP_START) & WORD)) & WORD
    if along & SIGN:
        along = (along + LAP_BYTES) & WORD
    difference = ((m[PLAYER + c.ALONG] >> 1) - (along >> 1)) & WORD
    if not difference & SIGN:
        if difference >= 200:
            difference = (difference - HALF_LAP) & WORD
    elif difference <= (-200 & WORD):
        difference = (difference + HALF_LAP) & WORD
    return along, lateral, (difference & 0xFF) << 8, offset, m[PLAYER + c.COLOURS], energy


def world_step(m, keys, stack=None):
    """Advance the car by one step; return the calls the original makes along the way. With the stack segment of the game
    (`stack`) the effect of a contact (C8D1) is made too, where the original makes it, between the contact and the direction of the road."""
    calls = physics_step(m, keys)
    events = after_motion(m) + collisions(m)
    hit = impact_effect(m)
    after_collisions(m)
    if stack is not None and hit is not None:
        effects.effect(m, stack, *hit)
    track_direction(m, m[ALONG_LAP], m[LATERAL])
    return calls + [("event", number) for number in events]
