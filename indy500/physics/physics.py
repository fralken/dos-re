"""Rebuilt logic: one physics step of the player's car (original 0000:1297-2CCB).

The blocks rebuilt one by one, called in the order of the original, which runs them as one
straight stretch of code. It starts from the controls and ends with the new velocity,
heading and position. The track coordinates of the car, the limits and the walls are
handled by code that follows and is not part of the step.
"""
from indy500.physics.air import air_and_slope
from indy500.physics.controls import controls
from indy500.physics.engine import engine
from indy500.physics.motion import step as motion
from indy500.physics.suspension import suspension
from indy500.physics.tyre_forces import tyre_forces
from indy500.physics.tyres import tyres
from indy500.physics.wheel_slip import wheel_slip


def physics_step(m, keys):
    """Advance the car by one step with the given keys held.

    Return the calls the original makes along the way, as ("event", n) or ("panel", n).
    """
    calls = controls(m, keys)
    air_and_slope(m)
    calls += [("event", number) for number in tyres(m)]
    suspension(m)
    wheel_slip(m)
    calls += [("event", number) for number in engine(m)]
    tyre_forces(m)
    motion(m)
    return calls
