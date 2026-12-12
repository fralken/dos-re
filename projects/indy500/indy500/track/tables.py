"""The tables of the track that the game keeps in its stack segment (the part of it that the file holds): lanes, limits, the geometry of the oval."""
from indy500.core.fixed_math import STACK_SEGMENT, WORD, _table

_STACK_WORDS = _table(STACK_SEGMENT, 0, 0x5C00, "H")      # the part held by the file


def stack_word(base, index):
    """A word of the stack segment at base + index (both even)."""
    address = ((base + index) & WORD) >> 1
    if address >= len(_STACK_WORDS):
        raise OverflowError("outside the tables")
    return _STACK_WORDS[address]
