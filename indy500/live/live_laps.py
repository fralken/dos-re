"""Compare the rebuilt laps, pit box and session start with the original in Spice86.

Usage: python3 -m indy500.live.live_laps LOG.jsonl     (Spice86 running INDYU.EXE, MCP on port 8081)

Breakpoints catch every crossing of the finish line (31E0 to 32CC), every change of the pit
box flag (332A to 3353) and every start of a session (38A1 to 3A5A); every 2.5 seconds a
whole pass from 312F to 3353 is sampled too. At each, the rebuild is applied to the memory
read at the first address and compared with the memory at the second. Differences in bytes
the rebuild writes are reported; other changed bytes are logged apart. Start it when the car
is on track or in the pit. Ends when the emulator is closed.
"""
import collections, http.client, json, sys, time
from urllib.error import URLError

from indy500.sim import laps as g
from indy500.live import live_tyre_forces as live
from indy500.sim import session
from indy500.sim import wall_response as w
from indy500.sim.fixed_math import DATA_SEGMENT, _table
from spice86_client import call, set_breakpoints, stopped_at

CS = live.CS
SAMPLE, CROSSING, PIT_CHANGE, START = 0x312F, 0x31E0, 0x332A, 0x38A1
PARTS = {SAMPLE: (0x3353, "sample"), CROSSING: (0x32CC, "crossing"),
         PIT_CHANGE: (0x3353, "pit change"), START: (0x3A5A, "start")}
EVENTS = (CROSSING, PIT_CHANGE, START)
INTERVAL = 2.5
POLL = 0.02
FIRST, LENGTH = 0x9540, 0xA320 - 0x9540


class Written(bytearray):
    """A memory image that remembers which bytes were stored."""

    def __setitem__(self, index, value):
        if isinstance(index, slice):
            self.touched.update(range(*index.indices(len(self))))
        else:
            self.touched.add(index)
        super().__setitem__(index, value)


def read(ds):
    return bytes.fromhex(call("read_memory", {"segment": ds, "offset": FIRST,
                                              "length": LENGTH})["Data"])


_BASE = bytes(_table(DATA_SEGMENT, 0, 0xFFFF, "B")).ljust(0x10000, b"\0")


def compare(entry, before, after):
    """Return (differences in written bytes, other changes, calls)."""
    image = bytearray(_BASE)
    image[FIRST:FIRST + LENGTH] = before
    m = w.Memory(image)
    m.data = Written(image)
    m.data.touched = set()
    if entry == SAMPLE:
        calls = g.laps_and_pit(m)
    elif entry == CROSSING:
        calls = g.count_lap(m)
    elif entry == PIT_CHANGE:
        # Entered after the comparison of the two flags, which found them different.
        calls = g.pit_board(m)
    else:
        session.start_session_from_position(m)
        calls = []
    differences, other = {}, {}
    for i in range(LENGTH):
        address = FIRST + i
        if address in m.data.touched:
            if m.data[address] != after[i]:
                differences[f"{address:04X}"] = [before[i], m.data[address], after[i]]
        elif before[i] != after[i]:
            other[f"{address:04X}"] = [before[i], after[i]]
    return differences, other, calls


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    with open(sys.argv[1], "a") as log:
        seen = collections.Counter()
        try:
            watch(log, seen)
        except (URLError, ConnectionError, http.client.HTTPException):
            print("emulator closed:", dict(seen))


def watch(log, seen):
    armed, pending, sample_at = None, None, 0.0
    print("ready", flush=True)
    while True:
        if pending:
            wanted = (PARTS[pending[0]["IP"]][0],)
        else:
            wanted = EVENTS + ((SAMPLE,) if time.time() >= sample_at else ())
        if wanted != armed:
            armed = wanted
            set_breakpoints(CS, armed)
        cpu = stopped_at(CS, armed)
        if not cpu:
            time.sleep(POLL)
            continue
        if pending is None:
            pending = cpu, read(cpu["DS"])
        elif cpu["ESP"] == pending[0]["ESP"]:
            entry, before = pending
            pending = None
            after = read(cpu["DS"])
            name = PARTS[entry["IP"]][1]
            try:
                differences, other, calls = compare(entry["IP"], before, after)
            except (ZeroDivisionError, OverflowError) as error:
                differences, other, calls = {"error": repr(error)}, {}, []
            log.write(json.dumps({
                "time": time.strftime("%H:%M:%S"), "part": name,
                "cycles": cpu["Cycles"] - entry["Cycles"], "differences": differences,
                "other_changes": other, "calls": calls, "si": entry["ESI"] & 0xFFFF,
                "before": before.hex(), "after": after.hex()}) + "\n")
            log.flush()
            seen[name + (" different" if differences else " identical")] += 1
            if name != "sample":
                print(name, "different" if differences else "identical", flush=True)
            else:
                sample_at = time.time() + INTERVAL
        # Remove the breakpoints before resuming, so that the next ones are in place.
        wanted = (PARTS[pending[0]["IP"]][0],) if pending else \
            EVENTS + ((SAMPLE,) if time.time() >= sample_at else ())
        if wanted != armed:
            armed = wanted
            set_breakpoints(CS, armed)
        call("resume_emulator")


if __name__ == "__main__":
    main()
