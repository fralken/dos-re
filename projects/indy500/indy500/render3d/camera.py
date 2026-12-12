"""The camera (607C, with the sines and cosines of 4955): the matrix of the view from the position and the angles, and the record of the camera of the player's car."""
from indy500.core.fixed_math import WORD, signed

# Variables of the data segment. The camera block 9922-9952 holds the camera position and angles, the sines and cosines kept while the matrix is
# made, four products of them, the matrix (a row for each axis of the view, a column for x, y and z) and the up row again at the scale of the sprites.
ALONG_LAP = 0x9592
LATERAL = 0x9594
ROAD_HEIGHT = 0x95C8
TRACK_ANGLE = 0x95CA
SLOPE_ALONG = 0x95CC
SLOPE_ACROSS = 0x95CE
CAR_X = 0x95F9
CAR_Y = 0x95FC
HEADING = 0x9606
SHAKE_A = 0x960C
SHAKE_B = 0x960E
EYE_PITCH = 0x9922
EYE_X = 0x9924
EYE_Y = 0x9926
EYE_Z = 0x9928
SIN_HEADING = 0x992A
SIN_PITCH = 0x992C
SIN_ROLL = 0x992E
COS_HEADING = 0x9930
COS_ROLL = 0x9932
COS_ROLL_SIN_HEADING, COS_ROLL_COS_HEADING = 0x9934, 0x9936      # each times -cos pitch
SIN_ROLL_SIN_HEADING, SIN_ROLL_COS_HEADING = 0x9938, 0x993A
DEPTH_X, SIDE_X, UP_X = 0x993C, 0x993E, 0x9940
DEPTH_Y, SIDE_Y, UP_Y = 0x9942, 0x9944, 0x9946
COS_PITCH, SIDE_Z, UP_Z = 0x9948, 0x994A, 0x994C                 # the cosine of the pitch is the depth of z
DEPTH_Z = COS_PITCH
SPRITE_UP_X, SPRITE_UP_Y, SPRITE_UP_Z = 0x994E, 0x9950, 0x9952   # the up row at the EGA scale whatever the mode (car_sprites)
DEPTH, SIDE, UP, SPRITE_UP = (DEPTH_X, DEPTH_Y, DEPTH_Z), (SIDE_X, SIDE_Y, SIDE_Z), (UP_X, UP_Y, UP_Z), (SPRITE_UP_X, SPRITE_UP_Y, SPRITE_UP_Z)
NEXT_CAMERA, FRAME_CAMERA = 0x9586, 0x9542                         # the record of the camera, and where the frame copies it (0CC9)
CAMERA_FIELDS = ("x", "y", "height", "heading", "pitch", "roll", "along", "lateral", "direction")   # a word each


# --- the camera (607C, with the sines and cosines of 4955) -----------------------------------------------
SINE_TABLE, VIDEO_MODE, EGA_MODE = 0xBE6, 0x264, 0x0D


OTHER_SCALE, EGA_SCALE = 0x5AC7, 0x44D1


WIDE_ANGLE = 0xD48


def sine_cosine(m, angle):
    """4955: (the value at the angle, the value a quarter turn on), 16384 for 1, 32 units a step."""
    index = (((angle + 0x1F) & WORD) >> 5) & 0xFFFE
    first = signed(m[SINE_TABLE + index])
    second = signed(m[SINE_TABLE + ((index + 0x600) & 0x7FF)])
    return first, second


def product(a, b):
    """imul then two shifts of the pair: the product divided by 16384, as a 16-bit number."""
    return signed((signed(a) * signed(b)) >> 14)


def set_camera(m, x, y, z, heading, pitch, roll):
    """607C: the position and the matrix from three angles (the arguments pushed at 0D5E-0D84)."""
    m[EYE_X], m[EYE_Y], m[EYE_Z] = x, y, z
    m[EYE_PITCH] = m[SIN_PITCH] = pitch & WORD
    m[SIN_ROLL] = roll & WORD
    m[SIN_HEADING], m[COS_HEADING] = sine_cosine(m, -heading & WORD)
    m[SIN_ROLL], m[COS_ROLL] = sine_cosine(m, m[SIN_ROLL])
    m[SIN_PITCH], m[COS_PITCH] = sine_cosine(m, m[SIN_PITCH])
    s = lambda address: signed(m[address])
    negative = -s(COS_PITCH)
    first = product(negative, s(COS_ROLL))
    m[COS_ROLL_SIN_HEADING] = product(first, s(SIN_HEADING))
    m[COS_ROLL_COS_HEADING] = product(first, s(COS_HEADING))
    second = product(negative, s(SIN_ROLL))
    m[SIN_ROLL_SIN_HEADING] = product(second, s(SIN_HEADING))
    m[SIN_ROLL_COS_HEADING] = product(second, s(COS_HEADING))
    m[DEPTH_X] = product(s(SIN_HEADING), s(SIN_PITCH))
    m[DEPTH_Y] = product(s(COS_HEADING), s(SIN_PITCH))
    m[SIDE_X] = signed(-product(s(COS_HEADING), s(SIN_ROLL)) + s(COS_ROLL_SIN_HEADING))
    m[SIDE_Y] = signed(product(s(SIN_HEADING), s(SIN_ROLL)) + s(COS_ROLL_COS_HEADING))
    m[SIDE_Z] = product(s(SIN_PITCH), s(COS_ROLL))

    def scaled(value):
        """The value times 44D1h in the first copy, and in the second times 44D1h or 5AC7h by the mode."""
        copy = product(value, EGA_SCALE)
        return copy, copy if m.data[VIDEO_MODE] == EGA_MODE else product(value, OTHER_SCALE)

    value = signed(product(s(COS_HEADING), s(COS_ROLL)) + s(SIN_ROLL_SIN_HEADING))
    m[SPRITE_UP_X], m[UP_X] = scaled(value)
    value = signed(-product(s(SIN_HEADING), s(COS_ROLL)) + s(SIN_ROLL_COS_HEADING))
    m[SPRITE_UP_Y], m[UP_Y] = scaled(value)
    value = product(s(SIN_PITCH), s(SIN_ROLL))
    m[SPRITE_UP_Z], m[UP_Z] = scaled(value)
    old_pitch = signed(pitch)
    m[EYE_PITCH] = 0
    if abs(old_pitch) >= WIDE_ANGLE:
        m[EYE_PITCH] = WORD
        for address in (DEPTH_X, SIDE_X, UP_X, SPRITE_UP_X, DEPTH_Y, SIDE_Y, UP_Y, SPRITE_UP_Y, DEPTH_Z,
                        SIDE_Z, UP_Z, SPRITE_UP_Z):
            m[address] = signed(m[address]) >> 1


def camera_record(m):
    """3030-3148 (the part for play): the record of the camera at 9586-9596 from the car, and the
    first words of the block 9540 that the frame uses (copied from it by the game at 0CC9)."""
    along, lateral = m[ALONG_LAP], m[LATERAL]
    x, y, height, direction = m[CAR_X], m[CAR_Y], m[ROAD_HEIGHT], m[TRACK_ANGLE]
    heading = m[HEADING]
    cosine, sine = sine_cosine(m, (heading - direction) & WORD)
    sine = signed(-sine)
    across, slope = signed(m[SLOPE_ACROSS]), signed(m[SLOPE_ALONG])
    roll = (product(across, cosine) + product(-slope, sine) + signed(m[SHAKE_B])) & WORD
    pitch = (product(slope, cosine) + product(across, sine) + signed(m[SHAKE_A])) & WORD
    record = dict(zip(CAMERA_FIELDS, (x, y, height, heading, pitch, roll, along, lateral, direction)))
    for index, value in enumerate(record.values()):
        m[NEXT_CAMERA + 2 * index] = value
        m[FRAME_CAMERA + 2 * index] = value     # the block 9540 as the frame copies it
    return record
