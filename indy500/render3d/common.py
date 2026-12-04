"""What the modules of the 3D scene share: the offsets of the point records, the camera variables, the ids of the object processors, the levels."""


CACHE, X, Y, Z = 0, 2, 4, 6


CAMERA = (0x9924, 0x9926, 0x9928)


MATRIX = {"depth": (0x993C, 0x9942, 0x9948), "side": (0x993E, 0x9944, 0x994A),
          "up": (0x9940, 0x9946, 0x994C)}


CENTRE_COLUMN, CENTRE_ROW, ROWS, COLUMNS = 0x20, 0x1A, 0x7C, 0x140      # the driver's variables 20h and 1Ah


LEVEL, SECTION = 0x9562, 0x9560


SOLID, SOLID_IF_NOT_TV, TEXTURED_IN_CAR, TEXTURED, BACKDROP, PATTERN, POINT = (
    0x6D6D, 0x6DD5, 0x6DDE, 0x6DE7, 0x6E4F, 0x6EB7, 0x6F20)


LINES, BACKDROP_LINES, STRIPS = 0x6912, 0x69E7, 0x6B9B


DASHES, DEFER_OBJECT, DEFER_LIST, NOTHING = 0x6ABC, 0x8329, 0x8367, 0xCDF2


def signed(value, bits=16):
    value &= (1 << bits) - 1
    return value - (1 << bits) if value >> (bits - 1) else value


CAMERA_FLAGS = 0x9922
