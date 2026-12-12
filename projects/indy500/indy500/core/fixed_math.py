"""Rebuilt logic: the game's integer trigonometry (original 0000:487E, 48DA, 4955, 49B0).

Angles are 16-bit words, 0x10000 per turn. The lookup tables are read from the user's own
copy of the unpacked executable; no game data is stored here.
"""
import struct

from indy500.core.gamefiles import read

LOAD_SEGMENT = 0x017D
DATA_SEGMENT, STACK_SEGMENT = 0x1600, 0x25A5    # as seen at run time in Spice86


WORD, DWORD = 0xFFFF, 0xFFFFFFFF                # masks of a 16-bit and a 32-bit value
SIGN, MAX_SIGNED = 0x8000, 0x7FFF               # the sign bit of a word, the largest positive word


def signed(value, bits=16):
    """The value of the low `bits` bits read as a two's complement number."""
    value &= (1 << bits) - 1
    return value - (1 << bits) if value >> (bits - 1) else value


def abs16(value):
    """The absolute value of a word, as a word (8000h stays 8000h, as with neg)."""
    return abs(signed(value)) & WORD


def _table(segment, offset, count, code):
    image = read("INDYU.EXE")
    header = struct.unpack_from("<H", image, 8)[0] * 16
    start = header + (segment - LOAD_SEGMENT) * 16 + offset
    return struct.unpack_from(f"<{count}{code}", image, start)


def stack_segment():
    """The stack segment of the game (the points of the scene live there), from the executable."""
    image = read("INDYU.EXE")
    header = struct.unpack_from("<H", image, 8)[0] * 16
    start = header + (STACK_SEGMENT - LOAD_SEGMENT) * 16
    return image[start:start + 0x10000].ljust(0x10000, b"\0")


COSINE = _table(DATA_SEGMENT, 0x0BE6, 1024, "h")        # amplitude 0x4000
ARCTANGENT = _table(STACK_SEGMENT, 0x0400, 2049, "H")   # ratio 0..1 in 1/2048 steps


def cos_sin(angle):
    """4955: return (cosine, sine), both scaled by 0x4000."""
    offset = (((angle + 0x1F) & 0xFFFF) >> 5) & 0x7FE
    return COSINE[offset >> 1], COSINE[((offset + 0x600) & 0x7FF) >> 1]


def polar(magnitude, angle):
    """49B0: return magnitude * (cos, sin) as two 16-bit words."""
    cosine, sine = cos_sin(angle)
    m = signed(magnitude)
    return tuple(((m * factor << 2) >> 16) & 0xFFFF for factor in (cosine, sine))


def angle_of(x, y):
    """48DA: direction of (x, y), measured with the y axis pointing down: atan2(-y, x)."""
    x, y = x & 0xFFFF, y & 0xFFFF
    if not x & 0x8000:
        base, a, b = (0, -y, x) if y & 0x8000 else (0xC000, x, y)
    else:
        base, a, b = (0x4000, -x, -y) if y & 0x8000 else (0x8000, y, -x)
    a, b = a & 0xFFFF, b & 0xFFFF
    if not a | b:
        return 0
    swapped = signed(a) > signed(b)
    numerator, denominator = (b, a) if swapped else (a, b)
    if denominator == 0 or (numerator << 11) // denominator >= len(ARCTANGENT):
        raise OverflowError("outside the arctangent table or divide fault")
    value = ARCTANGENT[(numerator << 11) // denominator]
    return ((0x4000 - value if swapped else value) + base) & 0xFFFF


def length(x, y):
    """487E: square root of x*x + y*y, bit by bit with a 16-bit remainder.

    It matches the exact integer root for inputs up to 10000, but for large vectors the
    remainder overflows and the result can be off by a few units, as in the original.
    """
    total = (signed(x) ** 2 + signed(y) ** 2) & 0xFFFFFFFF
    if total == 0:
        return 0
    bits = 32 if total >> 16 else 16
    remainder = root = 0
    for _ in range(bits // 2):
        for _ in range(2):
            remainder = ((remainder << 1) | (total >> (bits - 1) & 1)) & 0xFFFF
            total = (total << 1) & ((1 << bits) - 1)
        root = (root << 1) & 0xFFFF
        trial = (root << 1) & 0xFFFF
        if remainder > trial:
            root += 1
            remainder = (remainder - trial - 1) & 0xFFFF
    return root
