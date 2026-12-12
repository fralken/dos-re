"""Rebuilt logic: road surface under the wheels, suspension and wheel loads (0000:1D1E-2141).

Places the four wheels on the track, looks at the surface under each (grass, kerbs, bumps),
moves the weight between the wheels according to the forces on the car, and derives body
tilt, wheel loads and wheel angles. It works on game variables in the data segment, so it
is rebuilt as a function on a 64 KB data image. Names are interpretations (see
docs/README.md).

Wheels are always in the order rear left, rear right, front left, front right.
"""
from indy500.core.car_state import ALONG_LAP, LATERAL, TRACK_ANGLE
from indy500.core.fixed_math import SIGN, WORD, cos_sin, signed
from indy500.physics.motion import TOTAL_ACROSS, TOTAL_ALONG, divide
from indy500.physics.tyre_forces import LOAD, ROLLING_RESISTANCE, SLIDE_LIMIT, SURFACE_FLAGS
from indy500.core.car_state import HEADING

WHEEL_ALONG_LAP, WHEEL_LATERAL = 0x9758, 0x9760
BUMP_PHASE, BUMP_TABLE = 0x97B5, 0x09E6          # table: 256 words
GRASS_GRIP, GRASS_DRAG = 26214, 2293
HEIGHT, HEIGHT_CHANGE = 0x97D3, 0x97CB           # of the surface under each wheel
SUM_A, SUM_B, SUM_C, SUM_D = 0x97DB, 0x97DD, 0x97DF, 0x97E1       # sums of the changes of height of two wheels
CHANGE_SUMS = ((SUM_A, (0, 2)), (SUM_B, (1, 3)), (SUM_C, (2, 3)), (SUM_D, (0, 1)))
BASE_LOAD = 0x9634                               # per wheel, before transfers
# Weight transfers: front and rear (sideways), left and right (lengthwise).
FRONT_ROLL, REAR_ROLL, LEFT_PITCH, RIGHT_PITCH = 0x97C3, 0x97C5, 0x97C7, 0x97C9
ROLL, PITCH = 0x97BF, 0x97C1                     # sums of the transfers
ROLL_SPLIT, PITCH_SPLIT = 0x981B, 0x981D
ROLL_DAMPING, PITCH_DAMPING = 0x981F, 0x9821
TILT_PITCH, TILT_ROLL = 0x960C, 0x960E           # body tilt
WHEEL_ANGLE, WHEEL_ANGLE_BASE = 0x97E3, 0x97EB   # base: every second word
SPRING = (0x980A, 0x980F, 0x97FE, 0x9803)        # divisors, one per wheel
TYRE_ROWS = 0x959A                               # two bytes: the travel of the wheels 2 and 3, the rows of the tyres of the cockpit


def shift_right(value, places=1):
    """sar on a 16-bit word, returned as a signed number."""
    return signed(value) >> places


def place_wheels(m):
    """1D1E-1DAC: position of each wheel along and across the track."""
    cosine, sine = cos_sin((m[HEADING] - m[TRACK_ANGLE]) & WORD)
    c, s = cosine >> 9, sine >> 9
    half_c, half_s = c >> 1, s >> 1
    along = (-(half_s + c) >> 1, (half_s - c) >> 1, (c - half_s) >> 1, (half_s + c) >> 1)
    across = (s - half_c, half_c + s, -(half_c + s), half_c - s)
    for wheel in range(4):
        m[WHEEL_ALONG_LAP + 2 * wheel] = along[wheel] + m[ALONG_LAP]
        m[WHEEL_LATERAL + 2 * wheel] = across[wheel] + m[LATERAL]


def kerb_before(along, across):
    """Stretches before 26ACh: the original adds in turn until an addition carries."""
    a = (along - 9900) & WORD
    for add, test in ((350, lambda a: across < 133),
                      (310, lambda a: False),
                      (300, lambda a: ((a >> 2) + 225) < across),
                      (5820, lambda a: 225 < across),
                      (300, lambda a: ((300 - (a >> 2)) & WORD) < across)):
        a += add
        if a > WORD:
            return test(a & WORD)
    return False


def off_track(along, across):
    """420A, first part: is this point of the track on grass or a kerb? across is >= 0."""
    if across >= 296 or along >= 0x92F4:
        return False
    if along >= 10395:
        a = along - 19800
        if 0 <= a < 1440:
            return across < (a >> 4) + 210
        if 1440 <= a < 8460:
            return across < 296
        if 8460 <= a < 9900:
            return across < ((9900 - a) >> 4) + 210
        if a >= 17160:
            return across < (210 - (a - 17160) * 210 // 660) & WORD
        return across < 210
    if along >= 9900:
        return across < (along - 9900) * 77 // 495 + 133
    return kerb_before(along, across)


def surface(m, along, across):
    """420A: return (off the asphalt, height of the surface) at a point of the track."""
    m[BUMP_PHASE] = along
    across = 0 if across & SIGN else across
    if off_track(along, across):
        return True, m[BUMP_TABLE + 2 * ((across + along) & 0xFF)]
    if across < 240:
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
    return (signed(a) * signed(b) << 1) >> 16 & WORD


def transfer(m, force, divisor, damping, split, first, second, total):
    """Move the two weight transfers of one axis toward what the force asks for."""
    change = (divide(signed(force), divisor) - m[total]) & WORD
    damped = (change - fraction(m[damping], change)) & WORD
    change = fraction(m[damping], change)
    share = ((m[split] >> 1) + 16383) & WORD
    m.add(first, fraction(share, change))
    m.add(second, fraction(share, damped))
    m[total] = m[first] + m[second]


def weight_transfer(m):
    """1EAA-1FBD: transfers from the forces, and the tilt of the body that follows.

    Return the parts of the two tilts that come from the transfers alone.
    """
    transfer(m, m[TOTAL_ACROSS], 5, ROLL_DAMPING, ROLL_SPLIT, FRONT_ROLL, REAR_ROLL, ROLL)
    roll_part = divide(signed(m[ROLL]) << 11, m[ROLL_SPLIT])
    m[TILT_ROLL] = roll_part + divide(signed(m[SUM_B] - m[SUM_A]) << 9,
                                      0x8FFF - m[ROLL_SPLIT])
    transfer(m, m[TOTAL_ALONG], 8, PITCH_DAMPING, PITCH_SPLIT, LEFT_PITCH, RIGHT_PITCH, PITCH)
    pitch_part = divide((signed(m[PITCH]) << 11) * 3, m[PITCH_SPLIT])
    m[TILT_PITCH] = pitch_part + divide(signed(m[SUM_C] - m[SUM_D]) << 11,
                                        0x8FFF - m[PITCH_SPLIT])
    return roll_part, pitch_part


def wheel_loads(m):
    """1FBE-2005: load on each wheel, never negative."""
    for wheel, (roll, roll_sign, pitch, pitch_sign) in enumerate((
            (REAR_ROLL, 1, LEFT_PITCH, 1), (REAR_ROLL, -1, RIGHT_PITCH, 1),
            (FRONT_ROLL, 1, LEFT_PITCH, -1), (FRONT_ROLL, -1, RIGHT_PITCH, -1))):
        load = (m[BASE_LOAD + 2 * wheel] + roll_sign * m[roll]
                + pitch_sign * m[pitch]) & WORD
        m[LOAD[wheel]] = 0 if load & SIGN else load


def settle(m):
    """2006-2053: every transfer loses one unit toward zero."""
    for value in (FRONT_ROLL, REAR_ROLL, LEFT_PITCH, RIGHT_PITCH):
        if m[value]:
            m.add(value, 1 if m[value] & SIGN else -1)
    m[ROLL] = m[FRONT_ROLL] + m[REAR_ROLL]
    m[PITCH] = m[LEFT_PITCH] + m[RIGHT_PITCH]


def wheel_angles(m, roll_part, pitch_part):
    """2054-2141: how far each wheel is compressed, and its angle (perhaps camber)."""
    difference = signed(roll_part - pitch_part) >> 1        # used by the left wheels
    total = signed(roll_part + pitch_part) >> 1             # used by the right wheels
    travel = []
    for wheel in range(4):
        spring = signed(divide(signed(m[BASE_LOAD + 2 * wheel] - 1000), m[SPRING[wheel]]))
        if wheel % 2 == 0:
            value = (256 - difference - spring) & WORD
        else:
            value = (total - spring + 256) & WORD
        travel.append(0 if value & SIGN else min(value, 574))
    for wheel, value in enumerate(travel):
        m[WHEEL_ANGLE + 2 * wheel] = value
    m.data[TYRE_ROWS] = (travel[2] << 3) >> 8 & 0xFF
    m.data[TYRE_ROWS + 1] = (travel[3] << 3) >> 8 & 0xFF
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
