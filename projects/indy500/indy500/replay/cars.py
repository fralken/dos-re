"""The cars of the Instant Replay (original 0000:AA7E, A91A with its sort A9B3 and AA15, A091, AFBF and B097).

The replay keeps one entry of 14 bytes for each car at `2CA6` (+0 next and +2 previous in the list by the place along the lap, +4 where the car's words are
in a frame of the recording, +6 the car's record, +8 the place along, +0Ah the lateral place, +0Ch the direction). A91A takes the places of one frame
of the recording, sorts the entries by them (A9B3, a quicksort: the order of equal places is what the algorithm gives) and links them in that order; A091
finds the entry that the camera passes and AFBF makes, for the drawing, the list at `A31E` of the cars near it, as `visible_cars` of the scene does.
"""
from indy500.field.behaviour import distance_between as distance
from indy500.core.fixed_math import SIGN, WORD

ENTRIES, ENTRY_BYTES, COUNT = 0x2CA6, 0x0E, 0x2E94
SCRATCH = 0x2C22
FRAME = 0x2E8E
PLAYER, RECORD_BYTES, PREVIOUS = 0x9A5A, 0x44, 0x02
CAMERA_LAP, NEAREST, REFERENCE_ENTRY, LEADER_ENTRY = 0x3080, 0x2EAA, 0x2EAC, 0x2EBA
LIMITS = 0x2E96, 0x2E98
LIST = 0xA31E
VIEW, CAMERA_ALONG = 0x2F4F, 0x2E86
LAP_START, LAP = 6930, 39600
# an entry of a car (ENTRY_BYTES): the next and the previous entry of the list in the order of the places, the offset of the car in a frame of
# the tape, its record, and its place along the lap, lateral place and heading in the frame shown
ENTRY_NEXT, ENTRY_PREVIOUS, ENTRY_OFFSET, ENTRY_RECORD = 0x00, 0x02, 0x04, 0x06
ENTRY_PLACE, ENTRY_LATERAL, ENTRY_HEADING = 0x08, 0x0A, 0x0C


def start(m):
    """AA7E: an entry for each car, from the player's round the list of the lap; the count in `2E94`."""
    entry, car, count = ENTRIES, PLAYER, 0
    while True:
        m[entry + ENTRY_RECORD] = car
        m[entry + ENTRY_OFFSET] = (((car - PLAYER) & WORD) // RECORD_BYTES) * 6
        car = m[car + PREVIOUS]
        count += 1
        entry += ENTRY_BYTES
        if car == PLAYER:
            break
    m[COUNT] = count


def _swap_pairs(m, one, other):
    m[one], m[other] = m[other], m[one]
    m[one + 2], m[other + 2] = m[other + 2], m[one + 2]


def sort(m, first, last, start):
    """A9B3: sort the pairs (place, entry) of 4 bytes from `first` to `last` by the place, ascending (the quicksort of the original, step by step:
    the pivot is the last pair; `start` stops the search from above)."""
    if not last > first:
        return
    pivot = m[last]
    low, high = (first - 4) & WORD, last
    while True:
        low = (low + 4) & WORD
        while m[low] < pivot:
            low = (low + 4) & WORD
        high = (high - 4) & WORD
        while high > start and m[high] > pivot:
            high = (high - 4) & WORD
        _swap_pairs(m, low, high)
        if high <= low:
            break
    _swap_pairs(m, low, high)                       # the pointers crossed: that exchange is undone,
    _swap_pairs(m, low, last)                       # and the pivot goes between the two parts
    sort(m, first, (low - 4) & WORD, start)
    sort(m, (low + 4) & WORD, last, start)


def build(m, buffer):
    """A91A without the effects (A96A, see `replay.play_effects`): the entries sorted by the places of the frame `[2E8E]` and linked in that order, the
    places, the lateral places and the directions of the frame in the entries."""
    frame, count = m[FRAME], m[COUNT]
    for index in range(count):
        entry = ENTRIES + ENTRY_BYTES * index
        m[SCRATCH + 4 * index] = buffer[(m[entry + ENTRY_OFFSET] + frame) & WORD]
        m[SCRATCH + 4 * index + 2] = entry
    sort(m, SCRATCH, (SCRATCH + 4 * (count - 1)) & WORD, SCRATCH)
    for index in range(count):                              # AA15
        entry = m[SCRATCH + 4 * index + 2]
        offset = m[entry + ENTRY_OFFSET]
        for field in range(3):
            m[entry + ENTRY_PLACE + 2 * field] = buffer[(offset + 2 * field + frame) & WORD]
    previous = m[SCRATCH + 2]
    if count == 1:
        m[previous + ENTRY_NEXT] = m[previous + ENTRY_PREVIOUS] = previous
        return
    first = previous
    for index in range(1, count):                           # a circular list: NEXT is the entry with the place before, PREVIOUS the one after
        entry = m[SCRATCH + 4 * index + 2]
        m[entry + ENTRY_NEXT] = previous
        m[previous + ENTRY_PREVIOUS] = entry
        previous = entry
    m[first + ENTRY_NEXT] = previous
    m[previous + ENTRY_PREVIOUS] = first


def nearest(m):
    """A091: the camera's place on the lap and the entry after the one whose distance to the camera is the greatest (the list is circular)."""
    value = (-((m[CAMERA_ALONG] - LAP_START) & WORD)) & WORD
    if value & SIGN:
        value = (value + LAP) & WORD
    m[CAMERA_LAP] = value
    first = m[LEADER_ENTRY] if m.data[VIEW] == 5 else ENTRIES
    m[REFERENCE_ENTRY] = first
    entry = first
    best_entry, best = entry, distance(value, m[entry + ENTRY_PLACE])
    entry = m[entry + ENTRY_NEXT]
    while entry != first:
        current = distance(m[CAMERA_LAP], m[entry + ENTRY_PLACE])
        if not best > current:
            best, best_entry = current, entry
        entry = m[entry + ENTRY_NEXT]
    m[NEAREST] = m[best_entry + ENTRY_NEXT]


FAR_LIMIT = 2000


def visible(m):
    """AFBF: the list at `A31E` of the cars of the replay near the camera: the count, then for each car the distance, its record, the place along, the
    lateral place and the direction, as `visible_cars` of the scene makes it. The cars ahead of the entry `2EAA` along the list come first (the farthest
    first), then the ones behind it; at most `2E96` ahead and `2E98` behind, and in the view of the car the player's own entry is left out."""
    start = m[NEAREST]
    view = m.data[VIEW]
    if view == 0:
        if (m[start + ENTRY_HEADING] + 0x4000) & SIGN:
            ahead_limit, behind_limit = 2, 10
        else:
            ahead_limit, behind_limit = 10, 2
    else:
        ahead_limit = behind_limit = 33
    m[LIMITS[0]], m[LIMITS[1]] = ahead_limit, behind_limit
    chosen = []
    entry = start
    if entry:
        if not (view == 0 and entry == ENTRIES):
            chosen.append((entry, distance(m[CAMERA_LAP], m[entry + ENTRY_PLACE])))
        entry = m[entry + ENTRY_NEXT]
        while entry != start:
            value = distance(m[CAMERA_LAP], m[entry + ENTRY_PLACE])
            if value > FAR_LIMIT:
                break
            chosen.append((entry, value))
            if len(chosen) == ahead_limit:
                break
            entry = m[entry + ENTRY_NEXT]
    out = LIST
    m[out] = len(chosen)
    out += 2
    for entry, value in reversed(chosen):
        for word in (value, m[entry + ENTRY_RECORD], m[entry + ENTRY_PLACE], m[entry + ENTRY_LATERAL], m[entry + ENTRY_HEADING]):
            m[out] = word
            out += 2
    behind = []
    entry = start
    if entry:
        entry = m[entry + ENTRY_PREVIOUS]
        while entry != start:
            value = (distance(m[CAMERA_LAP], m[entry + ENTRY_PLACE]) - 1) & WORD
            if value < (-FAR_LIMIT & WORD):
                break
            behind.append((entry, value))
            if len(behind) == behind_limit:
                break
            entry = m[entry + ENTRY_PREVIOUS]
    m[LIST] = m[LIST] + len(behind)
    for entry, value in reversed(behind):
        for word in (value, m[entry + ENTRY_RECORD], m[entry + ENTRY_PLACE], m[entry + ENTRY_LATERAL], m[entry + ENTRY_HEADING]):
            m[out] = word
            out += 2
