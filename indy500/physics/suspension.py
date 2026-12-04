"""Rebuilt logic: road surface under the wheels, suspension and wheel loads (0000:1D1E-2141).

Places the four wheels on the track, looks at the surface under each (grass, kerbs, bumps),
moves the weight between the wheels according to the forces on the car, and derives body
tilt, wheel loads and wheel angles. It works on game variables in the data segment, so it
is rebuilt as a function on a 64 KB data image. Names are interpretations (see
docs/indy500/notes.md).

Wheels are always in the order rear left, rear right, front left, front right.
"""
from indy500.core.car_state import ALONG_LAP, LATERAL, TRACK_ANGLE
from indy500.core.fixed_math import cos_sin, signed
from indy500.physics.motion import TOTAL_ACROSS, TOTAL_ALONG, divide
from indy500.physics.tyre_forces import LOAD, ROLLING_RESISTANCE, SLIDE_LIMIT, SURFACE_FLAGS
from indy500.core.car_state import HEADING

WHEEL_ALONG_LAP, WHEEL_LATERAL = 0x9758, 0x9760
BUMP_PHASE, BUMP_TABLE = 0x97B5, 0x09E6          # table: 256 words
GRASS_GRIP, GRASS_DRAG = 0x6666, 0x8F5
HEIGHT, HEIGHT_CHANGE = 0x97D3, 0x97CB           # of the surface under each wheel
CHANGE_SUMS = ((0x97DB, (0, 2)), (0x97DD, (1, 3)), (0x97DF, (2, 3)), (0x97E1, (0, 1)))
BASE_LOAD = 0x9634                               # per wheel, before transfers
# Weight transfers: front and rear (sideways), left and right (lengthwise).
FRONT_ROLL, REAR_ROLL, LEFT_PITCH, RIGHT_PITCH = 0x97C3, 0x97C5, 0x97C7, 0x97C9
ROLL, PITCH = 0x97BF, 0x97C1                     # sums of the transfers
ROLL_SPLIT, PITCH_SPLIT = 0x981B, 0x981D
ROLL_DAMPING, PITCH_DAMPING = 0x981F, 0x9821
TILT_PITCH, TILT_ROLL = 0x960C, 0x960E           # body tilt
WHEEL_ANGLE, WHEEL_ANGLE_BASE = 0x97E3, 0x97EB   # base: every second word
SPRING = (0x980A, 0x980F, 0x97FE, 0x9803)        # divisors, one per wheel
GAUGE = 0x959A                                   # two bytes


def shift_right(value, places=1):
    """sar on a 16-bit word, returned as a signed number."""
    return signed(value) >> places


def place_wheels(m):
    """1D1E-1DAC: position of each wheel along and across the track."""
    cosine, sine = cos_sin((m[HEADING] - m[TRACK_ANGLE]) & 0xFFFF)
    c, s = cosine >> 9, sine >> 9
    half_c, half_s = c >> 1, s >> 1
    along = (-(half_s + c) >> 1, (half_s - c) >> 1, (c - half_s) >> 1, (half_s + c) >> 1)
    across = (s - half_c, half_c + s, -(half_c + s), half_c - s)
    for wheel in range(4):
        m[WHEEL_ALONG_LAP + 2 * wheel] = along[wheel] + m[ALONG_LAP]
        m[WHEEL_LATERAL + 2 * wheel] = across[wheel] + m[LATERAL]


def kerb_before(along, across):
    """Stretches before 26ACh: the original adds in turn until an addition carries."""
    a = (along - 0x26AC) & 0xFFFF
    for add, test in ((0x15E, lambda a: across < 0x85),
                      (0x136, lambda a: False),
                      (0x12C, lambda a: ((a >> 2) + 0xE1) < across),
                      (0x16BC, lambda a: 0xE1 < across),
                      (0x12C, lambda a: ((0x12C - (a >> 2)) & 0xFFFF) < across)):
        a += add
        if a > 0xFFFF:
            return test(a & 0xFFFF)
    return False


def off_track(along, across):
    """420A, first part: is this point of the track on grass or a kerb? across is >= 0."""
    if across >= 0x128 or along >= 0x92F4:
        return False
    if along >= 0x289B:
        a = along - 0x4D58
        if 0 <= a < 0x5A0:
            return across < (a >> 4) + 0xD2
        if 0x5A0 <= a < 0x210C:
            return across < 0x128
        if 0x210C <= a < 0x26AC:
            return across < ((0x26AC - a) >> 4) + 0xD2
        if a >= 0x4308:
            return across < (0xD2 - (a - 0x4308) * 0xD2 // 0x294) & 0xFFFF
        return across < 0xD2
    if along >= 0x26AC:
        return across < (along - 0x26AC) * 0x4D // 0x1EF + 0x85
    return kerb_before(along, across)


def surface(m, along, across):
    """420A: return (off the asphalt, height of the surface) at a point of the track."""
    m[BUMP_PHASE] = along
    across = 0 if across & 0x8000 else across
    if off_track(along, across):
        return True, m[BUMP_TABLE + 2 * ((across + along) & 0xFF)]
    if across < 0xF0:
        return False, 0xFF80 if along & 0x80 else 0x0080
    return False, 0


def road_surface(m):
    """1DAD-1E71: grass takes grip away and adds drag; note how the height changed."""
    m.data[SURFACE_FLAGS] = 0
    for wheel in range(4):
        at = 2 * wheel
        off, height = surface(m, m[WHEEL_ALONG_LAP + at], m[WHEEL_LATERAL + at])
        if off:
            m.data[SURFACE_FLAGS] |= 1 << wheel
            m[SLIDE_LIMIT + at] = m[SLIDE_LIMIT + at] * GRASS_GRIP >> 16
            m.add(ROLLING_RESISTANCE + at, GRASS_DRAG)
        m[HEIGHT_CHANGE + at] = height - m[HEIGHT + at]
        m[HEIGHT + at] = height


def bumps(m):
    """1E72-1EA9: a change of height presses on the wheel."""
    for wheel in range(4):
        m.add(BASE_LOAD + 2 * wheel, m[HEIGHT_CHANGE + 2 * wheel])
    for total, wheels in CHANGE_SUMS:
        m[total] = sum(m[HEIGHT_CHANGE + 2 * wheel] for wheel in wheels)


def fraction(a, b):
    """imul, shift left once, keep the high word."""
    return (signed(a) * signed(b) << 1) >> 16 & 0xFFFF


def transfer(m, force, divisor, damping, split, first, second, total):
    """Move the two weight transfers of one axis toward what the force asks for."""
    change = (divide(signed(force), divisor) - m[total]) & 0xFFFF
    damped = (change - fraction(m[damping], change)) & 0xFFFF
    change = fraction(m[damping], change)
    share = ((m[split] >> 1) + 0x3FFF) & 0xFFFF
    m.add(first, fraction(share, change))
    m.add(second, fraction(share, damped))
    m[total] = m[first] + m[second]


def weight_transfer(m):
    """1EAA-1FBD: transfers from the forces, and the tilt of the body that follows.

    Return the parts of the two tilts that come from the transfers alone.
    """
    transfer(m, m[TOTAL_ACROSS], 5, ROLL_DAMPING, ROLL_SPLIT, FRONT_ROLL, REAR_ROLL, ROLL)
    roll_part = divide(signed(m[ROLL]) << 11, m[ROLL_SPLIT])
    m[TILT_ROLL] = roll_part + divide(signed(m[0x97DD] - m[0x97DB]) << 9,
                                      0x8FFF - m[ROLL_SPLIT])
    transfer(m, m[TOTAL_ALONG], 8, PITCH_DAMPING, PITCH_SPLIT, LEFT_PITCH, RIGHT_PITCH, PITCH)
    pitch_part = divide((signed(m[PITCH]) << 11) * 3, m[PITCH_SPLIT])
    m[TILT_PITCH] = pitch_part + divide(signed(m[0x97DF] - m[0x97E1]) << 11,
                                        0x8FFF - m[PITCH_SPLIT])
    return roll_part, pitch_part


def wheel_loads(m):
    """1FBE-2005: load on each wheel, never negative."""
    for wheel, (roll, roll_sign, pitch, pitch_sign) in enumerate((
            (REAR_ROLL, 1, LEFT_PITCH, 1), (REAR_ROLL, -1, RIGHT_PITCH, 1),
            (FRONT_ROLL, 1, LEFT_PITCH, -1), (FRONT_ROLL, -1, RIGHT_PITCH, -1))):
        load = (m[BASE_LOAD + 2 * wheel] + roll_sign * m[roll]
                + pitch_sign * m[pitch]) & 0xFFFF
        m[LOAD[wheel]] = 0 if load & 0x8000 else load


def settle(m):
    """2006-2053: every transfer loses one unit toward zero."""
    for value in (FRONT_ROLL, REAR_ROLL, LEFT_PITCH, RIGHT_PITCH):
        if m[value]:
            m.add(value, 1 if m[value] & 0x8000 else -1)
    m[ROLL] = m[FRONT_ROLL] + m[REAR_ROLL]
    m[PITCH] = m[LEFT_PITCH] + m[RIGHT_PITCH]


def wheel_angles(m, roll_part, pitch_part):
    """2054-2141: how far each wheel is compressed, and its angle (perhaps camber)."""
    difference = signed(roll_part - pitch_part) >> 1        # used by the left wheels
    total = signed(roll_part + pitch_part) >> 1             # used by the right wheels
    travel = []
    for wheel in range(4):
        spring = signed(divide(signed(m[BASE_LOAD + 2 * wheel] - 0x3E8), m[SPRING[wheel]]))
        if wheel % 2 == 0:
            value = (0x100 - difference - spring) & 0xFFFF
        else:
            value = (total - spring + 0x100) & 0xFFFF
        travel.append(0 if value & 0x8000 else min(value, 0x23E))
    for wheel, value in enumerate(travel):
        m[WHEEL_ANGLE + 2 * wheel] = value
    m.data[GAUGE] = (travel[2] << 3) >> 8 & 0xFF
    m.data[GAUGE + 1] = (travel[3] << 3) >> 8 & 0xFF
    for wheel, sign in enumerate((1, -1, 1, -1)):
        m.add(WHEEL_ANGLE + 2 * wheel,
              m[WHEEL_ANGLE_BASE + 4 * wheel] + sign * m[TILT_ROLL])


def suspension(m):
    place_wheels(m)
    road_surface(m)
    bumps(m)
    roll_part, pitch_part = weight_transfer(m)
    wheel_loads(m)
    settle(m)
    wheel_angles(m, roll_part, pitch_part)
