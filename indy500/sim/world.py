"""Rebuilt logic: one step of the player's car on the track (original 0000:1297-30B1).

The physics step, then the bookkeeping that follows it, the position on the track with the
collisions, and the direction of the road for the next step. It leaves out what the original
does between a contact and the direction of the road (the call of 0000:C8D1, not studied)
and the branch taken when byte 0272 is 1.
"""
from indy500.sim.barriers import PREVIOUS_ALONG, PREVIOUS_LATERAL, collisions
from indy500.sim.controls import HOLD_SPEED, PIT_FLAGS
from indy500.sim.physics import physics_step
from indy500.sim.suspension import ALONG_LAP, LATERAL
from indy500.sim.track import track_direction
from indy500.sim.wall_response import DAMAGE_FLAGS, IMPACT, SPEED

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


def world_step(m, keys):
    """Advance the car by one step; return the calls the original makes along the way."""
    calls = physics_step(m, keys)
    events = after_motion(m) + collisions(m)
    after_collisions(m)
    track_direction(m, m[ALONG_LAP], m[LATERAL])
    return calls + [("event", number) for number in events]
