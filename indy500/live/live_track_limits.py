"""Compare the rebuilt track limit check with the original running in Spice86.

Usage: python3 -m indy500.live.live_track_limits LOG.jsonl     (Spice86 running INDYU.EXE, MCP on port 8081)

Only contacts are captured: inputs at 2ED6 (nothing has been written yet), memory and
registers at the exit 2F30. Passes without contact were compared in earlier sessions.
Spice86 aborted twice while a previous version kept changing breakpoints and polled it
often, so both breakpoints are set once and the polling is slow.
Start it when the car is on track. Ends when the emulator is closed.
"""
import collections, http.client, json, sys, time
from dataclasses import asdict
from pathlib import Path
from urllib.error import URLError

sys.path.insert(0, str(Path(__file__).parents[2] / "scripts"))
from spice86_client import call, set_breakpoints, stopped_at, words
from indy500.sim.track_limits import INNER, State, check_limits

CS = 0x17D
CONTACT, HIT_EXIT = 0x2ED6, 0x2F30
INPUTS = {"track_angle": 0x95CA, "along": 0x9592, "lateral": 0x9594, "prev_along": 0x95D0,
          "prev_lateral": 0x95D2, "inner_limit": 0x95D4, "outer_limit": 0x95D6}
OUTPUTS = (0x95D8, 0x95DC, 0x95DA)
MAX_CYCLES = 60         # the way from contact to exit has fewer instructions
POLL = 0.2              # seconds


def read(ds, addresses):
    return [words(ds, address, 1)[0] for address in addresses]


def compare(entry, state, end):
    try:
        hit = check_limits(state)
    except (ZeroDivisionError, OverflowError):
        hit = None
    expected = None if hit is None else [hit.depth, hit.angle, hit.along_shift,
                                         hit.along_shift, hit.side]
    actual = [*read(end["DS"], OUTPUTS), end["EAX"] & 0xFFFF, end["EDX"] & 0xFFFF]
    cycles = end["Cycles"] - entry["Cycles"]
    return {"time": time.strftime("%H:%M:%S"),
            "kind": "inner" if end["EDX"] & 0xFFFF == INNER else "outer",
            "same": expected == actual, "cycles": cycles,
            "same_pass": end["ESP"] == entry["ESP"] and 0 <= cycles <= MAX_CYCLES,
            "input": asdict(state), "expected": expected, "actual": actual}


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    seen, pending = collections.Counter(), None
    with open(sys.argv[1], "a") as log:
        try:
            set_breakpoints(CS, (CONTACT, HIT_EXIT))
            print("ready", flush=True)
            while True:
                cpu = stopped_at(CS, (CONTACT, HIT_EXIT))
                if not cpu:
                    time.sleep(POLL)
                    continue
                if cpu["IP"] == CONTACT:
                    values = read(cpu["DS"], INPUTS.values())
                    pending = cpu, State(**dict(zip(INPUTS, values)))
                elif pending:
                    record = compare(*pending, cpu)
                    pending = None
                    log.write(json.dumps(record) + "\n")
                    log.flush()
                    seen[record["kind"] if record["same_pass"] else "discarded"] += 1
                    seen["different"] += record["same_pass"] and not record["same"]
                call("resume_emulator")
        except (URLError, ConnectionError, http.client.HTTPException):
            print("emulator closed:", dict(seen))


if __name__ == "__main__":
    main()
