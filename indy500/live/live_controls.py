"""Compare the rebuilt controls with the original running in Spice86.

Usage: python3 -m indy500.live.live_controls LOG.jsonl     (Spice86 running INDYU.EXE, MCP on port 8081)

Samples one physics step every 1.5 seconds between 1297 and 14C9, like
sampler.py, which provides the sampling loop. The key table lies in the code
segment, so it is read too and stored after the data blocks. Sampling is sparse because key
releases may be lost while the emulator is paused. Start it when the car is on track. Ends
when the emulator is closed.
"""
from indy500.physics import controls as c
from indy500.live import sampler as live
from indy500.physics import wall_response as w

KEY_BYTES = 128
read_data = live.read
held = set()


def read(ds):
    table = live.call("read_memory", {"segment": live.CS, "offset": c.KEY_TABLE,
                                      "length": KEY_BYTES})["Data"]
    return read_data(ds) + bytes.fromhex(table)


def keys_in(sample):
    return {key for key, state in enumerate(sample[-KEY_BYTES:]) if state & 1}


compare_data = live.compare


def compare(before, after):
    held.clear()
    held.update(keys_in(before))
    return compare_data(before, after)


WORDS = [w.STEERING, c.INPUT_MODE, c.HOLD_SPEED, c.PREVIOUS_HOLD, c.THROTTLE, c.BRAKE,
         c.REVERSE]

live.__doc__ = __doc__
live.ENTRY, live.EXIT = 0x1297, 0x14C9
live.BLOCKS = ((0x9580, 0x320), (0xA870, 0x20))
live.MAX_CYCLES = 8000
live.INTERVAL = 1.5
live.REBUILD = lambda m: c.controls(m, held)
live.read, live.compare = read, compare
WRITTEN = live.WRITTEN = {address + i for address in WORDS for i in (0, 1)} | {c.REDRAW_MARK}

if __name__ == "__main__":
    live.main()
