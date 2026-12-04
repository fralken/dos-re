"""Rebuilt logic: one step of the player's car on the track (original 0000:1297-30B1).

The physics step, then the bookkeeping that follows it, the position on the track with the
collisions, and the direction of the road for the next step. It leaves out what the original
does between a contact and the direction of the road (the call of 0000:C8D1, not studied)
and the branch taken when byte 0272 is 1.
"""
from indy500.physics.barriers import PREVIOUS_ALONG, PREVIOUS_LATERAL, collisions
from indy500.physics.controls import HOLD_SPEED, PIT_FLAGS
from indy500.physics.physics import physics_step
from indy500.physics.suspension import ALONG_LAP, LATERAL
from indy500.track.track import track_direction
from indy500.physics.wall_response import DAMAGE_FLAGS, IMPACT, SPEED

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
LAP_START, LAP_BYTES, HALF_LAP = 0x1B12, 0x9AB0, 0x4D58


def impact_effect(m):
    """2FBE-300E: the arguments that the original gives to C8D1 after a contact of the player's car (None without a contact): the place
    along the track and the lateral place (times 16), the difference of the directions and of the lateral places, the colours of the
    car and the energy of the hit (`95F6`)."""
    energy = m[IMPACT]
    if not energy:
        return None
    lateral = (m[0x9594] << 4) & 0xFFFF
    offset = (lateral - m[PLAYER + 8]) & 0xFFFF
    along = (-((m[0x9592] - LAP_START) & 0xFFFF)) & 0xFFFF
    if along & 0x8000:
        along = (along + LAP_BYTES) & 0xFFFF
    difference = ((m[PLAYER + 6] >> 1) - (along >> 1)) & 0xFFFF
    if not difference & 0x8000:
        if difference >= 0xC8:
            difference = (difference - HALF_LAP) & 0xFFFF
    elif difference <= 0xFF38:
        difference = (difference + HALF_LAP) & 0xFFFF
    return along, lateral, (difference & 0xFF) << 8, offset, m[PLAYER + 0x19], energy


def world_step(m, keys, stack=None):
    """Advance the car by one step; return the calls the original makes along the way. With the stack segment of the game
    (`stack`) the effect of a contact (C8D1) is made too, where the original makes it, between the contact and the direction of the road."""
    calls = physics_step(m, keys)
    events = after_motion(m) + collisions(m)
    hit = impact_effect(m)
    after_collisions(m)
    if stack is not None and hit is not None:
        from indy500.sim import effects
        effects.effect(m, stack, *hit)
    track_direction(m, m[ALONG_LAP], m[LATERAL])
    return calls + [("event", number) for number in events]
