"""Rebuilt logic: motion of each wheel over the road, and brakes (original 0000:2142-2451).

Derives the velocity of the four wheels from the motion of the car, splits it along and
across each wheel, looks up the sideways grip for that slip angle, and applies rolling
resistance and brakes. It works on game variables in the data segment, so it is rebuilt as
a function on a 64 KB data image. Names are interpretations (see docs/indy500/notes.md).

Wheels are always in the order rear left, rear right, front left, front right.
"""
from indy500.core.fixed_math import angle_of, length, polar, signed
from indy500.sim.motion import MASS
from indy500.sim.tyre_forces import (BRAKE, BRAKE_FORCE, DEMAND, GRIP, LIMIT_BASE, REAR_BRAKE,
                         ROLLING_RESISTANCE, SOUND_SOURCE, SQUEAL, SQUEAL_PEAK,
                         SURFACE_FLAGS, VELOCITY_ANGLE, WHEEL_ACROSS, WHEEL_ALONG,
                         WHEEL_SPEED, absolute)
from indy500.sim.wall_response import HEADING, STEERING, VELOCITY_X, VELOCITY_Y, YAW_RATE

# Position of each wheel: direction from the centre relative to the heading, and the factor
# that turns the yaw rate into its speed around the centre.
WHEEL_PLACE = ((-0x5B50, 0x5699), (-0x24B0, 0x5699), (0x53D0, 0x7322), (0x2C30, 0x7322))
STOP_FACTOR, STOP_DIVISOR = 0x9726, 0x9632  # force that would stop a unit of velocity
ALONG, ACROSS, WHEEL_LIMIT = 0x96F4, 0x96F6, 0x96EA    # of the wheel being computed
REAR_AVERAGE = 0x9708
SLIP_SOUND = 0x9862                         # byte
GRIP_CURVE = 0x0962                         # words, one every 0x100 of slip angle
FRONT_SPEED = 0x983B
STEERING_CENTRING, STEERING_STEP = 0x9837, 0x9839   # see controls.py
SOUND_BASE = 0x2000
SLIDE_START, SLIDE_RANGE = 300, 0x52C
ANGLE_START, ANGLE_RANGE = 500, 0x4F6


def wheel_velocities(m):
    """2142-220D: velocity of each wheel = velocity of the car + rotation about the centre."""
    heading = m[HEADING]
    for wheel, (direction, arm) in enumerate(WHEEL_PLACE):
        turning = signed(m[YAW_RATE]) * arm >> 16 & 0xFFFF
        x, y = polar(turning, (heading + direction) & 0xFFFF)
        x = (x + m[VELOCITY_X]) & 0xFFFF
        y = (m[VELOCITY_Y] - y) & 0xFFFF
        angle = heading - angle_of(x, y)
        if wheel >= 2:                      # front wheels are turned by the steering
            angle += m[STEERING]
        m[VELOCITY_ANGLE + 2 * wheel] = angle
        m[WHEEL_SPEED + 2 * wheel] = length(x, y)


def stopping_force(m, velocity):
    """Force needed to cancel one velocity component of a wheel, saturated."""
    product = ((absolute(velocity) << 1) & 0xFFFF) * m[STOP_FACTOR]
    return 0xFFFF if product >> 24 else product >> 8 & 0xFFFF


def grip_for_angle(m, angle, limit):
    """Interpolate the grip curve (angle 0 to 0x4000) and scale it by the wheel limit."""
    at = GRIP_CURVE + 2 * (angle >> 8)
    low = m[at]
    difference = (m[at + 2] - low) & 0xFFFF
    falling = difference & 0x8000
    if falling:
        difference = -difference & 0xFFFF
    part = difference * (angle & 0xFF) >> 8 & 0xFFFF
    value = (low - part if falling else low + part) & 0xFFFF
    return value * limit >> 16


def wheel_on_road(m, speed, angle):
    """42F8: return (largest sideways force, force that would stop the rolling)."""
    along, across = polar(speed, angle)
    m[ALONG], m[ACROSS] = along, across
    limit = m[WHEEL_LIMIT]
    across_cap = stopping_force(m, across)
    along_cap = min(stopping_force(m, along), limit)
    slip = absolute(angle)
    if slip >= 0x4000:                      # rolling backwards: fold into 0..0x4000
        slip = (0x8000 - slip) & 0xFFFF
    if slip < ANGLE_START:
        m.data[SLIP_SOUND] = 0
    elif slip - ANGLE_START < ANGLE_RANGE:
        m.data[SLIP_SOUND] = (slip - ANGLE_START) // 10
    else:
        m.data[SLIP_SOUND] = 0x7F
    return min(grip_for_angle(m, slip, limit), across_cap), along_cap


def slide_sound(m, wheel, across):
    if m.data[SURFACE_FLAGS] & (1 << wheel):
        return
    excess = absolute(across) - SLIDE_START
    if excess < 0:
        return
    if wheel:                               # the original subtracts only for the first
        excess += SLIDE_START
    if excess < SLIDE_RANGE:                # only the low byte of excess / 4 is used
        m.data[SLIP_SOUND] = ((excess >> 2) & 0xFF) * m.data[SLIP_SOUND] >> 8
    m.data[SQUEAL] |= m.data[SLIP_SOUND]
    m.add(SOUND_SOURCE, (m[WHEEL_SPEED + 2 * wheel] >> 5) - 0x100)


def wheels_on_road(m):
    """220E-23A7: slip of the four wheels, their limits and the sound of sliding."""
    divisor = (m[STOP_DIVISOR] << 1) & 0xFFFF
    quotient = (m[MASS] << 15) // divisor
    if quotient > 0xFFFF:
        raise OverflowError("divide fault: quotient does not fit in 16 bits")
    m[STOP_FACTOR] = quotient
    m.data[SQUEAL] = m.data[SQUEAL_PEAK] = 0
    m[SOUND_SOURCE] = SOUND_BASE
    for wheel in range(4):
        at = 2 * wheel
        m[WHEEL_LIMIT] = m[LIMIT_BASE[wheel]]
        m[GRIP + at], m[BRAKE_FORCE + at] = wheel_on_road(
            m, m[WHEEL_SPEED + at], m[VELOCITY_ANGLE + at])
        m[WHEEL_ALONG + at] = m[ALONG]
        if wheel == 1:
            m[REAR_AVERAGE] = (signed(m[WHEEL_ALONG + 2]) >> 1) + (signed(m[WHEEL_ALONG]) >> 1)
        m[WHEEL_ACROSS + at] = m[ACROSS]
        slide_sound(m, wheel, m[ACROSS])


def speed_terms(m):
    """23A8-23E3: how fast the steering centres and turns, from the front wheel speed."""
    speed = ((m[WHEEL_SPEED + 6] + m[WHEEL_SPEED + 4]) & 0xFFFF) >> 1
    m[FRONT_SPEED] = speed

    def divide(dividend, divisor):
        divisor &= 0xFFFF
        if dividend >> 16 >= divisor:
            raise ZeroDivisionError("divide fault")
        return dividend // divisor

    first = divide(0x735B40, speed + 0xF3C) if speed >= 0x960 else speed >> 1
    m[STEERING_CENTRING] = first
    m[STEERING_STEP] = divide(0x18AE16, speed + 0x1F97) + first


def less_resistance(m, wheel):
    """Limit the rolling resistance to the stopping force; return what is left for brakes."""
    resistance, stop = ROLLING_RESISTANCE + 2 * wheel, m[BRAKE_FORCE + 2 * wheel]
    left = stop - m[resistance]
    if left < 0:
        m[resistance] = stop
        return 0
    return left


def brakes(m):
    """23E4-2451: rear brake forces and front brake demand from the brake pedal."""
    left = less_resistance(m, 0)
    m[REAR_BRAKE] = m[BRAKE] - (m[BRAKE] >> 2)      # the rear gets three quarters
    m[BRAKE_FORCE] = left * m[REAR_BRAKE] >> 16
    left = less_resistance(m, 1)
    m[BRAKE_FORCE + 2] = left * m[REAR_BRAKE] >> 16
    for wheel in (2, 3):
        left = less_resistance(m, wheel)
        m[DEMAND + 2 * wheel] = left * m[BRAKE] >> 16


def wheel_slip(m):
    wheel_velocities(m)
    wheels_on_road(m)
    speed_terms(m)
    brakes(m)
