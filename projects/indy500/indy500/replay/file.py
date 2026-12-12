"""The file of an Instant Replay (the items LOAD and SAVE INSTANT REPLAY of the File menu: original 0BBEA and 0BD1F; the file is `REPLAY`).

The 65,964 bytes are, in this order: the ring of the recording (E808h bytes, the segment `[2C20]` from 0), the 33 entries of the cars (1CEh bytes, `2CA6` of the
data segment), the words `2E94` (the count of the cars), `2E74` (the write pointer of the ring), `2E76` (the frames) and `2EB8` (the car of the camera),
the log of the effects (17CAh bytes, the segment from E808h), the word `2F44` (the start of the log) and the bytes `30AB` (the camera is on the leader) and
`9560` (the kind of session). In the file the pointers of the entries (+0, +2 relative to the table, +6 and the camera car relative to the first record of the
cars, `9A5A`) are offsets, so the file does not depend on where the data are.
Status: `hypothesized` (read in the code; the game's own file loads and its structure is consistent: `tests/test_replay_file.py`).
"""
from indy500.core.memory import Memory
from indy500.gameplay import recording
from indy500.replay import cars
from indy500.core.fixed_math import WORD

RING, ENTRIES_BYTES, LOG_BYTES, LOG_AT = 0xE808, 462, 6090, 0xE808
COUNT, WRITE, FRAMES, CAMERA, LOG_START, LEADER_FLAG, SESSION = 0x2E94, 0x2E74, 0x2E76, 0x2EB8, 0x2F44, 0x30AB, 0x9560
LOADED, FILE_SESSION, SAVED_SESSION = 0x356F, 0x3570, 0x3571       # a replay was loaded; the session kind in the file; the session of the game while it is shown
SIZE = RING + ENTRIES_BYTES + 8 + LOG_BYTES + 2 + 2


def relocate(m, sign):
    """0BD2E-0BD3D / 0BE14-0BE23: the pointers of the 33 entries and of the camera car, as offsets (-1) or as addresses (+1)."""
    m[CAMERA] = m[CAMERA] + sign * cars.PLAYER
    for index in range(33):
        entry = cars.ENTRIES + cars.ENTRY_BYTES * index
        for link in (cars.ENTRY_NEXT, cars.ENTRY_PREVIOUS):
            m[entry + link] = m[entry + link] + sign * cars.ENTRIES
        m[entry + cars.ENTRY_RECORD] = m[entry + cars.ENTRY_RECORD] + sign * cars.PLAYER


def save(m, buffer):
    """The bytes of the file for the car in `m` and its recording `buffer` (the data of `m` are not changed: AA7E and the offsets are made in a copy)."""
    work = Memory(bytearray(m.data))
    cars.start(work)                                        # AA7E: the entries of the cars
    relocate(work, -1)
    words = b"".join(work[address].to_bytes(2, "little") for address in (COUNT, WRITE, FRAMES, CAMERA))
    out = (bytes(buffer.data[:RING]) + bytes(work.data[cars.ENTRIES:cars.ENTRIES + ENTRIES_BYTES]) + words
           + bytes(buffer.data[LOG_AT:LOG_AT + LOG_BYTES]) + work[LOG_START].to_bytes(2, "little")
           + bytes([work.data[LEADER_FLAG], work.data[SESSION]]))
    assert len(out) == SIZE
    return out


def load(m, buffer, data):
    """0BBEA: put the file in the recording and the data of the car; `ValueError` if it is too short (the original then starts the recording again and says so)."""
    if len(data) < SIZE:
        raise ValueError("the replay file is too short")
    position = 0

    def take(count):
        nonlocal position
        piece = data[position:position + count]
        position += count
        return piece
    buffer.data[:RING] = take(RING)
    m.data[cars.ENTRIES:cars.ENTRIES + ENTRIES_BYTES] = take(ENTRIES_BYTES)
    for address in (COUNT, WRITE, FRAMES, CAMERA):
        m[address] = int.from_bytes(take(2), "little")
    buffer.data[LOG_AT:LOG_AT + LOG_BYTES] = take(LOG_BYTES)
    m[LOG_START] = int.from_bytes(take(2), "little")
    m.data[LEADER_FLAG] = take(1)[0]
    m.data[FILE_SESSION] = take(1)[0]
    relocate(m, +1)
    m.data[SAVED_SESSION] = m.data[SESSION]
    m.data[LOADED] = 1


def forget(m, buffer):
    """0BAC8 (after the replay of a loaded file) and 0BC01 (a file that cannot be read): the recording starts again and the session is the one of the game."""
    recording.start(m, buffer)
    if m.data[LOADED] == 1:
        m.data[LOADED] = 0
        m.data[SESSION] = m.data[SAVED_SESSION]
