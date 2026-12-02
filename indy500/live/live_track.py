"""Compare the rebuilt track geometry with the original running in Spice86.

Usage: python3 -m indy500.live.live_track LOG.jsonl     (Spice86 running INDYU.EXE, MCP on port 8081)

Every 2.5 seconds one frame is sampled: the position part between 2D01 and 2EAE, then the
direction routine between its call at 30AF and the return to 30B2. The rebuild is applied
to the memory read before each part and compared with the memory after it. Between samples
the breakpoints are removed, so that the game stays playable. Start it when the car is on
track. Ends when the emulator is closed.
"""
import collections, http.client, json, sys, time
from urllib.error import URLError

from indy500.live import live_tyre_forces as live
from indy500.sim import track as k
from indy500.sim import wall_response as w
from spice86_client import call, set_breakpoints, stopped_at

CS = live.CS
POSITION, POSITION_END, DIRECTION, DIRECTION_END = 0x2D01, 0x2EAE, 0x30AF, 0x30B2
BREAKPOINTS = (POSITION, POSITION_END, DIRECTION, DIRECTION_END)
INTERVAL = 2.5                              # seconds of free running between samples
POLL = 0.02
MAX_CYCLES = 3000
START, LENGTH = 0x9580, 0x320


def words(*addresses):
    return {address + i for address in addresses for i in (0, 1)}


PARTS = {   # entry: (exit, name, bytes written)
    POSITION: (POSITION_END, "position", words(k.ALONG_LAP, k.LATERAL, k.LIMIT_INNER,
                                               k.LIMIT_OUTER)),
    DIRECTION: (DIRECTION_END, "direction", words(k.TRACK_ANGLE, k.ACROSS_SLOPE,
                                                  k.ALONG_SLOPE, k.ROAD_HEIGHT)),
}


def read(ds):
    return bytes.fromhex(call("read_memory", {"segment": ds, "offset": START,
                                              "length": LENGTH})["Data"])


def compare(entry, registers, before, after):
    """Return (differences in written bytes, other differences)."""
    image = bytearray(0x10000)
    image[START:START + LENGTH] = before
    m = w.Memory(image)
    if entry == POSITION:
        k.track_position(m)
    else:
        k.track_direction(m, registers["EAX"] & 0xFFFF, registers["EBX"] & 0xFFFF)
    differences = {START + i: [before[i], m.data[START + i], after[i]]
                   for i in range(LENGTH) if m.data[START + i] != after[i]}
    written = PARTS[entry][2]
    return [{f"{a:04X}": v for a, v in differences.items() if (a in written) == wanted}
            for wanted in (True, False)]


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    seen, wanted, pending = collections.Counter(), POSITION, None
    with open(sys.argv[1], "a") as log:
        try:
            set_breakpoints(CS, BREAKPOINTS)
            print("ready", flush=True)
            while True:
                cpu = stopped_at(CS, BREAKPOINTS)
                if not cpu:
                    time.sleep(POLL)
                    continue
                if cpu["IP"] == wanted:
                    pending = cpu, read(cpu["DS"])
                elif pending and cpu["IP"] == PARTS[wanted][0]:
                    entry, before = pending
                    pending = None
                    after = read(cpu["DS"])
                    cycles = cpu["Cycles"] - entry["Cycles"]
                    same_pass = cpu["ESP"] == entry["ESP"] and 0 <= cycles <= MAX_CYCLES
                    try:
                        differences, other = compare(wanted, entry, before, after)
                    except (ZeroDivisionError, OverflowError) as error:
                        differences, other = {"error": repr(error)}, {}
                    name = PARTS[wanted][1]
                    log.write(json.dumps({
                        "time": time.strftime("%H:%M:%S"), "part": name, "cycles": cycles,
                        "same_pass": same_pass, "differences": differences,
                        "other_changes": other, "ax": entry["EAX"] & 0xFFFF,
                        "bx": entry["EBX"] & 0xFFFF, "before": before.hex(),
                        "after": after.hex()}) + "\n")
                    log.flush()
                    seen[name + (" discarded" if not same_pass else
                                 " different" if differences else " identical")] += 1
                    wanted = DIRECTION if wanted == POSITION else POSITION
                    if wanted == POSITION:
                        call("clear_breakpoints")
                        call("resume_emulator")
                        time.sleep(INTERVAL)
                        set_breakpoints(CS, BREAKPOINTS)
                        continue
                call("resume_emulator")
        except (URLError, ConnectionError, http.client.HTTPException):
            print("emulator closed:", dict(seen))


if __name__ == "__main__":
    main()
