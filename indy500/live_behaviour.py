"""Compare the rebuilt driving behaviour of the other cars with the original in Spice86.

Usage: live_behaviour.py LOG.jsonl     (Spice86 running INDYU.EXE, MCP on port 8081)

The behaviour 8A66 is called through a pointer (89BD) for four cars a step. Every 2.5 seconds
a few calls are caught at their start, and at their end: the return to 89BF, or the call of
9C68 (8A9F) after an incident. The rebuild is applied to the memory read at the start and
compared with the memory at the end and with the lateral position returned in AX. Best used
during a race. Ends when the emulator is closed.
"""
import collections, http.client, json, sys, time
from urllib.error import URLError

import behaviour as b
import live_tyre_forces as live
import wall_response as w
from live_laps import Written, _BASE
from spice86_client import call, set_breakpoints, stopped_at

CS = live.CS
BLOCKS = ((0x9540, 0xA320 - 0x9540), (0xA500, 0x40))
START, RETURN, INCIDENT = 0x8A66, 0x89BF, 0x8A9F
INTERVAL, CALLS, POLL = 2.5, 6, 0.02


def read(ds):
    return {start: bytes.fromhex(call("read_memory", {"segment": ds, "offset": start,
                                                      "length": length})["Data"])
            for start, length in BLOCKS}


def compare(car, before, after, ax, incident):
    image = bytearray(_BASE)
    for start, data in before.items():
        image[start:start + len(data)] = data
    m = w.Memory(image)
    m.data = Written(image)
    m.data.touched = set()
    try:
        result, expected = b.drive(m, car), False
    except b.Incident:
        result, expected = None, True
    differences = {}
    if expected != incident:
        differences["incident"] = [expected, incident]
    elif not incident and result != ax:
        differences["returned"] = [result, ax]
    for address in sorted(m.data.touched):
        for start, data in after.items():
            if start <= address < start + len(data):
                if m.data[address] != data[address - start]:
                    differences[f"{address:04X}"] = [image[address], m.data[address],
                                                     data[address - start]]
                break
        else:
            differences[f"{address:04X}"] = "not read"
    return differences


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
    armed, pending, taken, sample_at = None, None, CALLS, 0.0
    print("ready", flush=True)
    while True:
        if time.time() >= sample_at:
            taken, sample_at = 0, time.time() + INTERVAL
        wanted = (RETURN, INCIDENT) if pending else ((START,) if taken < CALLS else ())
        if wanted != armed:
            armed = wanted
            set_breakpoints(CS, armed)
        cpu = stopped_at(CS, armed) if armed else None
        if not cpu:
            time.sleep(POLL)
            continue
        if pending is None:
            pending = cpu, read(cpu["DS"])
        else:
            entry, before = pending
            pending = None
            incident = cpu["IP"] == INCIDENT
            if incident or cpu["ESP"] == (entry["ESP"] + 2) & 0xFFFFFFFF:
                after = read(cpu["DS"])
                car = entry["ESI"] & 0xFFFF
                try:
                    differences = compare(car, before, after, cpu["EAX"] & 0xFFFF, incident)
                except (RuntimeError, ZeroDivisionError, OverflowError) as error:
                    differences = {"error": repr(error)}
                log.write(json.dumps({
                    "time": time.strftime("%H:%M:%S"),
                    "part": "incident" if incident else "behaviour",
                    "cycles": cpu["Cycles"] - entry["Cycles"], "differences": differences,
                    "car": car, "returned": cpu["EAX"] & 0xFFFF,
                    "before": {f"{k:04X}": v.hex() for k, v in before.items()},
                    "after": {f"{k:04X}": v.hex() for k, v in after.items()}}) + "\n")
                log.flush()
                name = "incident" if incident else "behaviour"
                seen[name + (" different" if differences else " identical")] += 1
                taken += 1
                if differences or seen[name + " identical"] in (1, 10, 100):
                    print(name, "different" if differences else "identical", dict(seen),
                          flush=True)
        wanted = (RETURN, INCIDENT) if pending else ((START,) if taken < CALLS else ())
        if wanted != armed:
            armed = wanted
            set_breakpoints(CS, armed)
        call("resume_emulator")


if __name__ == "__main__":
    main()
