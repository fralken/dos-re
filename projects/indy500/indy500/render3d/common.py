"""What the modules of the 3D scene share: the offsets of the point records, the camera variables, the ids of the object processors, the levels."""
from indy500.core.fixed_math import signed
from indy500.render3d.camera import DEPTH, EYE_X, EYE_Y, EYE_Z, SIDE, UP


CACHE, X, Y, Z = 0, 2, 4, 6


CAMERA = (EYE_X, EYE_Y, EYE_Z)


MATRIX = {"depth": DEPTH, "side": SIDE, "up": UP}


CENTRE_COLUMN, CENTRE_ROW, ROWS, COLUMNS = 0x20, 0x1A, 0x7C, 0x140      # the driver's variables 20h and 1Ah


LEVEL, SESSION = 0x9562, 0x9560              # the session: 0 practice, 1 qualifying, 2 race (race/settings.py)


SOLID, TEXTURED_UNLESS_PRACTICE, TEXTURED_IN_RACE, TEXTURED, BACKDROP, PATTERN, POINT = (
    0x6D6D, 0x6DD5, 0x6DDE, 0x6DE7, 0x6E4F, 0x6EB7, 0x6F20)


LINES, BACKDROP_LINES, STRIPS = 0x6912, 0x69E7, 0x6B9B


DASHES, DEFER_OBJECT, DEFER_LIST, NOTHING = 0x6ABC, 0x8329, 0x8367, 0xCDF2


CAMERA_FLAGS = 0x9922
