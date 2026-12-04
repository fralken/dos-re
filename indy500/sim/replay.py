"""The recording for the Instant Replay (original 0000:9D63 and 9D16).

The segment `[2C20]` of the game holds a ring of 300 frames of 198 bytes (the first 0E742h bytes, the pointer `[2E74]`): for each of the 33 cars three
words of its record (+6 the place along the track, +8 the lateral place, +0Ah the direction) - and from E808h the log of the effects of the hits (14 bytes:
the frame, the energy, the livery colours, the other car's velocity words and the place) between the pointers `[2F44]` (the oldest) and `[2F46]` (the next).
A log entry whose frame is about to be overwritten is cancelled (FFFFh). In a race the list at `[2F40]` of (counter, car) pairs of the cars that the camera
of the replay follows (the crash view) is counted down each frame.

`Buffer` is that segment: a `wall_response.Memory` of 64 KB.
"""
from indy500.sim import wall_response as w

WRITE, FRAMES, LOG_START, LOG_WRITE, FOLLOW = 0x2E74, 0x2E76, 0x2F44, 0x2F46, 0x2F40
RECORD_BYTES, CAR_FIELDS, FIRST_RECORD, RECORD_STRIDE = 0xC6, 3, 0x9A60, 0x44
CARS, RING_END, MAX_FRAMES = 33, 0xE742, 300
LOG_BYTES, LOG_FIRST, LOG_LAST = 0x0E, 0xE808, 0xFFC4
LEADER, LEADER_FLAG, SESSION = 0x9A50, 0x30AB, 0x9560
CAMERA_CAR = 0x2EB8


def new_buffer():
    return w.Memory(bytearray(0x10000))


def log_effect(m, buffer, along, lateral, closing, other, colours, energy):
    """9D16: a record of 7 words in the log of the effects; the oldest is dropped when the ring is full."""
    di = m[LOG_WRITE]
    for number, value in enumerate((m[WRITE], energy, colours, other, closing, lateral, along)):
        buffer[(di + 2 * number) & 0xFFFF] = value
    di = (di + LOG_BYTES) & 0xFFFF
    if di > LOG_LAST:
        di = LOG_FIRST
    m[LOG_WRITE] = di
    if m[LOG_START] == di:
        buffer[di] = 0xFFFF
        start = (di + LOG_BYTES) & 0xFFFF
        m[LOG_START] = LOG_FIRST if start > LOG_LAST else start


def record_frame(m, buffer):
    """9D63: the cars of this frame in the ring, the log cleaned of what the ring is about to overwrite, the count of frames, and in a race the
    list of the cars to follow."""
    di = m[WRITE]
    source = FIRST_RECORD
    for _ in range(CARS):
        for number in range(CAR_FIELDS):
            buffer[(di + 2 * number) & 0xFFFF] = m[source + 2 * number]
        di = (di + 2 * CAR_FIELDS) & 0xFFFF
        source += RECORD_STRIDE
    if di > RING_END:
        di = 0
    m[WRITE] = di
    start = m[LOG_START]
    while buffer[start] == di:
        buffer[start] = 0xFFFF
        start = (start + LOG_BYTES) & 0xFFFF
        if start > LOG_LAST:
            start = LOG_FIRST
    m[LOG_START] = start
    if m[FRAMES] != MAX_FRAMES:
        m[FRAMES] += 1
    if m.data[SESSION] != 2:
        return
    pair = m[FOLLOW]
    offset = 0
    while m[offset + pair]:
        m[offset + pair] = (m[offset + pair] - 1) & 0xFFFF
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


LOG_ENTRIES, FOLLOW_AREA, FOLLOW_WORDS = 0x1B3, 0x2EBC, 0x42


def start(m, buffer):
    """9CBF at the start of a session: the ring and the log are empty, the log is all FFFFh, the list of the cars to follow is put at `2EBC` (cleared in a
    race, where the camera follows the leader)."""
    m[WRITE] = 0
    m[FRAMES] = 0
    m[LOG_START] = m[LOG_WRITE] = LOG_FIRST
    for entry in range(LOG_ENTRIES):
        buffer[(LOG_FIRST + LOG_BYTES * entry) & 0xFFFF] = 0xFFFF
    m[FOLLOW] = m[FOLLOW + 2] = FOLLOW_AREA
    if m.data[SESSION] == 2:
        for index in range(FOLLOW_WORDS):
            m[FOLLOW_AREA + 2 * index] = 0
        m[CAMERA_CAR] = m[LEADER]
        m.data[LEADER_FLAG] = 1
