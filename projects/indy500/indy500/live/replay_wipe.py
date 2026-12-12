"""The rolling line at the end of the Instant Replay tape (driver entry 64h) of the running game (Spice86) against the rebuild.

    python3 -m indy500.live.replay_wipe capture   wait for an end of tape and read the two pages of the EGA at the rows 0, 20, 40 and 60 -> work/indy500/wipe_frames.json
    python3 -m indy500.live.replay_wipe check     apply `gfx.wipe_line` to the pages of the first row and compare with the displayed page of the later rows (byte for byte)

The main loop of the game calls the entry 64h with the counter `3082` = 0, 2 ... 7Ah (the call is at 0C71, AX is the row). It copies two scan lines from the hidden page
(`[12]`) to the displayed one (`[14]`) with the latches and fills the two below with colour 15. The roles of A000 and A200 change after every wipe.
"""
import json
import pathlib
import sys
import time

from indy500.core.gamefiles import WORK
from indy500.live import link
from indy500.hardware.ega import GRAPHICS_ADDRESS, GRAPHICS_DATA, READ_MAP

FILE = WORK / "wipe_frames.json"
CALL = 0x0C71
ROWS = {0, 20, 40, 60}
PAGE_BYTES = 0x1F40


def stop_state(seconds=10):
    end = time.time() + seconds
    while time.time() < end:
        try:
            first = link.call("read_cpu_state")
            time.sleep(0.03)
            second = link.call("read_cpu_state")
        except OSError:
            continue
        if second["Cycles"] == first["Cycles"]:
            return second
    return None


def read_page(segment):
    pages = []
    for plane in range(4):
        link.call("write_io_port", {"port": GRAPHICS_ADDRESS, "value": READ_MAP})
        link.call("write_io_port", {"port": GRAPHICS_DATA, "value": plane})
        data = b""
        for offset in range(0, PAGE_BYTES, 0x1000):
            part = min(0x1000, PAGE_BYTES - offset)
            data += bytes.fromhex(link.call("read_memory", {"segment": segment, "offset": offset, "length": part})["Data"])
        pages.append(data.hex())
    link.call("write_io_port", {"port": GRAPHICS_ADDRESS, "value": READ_MAP})
    link.call("write_io_port", {"port": GRAPHICS_DATA, "value": 0})
    return pages


def capture(seconds=600):
    frames = {}
    try:
        link.set_breakpoints(link.CS, [CALL])
        link.call("resume_emulator")
        deadline = time.time() + seconds
        while time.time() < deadline and len(frames) < len(ROWS):
            state = stop_state(30)
            if state and state["CS"] == link.CS and state["IP"] == CALL:
                row = state["EAX"] & 0xFFFF
                if row in ROWS and str(row) not in frames:
                    frames[str(row)] = {"pages": {"A000": read_page(0xA000), "A200": read_page(0xA200)}, "page_words": link.words(0x1600, 0x12, 3), "state": link.words(0x1600, 0x3082, 3)}
                    FILE.write_text(json.dumps(frames))
                    print("captured the row", row, flush=True)
            link.call("resume_emulator")
    finally:
        link.release()


def check():
    from indy500.drivers import gfx, palette
    from indy500.hardware.ega import Ega
    frames, code = json.loads(FILE.read_text()), palette.segment()
    first = frames["0"]["pages"]
    for later in ("20", "40"):
        if later not in frames:
            continue
        ega = Ega()
        for plane in range(4):
            ega.planes[plane][0:PAGE_BYTES] = bytes.fromhex(first["A200"][plane])                          # displayed: the last frame of the tape
            ega.planes[plane][gfx.HIDDEN_PAGE:gfx.HIDDEN_PAGE + PAGE_BYTES] = bytes.fromhex(first["A000"][plane])      # hidden: the frame that comes in
        gfx.initialise(ega)
        for row in range(0, int(later), 2):
            gfx.wipe_line(ega, row, code)
        different = sum(1 for plane in range(4) for i in range(PAGE_BYTES)
                        if ega.planes[plane][i] != bytes.fromhex(frames[later]["pages"]["A200"][plane])[i])
        print(f"after the rows 0..{int(later) - 2}: {different} of {4 * PAGE_BYTES} bytes differ from the displayed page of the game")


def main():
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command == "capture":
        capture()
    elif command == "check":
        check()
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
