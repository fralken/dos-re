"""Rebuilt logic: rigid body step of the car (original 0000:2AC0-2CCB).

Takes the four tyre forces and updates velocity, yaw rate, heading and position. It works
on game variables in the data segment, so it is rebuilt as a function on a 64 KB data
image. Names are interpretations (see docs/indy500/notes.md).
"""
from indy500.core.fixed_math import angle_of, cos_sin, length, signed
from indy500.sim.wall_response import (HEADING, MOVE_X, MOVE_Y, SPEED, STEERING, VELOCITY_ANGLE,
                           VELOCITY_X, VELOCITY_Y, X, X_FRACTION, Y, Y_FRACTION, YAW_RATE)

# Four words each, in the order rear left, rear right, front left, front right.
ALONG_FORCE, ACROSS_FORCE = 0x970A, 0x9716
LEFT_ALONG, RIGHT_ALONG, TOTAL_ALONG = 0x9712, 0x9714, 0x9722
REAR_ACROSS, FRONT_ACROSS, TOTAL_ACROSS = 0x971E, 0x9720, 0x9724
MASS, REAR_ARM, FRONT_ARM, HALF_TRACK = 0x9823, 0x9825, 0x9827, 0x9829
PREVIOUS_YAW_RATE, FOURTH_WHEEL_STATE = 0x960A, 0x96FE
DAMPING_SPEED = 1000        # below this speed a reversal of the yaw rate is halved
DEAD_ZONE = 12              # velocities and speeds this small are treated as standstill


def scaled(product):
    """Fraction multiply: the original shifts the 32-bit product left twice, keeps the top."""
    return (product << 2) >> 16 & 0xFFFF


def divide(dividend, divisor):
    """16-bit idiv of a 32-bit value: truncates toward zero, faults when it cannot fit."""
    dividend &= 0xFFFFFFFF
    if dividend & 0x80000000:
        dividend -= 1 << 32
    divisor = signed(divisor)
    if divisor == 0:
        raise ZeroDivisionError
    quotient = abs(dividend) // abs(divisor)
    if (dividend < 0) != (divisor < 0):
        quotient = -quotient
    if not -0x8000 <= quotient <= 0x7FFF:
        raise OverflowError("divide fault: quotient does not fit in 16 bits")
    return quotient & 0xFFFF


def step(m):
    """Advance the car by one physics step from the forces already stored in m."""
    # 1. Turn the front wheel forces from the wheel axes to the car axes.
    cosine, sine = cos_sin(m[STEERING])
    for wheel in (2, 3):
        along_at, across_at = ALONG_FORCE + 2 * wheel, ACROSS_FORCE + 2 * wheel
        along, across = signed(m[along_at]), signed(m[across_at])
        m[along_at] = scaled(along * cosine + across * sine)
        m[across_at] = scaled(across * cosine - along * sine)

    # 2. Sums by side and by axle.
    rear_left, rear_right, front_left, front_right = (m[ALONG_FORCE + 2 * i] for i in range(4))
    m[LEFT_ALONG] = rear_left + front_left
    m[RIGHT_ALONG] = rear_right + front_right
    m[TOTAL_ALONG] = m[LEFT_ALONG] + m[RIGHT_ALONG]
    m[REAR_ACROSS] = m[ACROSS_FORCE] + m[ACROSS_FORCE + 2]
    m[FRONT_ACROSS] = m[ACROSS_FORCE + 4] + m[ACROSS_FORCE + 6]
    m[TOTAL_ACROSS] = m[REAR_ACROSS] + m[FRONT_ACROSS]

    # 3. Acceleration: rotate the total force by the heading, times 256, over the mass.
    cosine, sine = cos_sin(m[HEADING])
    along, across = signed(m[TOTAL_ALONG]), signed(m[TOTAL_ACROSS])
    force_x = signed(scaled(along * cosine) + scaled(across * sine))
    force_y = signed(scaled(across * cosine) - scaled(along * sine))
    m.add(VELOCITY_X, divide(force_x << 8, m[MASS]))
    m.add(VELOCITY_Y, divide(force_y << 8, m[MASS]))

    # 4. Yaw acceleration from the torque of the axles and of the two sides.
    torque = (signed(m[REAR_ACROSS]) * signed(m[REAR_ARM])
              - signed(m[FRONT_ACROSS]) * signed(m[FRONT_ARM])
              + signed(m[RIGHT_ALONG] - m[LEFT_ALONG]) * signed(m[HALF_TRACK]))
    m.add(YAW_RATE, divide(torque, m[MASS]))
    if m[SPEED] < DAMPING_SPEED and (m[YAW_RATE] ^ m[PREVIOUS_YAW_RATE]) & 0x8000:
        change = signed(m[YAW_RATE] - m[PREVIOUS_YAW_RATE] + 1) >> 1
        m[YAW_RATE] = change + m[PREVIOUS_YAW_RATE]
    m.add(HEADING, m[YAW_RATE])

    # 5. Position: 24-bit coordinates advance by twice the velocity.
    old_x, old_y = m[X], m[Y]
    for velocity, low in ((VELOCITY_X, X_FRACTION), (VELOCITY_Y, Y_FRACTION)):
        v = signed(m[velocity])
        if abs(v) > DEAD_ZONE:
            position = m[low] | m.data[low + 2] << 16
            position += ((v << 1) & 0xFFFF) + (0xFF0000 if v < 0 else 0)
            m[low] = position
            m.data[low + 2] = position >> 16 & 0xFF
    m[VELOCITY_ANGLE] = angle_of(m[VELOCITY_X], m[VELOCITY_Y])
    m[SPEED] = length(m[VELOCITY_X], m[VELOCITY_Y])
    if signed(m[SPEED]) <= DEAD_ZONE:
        m[FOURTH_WHEEL_STATE] = 0

    # 6. Movement of this step (from the new position back to the old one).
    m[MOVE_X] = old_x - m[X]
    m[MOVE_Y] = old_y - m[Y]

    # 7. Velocities and yaw rate lose one unit per step.
    for value in (VELOCITY_X, VELOCITY_Y, YAW_RATE):
        if m[value]:
            m.add(value, 1 if m[value] & 0x8000 else -1)
    m[PREVIOUS_YAW_RATE] = m[YAW_RATE]
