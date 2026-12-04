"""Rebuilt logic: forces at the four tyres (original 0000:26DC-2ABF).

Turns the slip of each wheel and the drive or brake demand into the two forces that the
motion step integrates, and computes the work done by each tyre. It works on game
variables in the data segment, so it is rebuilt as a function on a 64 KB data image.
Names are interpretations (see docs/indy500/notes.md).

Wheels are always in the order rear left, rear right, front left, front right; the arrays
hold one word per wheel.
"""
from indy500.core.fixed_math import length, polar, signed
from indy500.physics.motion import ACROSS_FORCE, ALONG_FORCE, MASS
from indy500.physics.wall_response import DAMAGE_FLAGS

WHEEL_ACROSS, WHEEL_ALONG = 0x9700, 0x96F8    # velocity of each wheel in its axes
VELOCITY_ANGLE, WHEEL_SPEED = 0x9610, 0x9618
ROLLING_RESISTANCE = 0x9728
GRIP, GRIP_COPY = 0x9730, 0x9748            # largest sideways force
BRAKE_FORCE = 0x9738                              # rear wheels at this point
DEMAND = 0x9740                             # along force asked of the wheel
SLIDE_LIMIT = 0x9750                        # per wheel factor, turned into the limit here
SLIDE_AMOUNT = 0x9640                       # magnitude of the sideways slip
WORK = 0x96EC                               # work done by each tyre in this step
LIMIT_BASE = (0x9654, 0x9678, 0x969C, 0x96C0)   # one word in each 36-byte wheel record
LOAD = (0x97BB, 0x97BD, 0x97B7, 0x97B9)         # per wheel factor of all forces
SHARE_ACROSS, SHARE_ALONG = 0x9770, 0x9772  # split of a sliding force
SIGN_ACROSS, SIGN_ALONG = 0x976C, 0x976E
REAR_BRAKE, DRIVE_PEDAL = 0x9774, 0x9776  # brake and drive inputs of the rear wheels
BRAKE = 0x9847
SQUEAL, SQUEAL_PEAK = 0x9860, 0x9861        # bytes
SURFACE_FLAGS = 0x9863                      # byte, bits 1 and 2: no sound from that wheel
SQUEAL_PLAYING, SQUEAL_STEP = 0xA87F, 0xA880
SOUND_SOURCE, SOUND_COPY = 0x985E, 0xA876
REVERSE, FIXED_REAR_FORCE = 0x9841, 0xFE0C
TILT_A, TILT_B = 0x960C, 0x960E
REAR_SQUEAL_LOW, REAR_SQUEAL_HIGH = 300, 4000
DRAG_LIMIT = 500


def absolute(value):
    """cwd / xor / sub: 0x8000 stays 0x8000."""
    return -signed(value) & 0xFFFF if value & 0x8000 else value


def negative_sign(value):
    """neg / cwd: 0xFFFF when the negated value has its top bit set."""
    return 0xFFFF if (-value & 0x8000) else 0


def apply_sign(value, mask):
    """xor / sub with a 0 or 0xFFFF mask."""
    return ((value ^ mask) - mask) & 0xFFFF


def share(part, total):
    """part / total as a 16-bit fraction, saturated at 0xFFFF."""
    return 0xFFFF if part >= total else (part << 16) // total


def split_slip(slip, stiffness):
    """Return (sideways share, along share, size of the slip) for one wheel."""
    total = length(slip, stiffness)
    return share(slip, total), share(stiffness, total), slip


def rear_slip(m, across, along):
    """43C5: rear wheel; may also set the loudness of the tyre squeal."""
    across, along = absolute(across), absolute(along)
    drive = m[REAR_BRAKE] | m[DRIVE_PEDAL]
    stiffness = (m[DRIVE_PEDAL] >> 1 | m[REAR_BRAKE]) >> 6
    if REAR_SQUEAL_LOW <= along < REAR_SQUEAL_HIGH and drive >= 0x4001:
        m.data[SQUEAL] = (drive - 0x4001) >> 8
        eighth = along >> 3
        if stiffness < eighth:
            m.data[SQUEAL] = (((stiffness << 16) // eighth) >> 1) >> 8
    return split_slip(across, stiffness)


def front_slip(m, across):
    """4438: front wheel."""
    return split_slip(absolute(across), m[BRAKE] >> 6)


def limit_forces(m, grip, demand, load, limit):
    """446D: keep the force inside what the tyre can give; return (across, along)."""
    if length(grip >> 1, demand >> 1) > limit:
        whole = (limit << 1) & 0xFFFF
        grip = min(grip, m[SHARE_ACROSS] * whole >> 16)
        demand = min(demand, m[SHARE_ALONG] * whole >> 16)
    return tuple(apply_sign((force * load << 1) >> 16 & 0xFFFF, m[sign])
                 for force, sign in ((grip, SIGN_ACROSS), (demand, SIGN_ALONG)))


def brake_rear(m, wheel):
    """Apply the brake to the demand of a rear wheel; return the sign of the result."""
    demand, brake = m[DEMAND + 2 * wheel], m[BRAKE_FORCE + 2 * wheel]
    sign = 0
    if m[WHEEL_ALONG + 2 * wheel] & 0x8000:
        demand += brake
    else:
        demand -= brake
        if demand < 0:
            demand, sign = -demand, 0xFFFF
    m[DEMAND + 2 * wheel] = demand
    return sign


def wheel_force(m, wheel, split):
    """Compute both forces of one wheel from the result of its slip routine."""
    at = 2 * wheel
    m[SHARE_ACROSS], m[SHARE_ALONG], m[SLIDE_AMOUNT + at] = split
    if wheel >= 2:
        m[SIGN_ALONG] = negative_sign(m[WHEEL_ALONG + at])
    m[GRIP_COPY + at] = m[GRIP + at]
    m[SIGN_ACROSS] = negative_sign(m[VELOCITY_ANGLE + at])
    m[ACROSS_FORCE + at], m[ALONG_FORCE + at] = limit_forces(
        m, m[GRIP + at], m[DEMAND + at], m[LOAD[wheel]], m[SLIDE_LIMIT + at])


def collect_squeal(m, wheel):
    if not m.data[SURFACE_FLAGS] & (1 << wheel):
        m.data[SQUEAL_PEAK] |= m.data[SQUEAL]


def grip_forces(m):
    """26DC-28A7: forces of the four wheels, and the tyre squeal."""
    m.data[SQUEAL_PEAK] = m.data[SQUEAL]
    m[SOUND_COPY] = m[SOUND_SOURCE]
    m[SIGN_ALONG] = brake_rear(m, 0)
    second_sign = brake_rear(m, 1)
    for wheel, base in enumerate(LIMIT_BASE):
        m[SLIDE_LIMIT + 2 * wheel] = (m[base] >> 1) * m[SLIDE_LIMIT + 2 * wheel] >> 16

    for wheel in (0, 1):
        split = rear_slip(m, m[WHEEL_ACROSS + 2 * wheel], m[WHEEL_ALONG + 2 * wheel])
        if wheel == 1:
            m[SIGN_ALONG] = second_sign
        wheel_force(m, wheel, split)
        collect_squeal(m, wheel)
    step = (m.data[SQUEAL_PEAK] - m.data[SQUEAL_PLAYING] + 3) >> 3
    m.data[SQUEAL_STEP] = step & 0xFF

    for wheel in (2, 3):
        wheel_force(m, wheel, front_slip(m, m[WHEEL_ACROSS + 2 * wheel]))


def resistance_and_work(m):
    """28A8-2A2F: add the rolling resistance and compute the work of each tyre."""
    if m[REVERSE] & 1:
        m[ALONG_FORCE] = m[ALONG_FORCE + 2] = FIXED_REAR_FORCE
    for wheel in range(4):
        at = 2 * wheel
        work = absolute(m[ALONG_FORCE + at]) * m[SLIDE_AMOUNT + at]
        resistance = ((m[ROLLING_RESISTANCE + at] << 1) & 0xFFFF) * m[LOAD[wheel]] >> 16
        slip = m[WHEEL_ALONG + at]
        # The resistance is added with the sign opposite to the slip along the wheel.
        m.add(ALONG_FORCE + at, apply_sign(resistance, 0 if slip & 0x8000 else 0xFFFF))
        # The original adds this product word by word and loses the carry between them.
        product = signed(absolute(slip)) * signed(resistance) & 0xFFFFFFFF
        low = (work + product) & 0xFFFF
        high = ((work >> 16) + (product >> 16)) & 0xFFFF
        work = high << 16 | low
        work +=signed(absolute(m[WHEEL_ACROSS + at])) * signed(absolute(m[ACROSS_FORCE + at]))
        m[WORK + at] = (work << 3) >> 16 & 0xFFFF


def damaged_wheels(m):
    """2A30-2ABF: a damaged wheel only drags, and tilts the car toward its corner."""
    for wheel, (tilt_a, tilt_b) in enumerate(((1, 1), (1, -1), (-1, 1), (-1, -1))):
        if not m.data[DAMAGE_FLAGS] & (1 << wheel):
            continue
        at = 2 * wheel
        drag = (m[WHEEL_SPEED + at] >> 2) * m[MASS]
        drag = DRAG_LIMIT if drag >> 24 else min(drag >> 8, DRAG_LIMIT)
        m[ALONG_FORCE + at], m[ACROSS_FORCE + at] = polar(-drag & 0xFFFF,
                                                          m[VELOCITY_ANGLE + at])
        m.add(TILT_A, 0xF5 * tilt_a)
        m.add(TILT_B, 0xF5 * tilt_b)


def tyre_forces(m):
    grip_forces(m)
    resistance_and_work(m)
    damaged_wheels(m)
