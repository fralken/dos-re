"""Frames of the Instant Replay of the running game (Spice86) against the rebuild.

    python3 -m indy500.live.replay_frames capture [FRAMES]   read the frames from the running game (the replay must be playing) -> work/indy500/replay_frames/NNN.json (the `work/` of the repository)
    python3 -m indy500.live.replay_frames state              run the rebuilt step of the replay from each frame and compare the state the game left
    python3 -m indy500.live.replay_frames pixels             draw each frame with the rebuild and compare it with the screens the game showed

A frame has the data segment and the tape at the entry of the step of the replay (`A05C`), the data segment after the camera was set (`9FBA`) and the four planes of the
displayed page of the EGA at the entry. The game shows a picture every second pass through `A05C`, and the timer changes the base of the crowd texture while a frame is drawn:
`pixels` tries the 64 bases and the next two screens and keeps the best match.
"""
import json
import pathlib
import sys
import time

from indy500.core.gamefiles import WORK
from indy500.live import link
from indy500.hardware.ega import GRAPHICS_ADDRESS, GRAPHICS_DATA, READ_MAP

DS, FOLDER = 0x1600, WORK / "replay_frames"
STEP, AFTER_CAMERA = 0xA05C, 0x9FBA


def read(segment, offset, length):
    data = b""
    while length:
        part = min(length, 0x1000)
        data += bytes.fromhex(link.call("read_memory", {"segment": segment, "offset": offset, "length": part})["Data"])
        offset, length = offset + part, length - part
    return data


def wait(offset, seconds=10):
    link.set_breakpoints(link.CS, [offset])
    link.call("resume_emulator")
    end = time.time() + seconds
    while time.time() < end:
        if link.stopped_at(link.CS, [offset]):
            return True
        time.sleep(0.05)
    return False


def read_planes(segment):
    """The four planes of 8000 bytes at `segment` through the read map select. The index of the graphics controller and the read map are put back as they were:
    the game may be about to write the register it had selected."""
    index = link.call("read_io_port", {"port": GRAPHICS_ADDRESS})["Value"]
    link.call("write_io_port", {"port": GRAPHICS_ADDRESS, "value": READ_MAP})
    read_map = link.call("read_io_port", {"port": GRAPHICS_DATA})["Value"]
    planes = []
    for plane in range(4):
        link.call("write_io_port", {"port": GRAPHICS_DATA, "value": plane})
        planes.append(read(segment, 0, 0x1F40))
    link.call("write_io_port", {"port": GRAPHICS_DATA, "value": read_map})
    link.call("write_io_port", {"port": GRAPHICS_ADDRESS, "value": index})
    return planes


def displayed_planes():
    """The four planes of the displayed page (A000)."""
    return read_planes(0xA000)


def capture(count=10):
    FOLDER.mkdir(parents=True, exist_ok=True)
    try:
        for frame in range(count):
            if not wait(STEP):
                sys.exit("the step of the replay (A05C) was not reached: is the replay playing?")
            planes = displayed_planes()
            before = read(DS, 0, 0x10000)
            tape = read(int.from_bytes(before[0x2C20:0x2C22], "little"), 0, 0x10000)
            if not wait(AFTER_CAMERA):
                sys.exit("9FBA was not reached")
            after = read(DS, 0, 0x10000)
            (FOLDER / f"{frame:03d}.json").write_text(json.dumps({"before": before.hex(), "tape": tape.hex(), "after": after.hex(), "planes": [p.hex() for p in planes]}))
            print("frame", frame, "view", before[0x2F4F], "state", before[0x2F4C], flush=True)
    finally:
        link.release()


def load():
    return [json.loads(f.read_text()) for f in sorted(FOLDER.glob("*.json"))]


# the regions of the data segment that the step of the replay writes (what the original left at 9FBA is compared with what the rebuild made)
REGIONS = {"camera 9540": (0x9540, 0x9554), "camera 2E78": (0x2E78, 0x2EC0), "frame and log 2E8E-2F50": (0x2E8E, 0x2F50), "entries 2CA6": (0x2CA6, 0x2CA6 + 14 * 33),
           "list A31E": (0xA31E, 0xA31E + 2 + 10 * 33), "wheel 96FE": (0x96FE, 0x9700), "sound A824-A88F (the timer moves some)": (0xA824, 0xA890),
           "sound 2F54-2F62": (0x2F54, 0x2F62), "far car 3089": (0x3089, 0x308A)}


def state():
    from indy500.core.memory import Memory
    from indy500.frontends.game.cockpit import Cockpit
    from indy500.replay import play
    stack, bad = Cockpit().stack, 0
    for number, frame in enumerate(load()):
        before, tape, after = (bytes.fromhex(frame[k]) for k in ("before", "tape", "after"))
        m, buffer = Memory(bytearray(before)), Memory(bytearray(tape))
        play.step(m, buffer, stack)
        twice = int.from_bytes(after[0x2E8E:0x2E90], "little") - int.from_bytes(before[0x2E8E:0x2E90], "little") == 2 * 0xC6
        if twice:                                              # the game ran the step twice before drawing
            play.step(m, buffer, stack)
        print(f"{number:03d} view {before[0x2F4F]}{' (two steps)' if twice else ''}")
        for name, (a, b) in REGIONS.items():
            different = [i for i in range(a, b) if m.data[i] != after[i]]
            if different:
                bad += 1
                print("  DIFF", name, [f"{i:04X}: game {after[i]:02X} rebuild {m.data[i]:02X}" for i in different[:8]], len(different), "bytes")
    print("regions with differences:", bad)


def screen(planes):
    import numpy as np
    rows = np.arange(200)[:, None] * 40 + np.arange(40)[None, :]
    index = np.zeros((200, 320), dtype=np.uint8)
    for number, plane in enumerate(planes):
        index |= (np.unpackbits(np.frombuffer(bytes.fromhex(plane), dtype=np.uint8)[rows], axis=1) << number).astype(np.uint8)
    return index


def pixels():
    from indy500.core.memory import Memory
    from indy500.frontends.game.cockpit import Cockpit
    frames, cockpit = load(), Cockpit()
    for k in range(len(frames) - 1):
        best = None
        for base in range(64):
            m = Memory(bytearray(bytes.fromhex(frames[k]["after"])))
            m[0x230] = base
            cockpit.render_replay(m, None, prepared=True)
            for j in (k + 1, k + 2):
                if j < len(frames):
                    different = int((cockpit.index != screen(frames[j]["planes"]))[:148].sum())
                    if best is None or different < best[0]:
                        best = (different, base, j)
        view = bytes.fromhex(frames[k]["after"])[0x2F4F]
        print(f"{k} view {view}: best {best[0]} pixels differ of {148 * 320} (rows 0-147), texture base {best[1]}, screen {best[2]}", flush=True)


def main():
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command == "capture":
        capture(int(sys.argv[2]) if len(sys.argv) > 2 else 10)
    elif command == "state":
        state()
    elif command == "pixels":
        pixels()
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
