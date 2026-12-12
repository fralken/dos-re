"""The recording for the Instant Replay (original 0000:9D63 and 9D16).

The segment `[2C20]` of the game holds a ring of 300 frames of 198 bytes (the first 0E742h bytes, the pointer `[2E74]`): for each of the 33 cars three
words of its record (+6 the place along the track, +8 the lateral place, +0Ah the direction) - and from E808h the log of the effects of the hits (14 bytes:
the frame, the energy, the livery colours, the other car's velocity words and the place) between the pointers `[2F44]` (the oldest) and `[2F46]` (the next).
A log entry whose frame is about to be overwritten is cancelled (FFFFh). In a race the list at `[2F40]` of (counter, car) pairs of the cars that the camera
of the replay follows (the crash view) is counted down each frame.

`Buffer` is that segment: a `Memory` of 64 KB.
"""
from indy500.core.memory import Memory
from indy500.core.fixed_math import WORD

WRITE, FRAMES, LOG_START, LOG_WRITE, FOLLOW = 0x2E74, 0x2E76, 0x2F44, 0x2F46, 0x2F40
RECORD_BYTES, CAR_FIELDS, FIRST_RECORD, RECORD_STRIDE = 198, 3, 0x9A60, 68
CARS, RING_END, MAX_FRAMES = 33, 0xE742, 300
LOG_BYTES, LOG_FIRST, LOG_LAST = 14, 0xE808, 0xFFC4
LEADER, LEADER_FLAG, SESSION = 0x9A50, 0x30AB, 0x9560
CAMERA_CAR = 0x2EB8


def new_buffer():
    return Memory(bytearray(0x10000))


def _next_log(at):
    """The record after this one in the ring of the effects log."""
    at = (at + LOG_BYTES) & WORD
    return LOG_FIRST if at > LOG_LAST else at


def log_effect(m, buffer, along, lateral, closing, other, colours, energy):
    """9D16: a record of 7 words in the log of the effects (the first word is the place of the frame in the ring); the oldest is dropped when
    the ring is full."""
    at = m[LOG_WRITE]
    for number, value in enumerate((m[WRITE], energy, colours, other, closing, lateral, along)):
        buffer[(at + 2 * number) & WORD] = value
    at = _next_log(at)
    m[LOG_WRITE] = at
    if m[LOG_START] == at:
        buffer[at] = WORD                        # the oldest record is dropped
        m[LOG_START] = _next_log(at)


def record_frame(m, buffer):
    """9D63: the cars of this frame in the ring, the log cleaned of what the ring is about to overwrite, the count of frames, and in a race the
    list of the cars to follow."""
    at = m[WRITE]
    for car in range(CARS):
        source = FIRST_RECORD + car * RECORD_STRIDE
        for number in range(CAR_FIELDS):
            buffer[(at + 2 * number) & WORD] = m[source + 2 * number]
        at = (at + 2 * CAR_FIELDS) & WORD
    if at > RING_END:
        at = 0
    m[WRITE] = at
    start = m[LOG_START]
    while buffer[start] == at:                   # the records of the log for the frame about to be overwritten
        buffer[start] = WORD
        start = _next_log(start)
    m[LOG_START] = start
    if m[FRAMES] != MAX_FRAMES:
        m[FRAMES] += 1
    if m.data[SESSION] != 2:
        return
    pair = m[FOLLOW]
    offset = 0
    while m[offset + pair]:
        m[offset + pair] = m[offset + pair] - 1
        if m[offset + pair]:
            offset += 4
        else:
            pair += 4
            m[FOLLOW] = pair
    car, flag = m[pair + 2], 0
    if not m[pair]:
        car, flag = m[LEADER], 1
    m[CAMERA_CAR] = car
    m.data[LEADER_FLAG] = flag


LOG_ENTRIES, FOLLOW_AREA, FOLLOW_WORDS = 435, 0x2EBC, 66


def start(m, buffer):
    """9CBF at the start of a session: the ring and the log are empty, the log is all FFFFh, the list of the cars to follow is put at `2EBC` (cleared in a
    race, where the camera follows the leader)."""
    m[WRITE] = 0
    m[FRAMES] = 0
    m[LOG_START] = m[LOG_WRITE] = LOG_FIRST
    for entry in range(LOG_ENTRIES):
        buffer[(LOG_FIRST + LOG_BYTES * entry) & WORD] = WORD
    m[FOLLOW] = m[FOLLOW + 2] = FOLLOW_AREA
    if m.data[SESSION] == 2:
        for index in range(FOLLOW_WORDS):
            m[FOLLOW_AREA + 2 * index] = 0
        m[CAMERA_CAR] = m[LEADER]
        m.data[LEADER_FLAG] = 1
