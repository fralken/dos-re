"""The file of the Instant Replay (`replay/file.py`): the game's own file `REPLAY` loads, goes back to the same bytes, and a replay saved from the rebuilt demo loads
again with the same cars; the loaded tape can be played."""
import sys

from indy500.core import gamefiles
from indy500.core.memory import Memory
from indy500.engine import boot
from indy500.engine.demo import Demo
from indy500.gameplay import recording
from indy500.replay import cars, play
from indy500.replay import file as replay_file


def main():
    original = gamefiles.read("REPLAY")
    assert len(original) == replay_file.SIZE, len(original)
    m, buffer = Memory(boot.data_image()), recording.new_buffer()
    replay_file.load(m, buffer, original)
    assert m.data[replay_file.LOADED] == 1 and m[replay_file.COUNT] == 33, "the counts of the cars"
    for index in range(33):                       # the pointers are addresses of the entries and of the records of the cars again
        entry = cars.ENTRIES + cars.ENTRY_BYTES * index
        assert cars.PLAYER <= m[entry + 6] < cars.PLAYER + 33 * cars.RECORD_BYTES and (m[entry + 6] - cars.PLAYER) % cars.RECORD_BYTES == 0
    # the file again, without the rebuild of the entries (AA7E) that `save` makes: the same bytes
    again = Memory(bytearray(m.data))
    replay_file.relocate(again, -1)
    words = b"".join(again[a].to_bytes(2, "little") for a in (replay_file.COUNT, replay_file.WRITE, replay_file.FRAMES, replay_file.CAMERA))
    rebuilt = (bytes(buffer.data[:replay_file.RING]) + bytes(again.data[cars.ENTRIES:cars.ENTRIES + replay_file.ENTRIES_BYTES]) + words
               + bytes(buffer.data[replay_file.LOG_AT:replay_file.LOG_AT + replay_file.LOG_BYTES]) + again[replay_file.LOG_START].to_bytes(2, "little")
               + bytes([again.data[replay_file.LEADER_FLAG], again.data[replay_file.FILE_SESSION]]))
    assert rebuilt == original, "the game's file goes back to the same bytes"
    play.start(m)                                 # the tape of the file can be played: the frames are there
    assert m[play.NEWEST] != m[play.OLDEST] or m[recording.FRAMES] > 1
    # a replay saved from the rebuilt demo
    demo = Demo(2520)
    for _ in range(40):
        demo.step()
    data = replay_file.save(demo.m, demo.buffer)
    assert len(data) == replay_file.SIZE
    m2, buffer2 = Memory(boot.data_image()), recording.new_buffer()
    replay_file.load(m2, buffer2, data)
    assert bytes(buffer2.data[:replay_file.RING]) == bytes(demo.buffer.data[:replay_file.RING]), "the ring"
    assert m2[replay_file.WRITE] == demo.m[replay_file.WRITE] and m2[replay_file.FRAMES] == demo.m[replay_file.FRAMES]
    try:
        replay_file.load(m2, buffer2, data[:1000])
    except ValueError:
        pass
    else:
        raise AssertionError("a short file is refused")
    print("replay file: the game's file", len(original), "bytes loads and goes back to the same bytes; a saved demo loads again")


if __name__ == "__main__":
    sys.exit(main())
