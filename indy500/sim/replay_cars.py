"""The cars of the Instant Replay (original 0000:AA7E, A91A with its sort A9B3 and AA15, A091, AFBF and B097).

The replay keeps one entry of 14 bytes for each car at `2CA6` (+0 next and +2 previous in the list by the place along the lap, +4 where the car's words are
in a frame of the recording, +6 the car's record, +8 the place along, +0Ah the lateral place, +0Ch the direction). A91A takes the places of one frame
of the recording, sorts the entries by them (A9B3, a quicksort: the order of equal places is what the algorithm gives) and links them in that order; A091
finds the entry that the camera passes and AFBF makes, for the drawing, the list at `A31E` of the cars near it, as `visible_cars` of the scene does.
"""
from indy500.core.fixed_math import signed

ENTRIES, ENTRY_BYTES, COUNT = 0x2CA6, 0x0E, 0x2E94
SCRATCH = 0x2C22
FRAME = 0x2E8E
PLAYER, RECORD_BYTES, PREVIOUS = 0x9A5A, 0x44, 0x02
CAMERA_LAP, NEAREST, REFERENCE_ENTRY, LEADER_ENTRY = 0x3080, 0x2EAA, 0x2EAC, 0x2EBA
LIMITS = 0x2E96, 0x2E98
LIST = 0xA31E
VIEW, CAMERA_ALONG = 0x2F4F, 0x2E86
LAP_START, LAP = 0x1B12, 0x9AB0


def start(m):
    """AA7E: an entry for each car, from the player's round the list of the lap; the count in `2E94`."""
    entry, car, count = ENTRIES, PLAYER, 0
    while True:
        m[entry + 6] = car
        m[entry + 4] = ((((car - PLAYER) & 0xFFFF) // RECORD_BYTES) * 6) & 0xFFFF
        car = m[car + PREVIOUS]
        count += 1
        entry += ENTRY_BYTES
        if car == PLAYER:
            break
    m[COUNT] = count


def distance(a, b):
    """B097: the signed distance between two places on the lap, halved, the short way round, doubled again as a 16-bit number."""
    a, b = (a & 0xFFFF) >> 1, (b & 0xFFFF) >> 1
    difference = (a - b) & 0xFFFF
    sign = 0xFFFF if difference & 0x8000 else 0
    value = ((difference ^ sign) - sign) & 0xFFFF
    if signed(value) >= 0x26AC:
        value = (value - 0x4D58) & 0xFFFF
    value = ((value ^ sign) - sign) & 0xFFFF
    return (value << 1) & 0xFFFF


def sort(m, first, last, start):
    """A9B3: sort the pairs (place, entry) of 4 bytes from `first` to `last` by the place, ascending (the quicksort of the original, step by step)."""
    if not last > first:
        return
    si, di = (first - 4) & 0xFFFF, last
    while True:
        pivot = m[last]
        while True:
            si = (si + 4) & 0xFFFF
            if not m[si] < pivot:
                break
        while True:
            di = (di - 4) & 0xFFFF
            if di <= start or not m[di] > pivot:
                break
        value = m[di + 2]
        value, m[si + 2] = m[si + 2], value
        m[di + 2] = value
        pivot = m[di]
        pivot, m[si] = m[si], pivot
        m[di] = pivot
        if not di > si:
            break
    m[di + 2], m[si + 2], m[last + 2] = m[si + 2], m[last + 2], value
    m[di] = m[si]
    m[si] = m[last]
    m[last] = pivot
    sort(m, first, (si - 4) & 0xFFFF, start)
    sort(m, (si + 4) & 0xFFFF, last, start)


def build(m, buffer):
    """A91A without the effects (A96A, see `replay.play_effects`): the entries sorted by the places of the frame `[2E8E]` and linked in that order, the
    places, the lateral places and the directions of the frame in the entries."""
    frame, count = m[FRAME], m[COUNT]
    for index in range(count):
        entry = ENTRIES + ENTRY_BYTES * index
        m[SCRATCH + 4 * index] = buffer[(m[entry + 4] + frame) & 0xFFFF]
        m[SCRATCH + 4 * index + 2] = entry
    sort(m, SCRATCH, (SCRATCH + 4 * (count - 1)) & 0xFFFF, SCRATCH)
    for index in range(count):                              # AA15
        entry = m[SCRATCH + 4 * index + 2]
        offset = m[entry + 4]
        for field in range(3):
            m[entry + 8 + 2 * field] = buffer[(offset + 2 * field + frame) & 0xFFFF]
    previous = m[SCRATCH + 2]
    if count == 1:
        m[previous] = m[previous + 2] = previous
        return
    first = previous
    for index in range(1, count):
        entry = m[SCRATCH + 4 * index + 2]
        m[entry] = previous
        m[previous + 2] = entry
        previous = entry
    m[first] = previous
    m[previous + 2] = first


def nearest(m):
    """A091: the camera's place on the lap and the entry after the one whose distance to the camera is the greatest (the list is circular)."""
    value = (-((m[CAMERA_ALONG] - LAP_START) & 0xFFFF)) & 0xFFFF
    if value & 0x8000:
        value = (value + LAP) & 0xFFFF
    m[CAMERA_LAP] = value
    first = m[LEADER_ENTRY] if m.data[VIEW] == 5 else ENTRIES
    m[REFERENCE_ENTRY] = first
    entry = first
    best_entry, best = entry, distance(value, m[entry + 8])
    entry = m[entry]
    while entry != first:
        current = distance(m[CAMERA_LAP], m[entry + 8])
        if not best > current:
            best, best_entry = current, entry
        entry = m[entry]
    m[NEAREST] = m[best_entry]


FAR_LIMIT = 0x7D0


def visible(m):
    """AFBF: the list at `A31E` of the cars of the replay near the camera: the count, then for each car the distance, its record, the place along, the
    lateral place and the direction, as `visible_cars` of the scene makes it. The cars ahead of the entry `2EAA` along the list come first (the farthest
    first), then the ones behind it; at most `2E96` ahead and `2E98` behind, and in the view of the car the player's own entry is left out."""
    start = m[NEAREST]
    view = m.data[VIEW]
    if view == 0:
        if (m[start + 0x0C] + 0x4000) & 0x8000:
            ahead_limit, behind_limit = 2, 0x0A
        else:
            ahead_limit, behind_limit = 0x0A, 2
    else:
        ahead_limit = behind_limit = 0x21
    m[LIMITS[0]], m[LIMITS[1]] = ahead_limit, behind_limit
    chosen = []
    entry = start
    if entry:
        if not (view == 0 and entry == ENTRIES):
            chosen.append((entry, distance(m[CAMERA_LAP], m[entry + 8])))
        entry = m[entry]
        while entry != start:
            value = distance(m[CAMERA_LAP], m[entry + 8])
            if value > FAR_LIMIT:
                break
            chosen.append((entry, value))
            if len(chosen) == ahead_limit:
                break
            entry = m[entry]
    out = LIST
    m[out] = len(chosen)
    out += 2
    for entry, value in reversed(chosen):
        for word in (value, m[entry + 6], m[entry + 8], m[entry + 10], m[entry + 12]):
            m[out] = word
            out += 2
    behind = []
    entry = start
    if entry:
        entry = m[entry + 2]
        while entry != start:
            value = (distance(m[CAMERA_LAP], m[entry + 8]) - 1) & 0xFFFF
            if value < 0xF830:
                break
            behind.append((entry, value))
            if len(behind) == behind_limit:
                break
            entry = m[entry + 2]
    m[LIST] = (m[LIST] + len(behind)) & 0xFFFF
    for entry, value in reversed(behind):
        for word in (value, m[entry + 6], m[entry + 8], m[entry + 10], m[entry + 12]):
            m[out] = word
            out += 2
