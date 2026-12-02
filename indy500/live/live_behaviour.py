"""Compare the rebuilt behaviour and steering of the other cars with the original in Spice86.

Usage: python3 -m indy500.live.live_behaviour LOG.jsonl     (Spice86 running INDYU.EXE, MCP on port 8081)

The routine 89BA (the behaviour of a car through a pointer, then the steering) is called for
four cars a step. Every 2.5 seconds a few calls are caught at their start and at their end
(the return to 88C7). The rebuild is applied to the memory read at the start and compared
with the memory at the end. Calls that end in a crash (9614) are counted, not compared.
Best used during a race. Ends when the emulator is closed.
"""
import collections, http.client, json, sys, time
from urllib.error import URLError

from indy500.sim import behaviour as b
from indy500.sim import special as s
from indy500.live import live_tyre_forces as live
from indy500.sim import wall_response as w
from indy500.live.live_laps import Written, _BASE
from spice86_client import call, set_breakpoints, stopped_at

CS = live.CS
BLOCKS = ((0x9540, 0xA320 - 0x9540), (0xA500, 0x40))
START, RETURN = 0x89BA, 0x88C7
INTERVAL, CALLS, POLL = 2.5, 6, 0.02


def read(ds):
    return {start: bytes.fromhex(call("read_memory", {"segment": ds, "offset": start,
                                                      "length": length})["Data"])
            for start, length in BLOCKS}


def compare(car, before, after):
    """Return (differences in the bytes the rebuild writes, or the reason it was not run)."""
    image = bytearray(_BASE)
    for start, data in before.items():
        image[start:start + len(data)] = data
    m = w.Memory(image)
    m.data = Written(image)
    m.data.touched = set()
    try:
        s.car_step(m, car)
    except b.Incident:
        return None, "incident"
    except s.NotRebuilt:
        return None, "not rebuilt"
    except s.Retired:
        pass
    differences = {}
    for address in sorted(m.data.touched):
        for start, data in after.items():
            if start <= address < start + len(data):
                if m.data[address] != data[address - start]:
                    differences[f"{address:04X}"] = [image[address], m.data[address],
                                                     data[address - start]]
                break
        else:
            differences[f"{address:04X}"] = "not read"
    return differences, ""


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
        wanted = (RETURN,) if pending else ((START,) if taken < CALLS else ())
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
            car = entry["ESI"] & 0xFFFF
            if cpu["ESP"] == (entry["ESP"] + 2) & 0xFFFFFFFF and car != 0x9A5A:
                after = read(cpu["DS"])
                try:
                    differences, reason = compare(car, before, after)
                except (RuntimeError, ZeroDivisionError, OverflowError) as error:
                    differences, reason = {"error": repr(error)}, ""
                changed = sum(
                    before[0x9540][0x9A5A - 0x9540 + 0x44 * k + o] !=
                    after[0x9540][0x9A5A - 0x9540 + 0x44 * k + o]
                    for k in range(33) for o in range(0x44))
                log.write(json.dumps({
                    "time": time.strftime("%H:%M:%S"), "reason": reason,
                    "cycles": cpu["Cycles"] - entry["Cycles"], "differences": differences,
                    "car": car, "bytes changed in the records": changed,
                    "before": {f"{k:04X}": v.hex() for k, v in before.items()},
                    "after": {f"{k:04X}": v.hex() for k, v in after.items()}}) + "\n")
                log.flush()
                name = reason or ("different" if differences else "identical")
                seen[name] += 1
                taken += 1
                if differences or seen[name] in (1, 10, 100, 1000):
                    print(name, dict(seen), flush=True)
        wanted = (RETURN,) if pending else ((START,) if taken < CALLS else ())
        if wanted != armed:
            armed = wanted
            set_breakpoints(CS, armed)
        call("resume_emulator")


if __name__ == "__main__":
    main()
