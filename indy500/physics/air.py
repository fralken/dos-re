"""Rebuilt logic: weight, slope of the road and air forces (original 0000:14C9-1645).

Gravity on the slope of the road pushes the car, its weight is shared between the axles,
air adds downforce, drag and a turning moment that grow with the square of the speed, and
the grip factor of each wheel is derived from its load. It works on game variables in the
data segment, so it is rebuilt as a function on a 64 KB data image. Names are
interpretations (see docs/indy500/notes.md).

Wheels are always in the order rear left, rear right, front left, front right.
"""
from indy500.core.fixed_math import cos_sin, polar, signed
from indy500.physics.motion import MASS
from indy500.physics.suspension import BASE_LOAD
from indy500.core.car_state import TRACK_ANGLE
from indy500.physics.tyre_forces import LOAD, SLIDE_LIMIT
from indy500.physics.tyres import idiv
from indy500.core.car_state import HEADING, SPEED, VELOCITY_ANGLE, VELOCITY_X, VELOCITY_Y, YAW_RATE
from indy500.physics.wheel_slip import STOP_DIVISOR

GRAVITY = 0x6E
SLOPE_ALONG, SLOPE_ACROSS = 0x95CC, 0x95CE          # angles of the road under the car
PULL_ACROSS, PULL_ALONG = 0x9620, 0x9622            # of gravity on that slope
WEIGHT = STOP_DIVISOR                               # weight plus twice the downforce
REAR_SHARE = 0x999A                                 # 0.6 of the weight
AIR_SPEED, AIR_ANGLE = 0x9624, 0x9626               # copies of speed and velocity angle
DRAG = 0x9628
BODY_DRAG = 0x25E4
REAR_DOWNFORCE, FRONT_DOWNFORCE = 0x962A, 0x962E    # factors
YAW_FACTOR = 0x982B
FULL_LOAD = 0x2D41                                  # load plus LOAD_BIAS with no grip left
LOAD_BIAS = 0x2BC


def scale(value, factor):
    """imul, shift left twice, keep the high word."""
    return (signed(value) * signed(factor) << 2) >> 16 & 0xFFFF


def slope(m):
    """14C9-14F8 and 1525-156F: gravity along the slope changes the velocity."""
    across = scale(GRAVITY, cos_sin(m[SLOPE_ACROSS])[1])
    along = scale(GRAVITY, cos_sin(m[SLOPE_ALONG])[1])
    m[PULL_ACROSS], m[PULL_ALONG] = across, along
    cosine, sine = cos_sin(m[TRACK_ANGLE])
    m.add(VELOCITY_Y, scale(along, sine) - scale(across, cosine))
    m.add(VELOCITY_X, -(scale(across, sine) + scale(along, cosine)))


def weight(m):
    """14F9-1524: share the weight between the wheels, 60% on the rear axle."""
    total = signed(m[MASS]) * GRAVITY >> 8 & 0xFFFF
    m[WEIGHT] = total
    rear = total * REAR_SHARE >> 16
    front = (total - rear) >> 1
    rear >>= 1
    for wheel, load in enumerate((rear, rear, front, front)):
        m[BASE_LOAD + 2 * wheel] = load


def downforce(m, squared, factor, forward, wheels):
    """One wing: add its drag and press down on its two wheels."""
    lift = squared * m[factor] >> 16
    m.add(DRAG, lift)
    part = ((lift << 2) + (lift >> 1)) & 0xFFFF
    force = part * forward >> 16
    for wheel in wheels:
        m.add(BASE_LOAD + 2 * wheel, force)
    m.add(WEIGHT, force << 1)


def air(m):
    """1570-1621: downforce and drag, and the moment when the car moves sideways."""
    m[AIR_SPEED], m[AIR_ANGLE] = m[SPEED], m[VELOCITY_ANGLE]
    cosine, sine = cos_sin((m[HEADING] - m[AIR_ANGLE]) & 0xFFFF)
    forward = (max(cosine, 0) << 1) & 0xFFFF         # no downforce going backwards
    squared = m[AIR_SPEED] * m[AIR_SPEED] >> 16
    m[DRAG] = squared * BODY_DRAG >> 16
    downforce(m, squared, REAR_DOWNFORCE, forward, (0, 1))
    downforce(m, squared, FRONT_DOWNFORCE, forward, (2, 3))
    moment = scale(-m[DRAG] & 0xFFFF, sine)
    m.add(YAW_RATE, idiv(signed(moment) * signed(m[YAW_FACTOR]), m[MASS]))
    slowing = idiv(m[DRAG] << 8, m[MASS])
    x, y = polar(slowing, m[AIR_ANGLE])
    m.add(VELOCITY_X, -x)
    m.add(VELOCITY_Y, y)


def grip_for_load(load):
    """44BD: grip factor of a wheel, falling with the square of its load."""
    x = (load + LOAD_BIAS) & 0xFFFF
    if x >= FULL_LOAD:
        return 0
    return 0xFFFF - ((x * x << 4) >> 16)


def air_and_slope(m):
    slope(m)
    weight(m)
    air(m)
    for wheel in range(4):
        m[SLIDE_LIMIT + 2 * wheel] = grip_for_load(m[LOAD[wheel]])
