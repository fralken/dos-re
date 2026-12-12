"""The camera (607C, with the sines and cosines of 4955): the matrix of the view from the position and the angles, and the record of the camera of the player's car."""
from indy500.render3d.common import signed
from indy500.core.fixed_math import WORD

# Variables of the data segment. The camera block 9922-9952 holds the camera position and angles, the sines and cosines kept while the matrix is
# made, the nine elements of the matrix (MATRIX_*) and three pairs of scaled values (SCALED_*); the names with an address stand for elements whose role was not studied.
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
CAMERA_PITCH = 0x9922
CAMERA_X = 0x9924
CAMERA_Y = 0x9926
CAMERA_Z = 0x9928
SIN_HEADING = 0x992A
SIN_PITCH = 0x992C
SIN_ROLL = 0x992E
COS_HEADING = 0x9930
COS_ROLL = 0x9932
MATRIX_9934 = 0x9934
MATRIX_9936 = 0x9936
MATRIX_9938 = 0x9938
MATRIX_993A = 0x993A
MATRIX_993C = 0x993C
MATRIX_993E = 0x993E
SCALED_9940 = 0x9940
MATRIX_9942 = 0x9942
MATRIX_9944 = 0x9944
SCALED_9946 = 0x9946
COS_PITCH = 0x9948
MATRIX_994A = 0x994A
SCALED_994C = 0x994C
SCALED_994E = 0x994E
SCALED_9950 = 0x9950
SCALED_9952 = 0x9952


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
    m[CAMERA_X], m[CAMERA_Y], m[CAMERA_Z] = x, y, z
    m[CAMERA_PITCH] = m[SIN_PITCH] = pitch & WORD
    m[SIN_ROLL] = roll & WORD
    m[SIN_HEADING], m[COS_HEADING] = sine_cosine(m, -heading & WORD)
    m[SIN_ROLL], m[COS_ROLL] = sine_cosine(m, m[SIN_ROLL])
    m[SIN_PITCH], m[COS_PITCH] = sine_cosine(m, m[SIN_PITCH])
    s = lambda address: signed(m[address])
    negative = -s(COS_PITCH)
    first = product(negative, s(COS_ROLL))
    m[MATRIX_9934] = product(first, s(SIN_HEADING))
    m[MATRIX_9936] = product(first, s(COS_HEADING))
    second = product(negative, s(SIN_ROLL))
    m[MATRIX_9938] = product(second, s(SIN_HEADING))
    m[MATRIX_993A] = product(second, s(COS_HEADING))
    m[MATRIX_993C] = product(s(SIN_HEADING), s(SIN_PITCH))
    m[MATRIX_9942] = product(s(COS_HEADING), s(SIN_PITCH))
    m[MATRIX_993E] = signed(-product(s(COS_HEADING), s(SIN_ROLL)) + s(MATRIX_9934))
    m[MATRIX_9944] = signed(product(s(SIN_HEADING), s(SIN_ROLL)) + s(MATRIX_9936))
    m[MATRIX_994A] = product(s(SIN_PITCH), s(COS_ROLL))

    def scaled(value):
        """The value times 44D1h in the first copy, and in the second times 44D1h or 5AC7h by the mode."""
        copy = product(value, EGA_SCALE)
        return copy, copy if m.data[VIDEO_MODE] == EGA_MODE else product(value, OTHER_SCALE)

    value = signed(product(s(COS_HEADING), s(COS_ROLL)) + s(MATRIX_9938))
    m[SCALED_994E], m[SCALED_9940] = scaled(value)
    value = signed(-product(s(SIN_HEADING), s(COS_ROLL)) + s(MATRIX_993A))
    m[SCALED_9950], m[SCALED_9946] = scaled(value)
    value = product(s(SIN_PITCH), s(SIN_ROLL))
    m[SCALED_9952], m[SCALED_994C] = scaled(value)
    old_pitch = signed(pitch)
    m[CAMERA_PITCH] = 0
    if abs(old_pitch) >= WIDE_ANGLE:
        m[CAMERA_PITCH] = WORD
        for address in (0x993C, 0x993E, 0x9940, 0x994E, 0x9942, 0x9944, 0x9946, 0x9950, 0x9948,
                        0x994A, 0x994C, 0x9952):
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
    record = {0x9586: x, 0x9588: y, 0x958A: height, 0x958C: heading, 0x958E: pitch, 0x9590: roll,
              0x9592: along, 0x9594: lateral, 0x9596: direction}
    for address, value in record.items():
        m[address] = value
        m[address - 0x44] = value               # the block 9540 as the frame copies it
    return record
