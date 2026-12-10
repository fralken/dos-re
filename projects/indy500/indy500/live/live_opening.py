"""The credit screens of the running game (Spice86) against the rebuilt opening.

    python3 -m indy500.live.live_opening

The game must be at the credits (started with /A, running). Each time the script pointer (`0390`) changes, the four planes of both pages are read
from the video memory and compared with the screen that `menus.opening` makes for the record just shown. Prints, for each pointer, the number of bytes
that differ on each page and stops after the last record.
"""
import sys
import time

from indy500.core import gamefiles
from indy500.core.memory import Memory
from indy500.drivers import palette
from indy500.engine.boot import data_image
from indy500.hardware.ega import Ega
from indy500.live import link
from indy500.live.replay_frames import read
from indy500.menus import opening

DS = 0x1600


def pages():
    """The planes of the pages at A000 and A200 (8000 bytes each) through the read map select; the read map is put back."""
    result = {}
    for page, segment in (("A000", 0xA000), ("A200", 0xA200)):
        planes = []
        for plane in range(4):
            link.call("write_io_port", {"port": 0x3CE, "value": 4})
            link.call("write_io_port", {"port": 0x3CF, "value": plane})
            planes.append(read(segment, 0, 0x1F40))
        result[page] = planes
    link.call("write_io_port", {"port": 0x3CE, "value": 4})
    link.call("write_io_port", {"port": 0x3CF, "value": 0})
    return result


def rebuilt_screens():
    """For each pointer value the script reaches, the planes of the screen after the record before it was shown."""
    m, ega, code = Memory(data_image()), Ega(), palette.segment()
    opening.start(m, ega, gamefiles.read("INDY.1"))
    screens, pointer = {}, opening.SCRIPT
    while pointer + 2 < opening.END:                 # the last record (PLEASE WAIT.) is on the screen only while the game loads: not compared
        opening.show(m, ega, code, m[pointer])
        pointer += 2
        screens[pointer] = [bytes(p[:0x1F40]) for p in ega.planes]
    return screens


def main():
    expected = rebuilt_screens()
    seen = {}
    deadline = time.time() + 120
    while time.time() < deadline and len(seen) < len(expected):
        link.call("pause_emulator")
        pointer = link.words(DS, opening.POINTER, 1)[0]
        if pointer in expected and pointer not in seen:
            live = pages()
            seen[pointer] = {page: sum(a != b for plane in range(4) for a, b in zip(live[page][plane], expected[pointer][plane])) for page in live}
            print(f"pointer {pointer:04X}: bytes that differ  A000 {seen[pointer]['A000']}  A200 {seen[pointer]['A200']}")
        link.call("resume_emulator")
        time.sleep(0.15)
    link.release()
    if len(seen) < len(expected):
        sys.exit(f"only {len(seen)} of {len(expected)} screens were seen")


if __name__ == "__main__":
    main()
