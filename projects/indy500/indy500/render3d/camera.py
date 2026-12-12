"""The camera (607C, with the sines and cosines of 4955): the matrix of the view from the position and the angles, and the record of the camera of the player's car."""
from indy500.render3d.common import signed
from indy500.core.fixed_math import WORD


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
    m[0x9924], m[0x9926], m[0x9928] = x, y, z
    m[0x9922] = m[0x992C] = pitch & WORD
    m[0x992E] = roll & WORD
    m[0x992A], m[0x9930] = sine_cosine(m, -heading & WORD)
    m[0x992E], m[0x9932] = sine_cosine(m, m[0x992E])
    m[0x992C], m[0x9948] = sine_cosine(m, m[0x992C])
    s = lambda address: signed(m[address])
    negative = -s(0x9948)
    first = product(negative, s(0x9932))
    m[0x9934] = product(first, s(0x992A))
    m[0x9936] = product(first, s(0x9930))
    second = product(negative, s(0x992E))
    m[0x9938] = product(second, s(0x992A))
    m[0x993A] = product(second, s(0x9930))
    m[0x993C] = product(s(0x992A), s(0x992C))
    m[0x9942] = product(s(0x9930), s(0x992C))
    m[0x993E] = signed(-product(s(0x9930), s(0x992E)) + s(0x9934))
    m[0x9944] = signed(product(s(0x992A), s(0x992E)) + s(0x9936))
    m[0x994A] = product(s(0x992C), s(0x9932))

    def scaled(value):
        """The value times 44D1h in the first copy, and in the second times 44D1h or 5AC7h by the mode."""
        copy = product(value, EGA_SCALE)
        return copy, copy if m.data[VIDEO_MODE] == EGA_MODE else product(value, OTHER_SCALE)

    value = signed(product(s(0x9930), s(0x9932)) + s(0x9938))
    m[0x994E], m[0x9940] = scaled(value)
    value = signed(-product(s(0x992A), s(0x9932)) + s(0x993A))
    m[0x9950], m[0x9946] = scaled(value)
    value = product(s(0x992C), s(0x992E))
    m[0x9952], m[0x994C] = scaled(value)
    old_pitch = signed(pitch)
    m[0x9922] = 0
    if abs(old_pitch) >= WIDE_ANGLE:
        m[0x9922] = WORD
        for address in (0x993C, 0x993E, 0x9940, 0x994E, 0x9942, 0x9944, 0x9946, 0x9950, 0x9948,
                        0x994A, 0x994C, 0x9952):
            m[address] = signed(m[address]) >> 1


def camera_record(m):
    """3030-3148 (the part for play): the record of the camera at 9586-9596 from the car, and the
    first words of the block 9540 that the frame uses (copied from it by the game at 0CC9)."""
    along, lateral = m[0x9592], m[0x9594]
    x, y, height, direction = m[0x95F9], m[0x95FC], m[0x95C8], m[0x95CA]
    heading = m[0x9606]
    cosine, sine = sine_cosine(m, (heading - direction) & WORD)
    sine = signed(-sine)
    across, slope = signed(m[0x95CE]), signed(m[0x95CC])
    roll = (product(across, cosine) + product(-slope, sine) + signed(m[0x960E])) & WORD
    pitch = (product(slope, cosine) + product(across, sine) + signed(m[0x960C])) & WORD
    record = {0x9586: x, 0x9588: y, 0x958A: height, 0x958C: heading, 0x958E: pitch, 0x9590: roll,
              0x9592: along, 0x9594: lateral, 0x9596: direction}
    for address, value in record.items():
        m[address] = value
        m[address - 0x44] = value               # the block 9540 as the frame copies it
    return record
