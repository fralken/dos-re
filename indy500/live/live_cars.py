"""Compare the rebuilt car movement, order and steering with the original in Spice86.

Usage: python3 -m indy500.live.live_cars LOG.jsonl     (Spice86 running INDYU.EXE, MCP on port 8081)

Breakpoints catch every lap completed by a car (8712 to 872B) and every change of the race
order (87AF to 87E6, 8844 to 887B); every 2.5 seconds a whole pass of movement (8735 to
888B) and a few calls of the steering (89BF to 8A65) are sampled too. At each, the rebuild
is applied to the memory read at the first address and compared with the memory at the
second. Differences in bytes the rebuild writes are reported. Best used during a race.
Ends when the emulator is closed.
"""
import collections, http.client, json, sys, time
from urllib.error import URLError

from indy500.sim import cars as c
from indy500.live import live_tyre_forces as live
from indy500.sim import wall_response as w
from indy500.live.live_laps import Written, _BASE
from spice86_client import call, set_breakpoints, stopped_at

CS = live.CS
BLOCKS = ((0x15DC, 2), (0x9540, 0xA320 - 0x9540))
MOVE, CROSSING, PASSING, SORTING, STEER = 0x8735, 0x8712, 0x87AF, 0x8844, 0x89BF
PARTS = {MOVE: (0x888B, "move"), CROSSING: (0x872B, "crossing"),
         PASSING: (0x87E6, "overtake at the line"), SORTING: (0x887B, "overtake"),
         STEER: (0x8A65, "steer")}
EVENTS = (CROSSING, PASSING, SORTING)
INTERVAL, STEERS, POLL = 2.5, 4, 0.02


def read(ds):
    return {start: bytes.fromhex(call("read_memory", {"segment": ds, "offset": start,
                                                      "length": length})["Data"])
            for start, length in BLOCKS}


def compare(entry, cpu, before, after):
    """Return the differences in the bytes the rebuild writes."""
    image = bytearray(_BASE)
    for start, data in before.items():
        image[start:start + len(data)] = data
    m = w.Memory(image)
    m.data = Written(image)
    m.data.touched = set()
    si, di = cpu["ESI"] & 0xFFFF, cpu["EDI"] & 0xFFFF
    if entry == MOVE:
        c.move_cars(m)
    elif entry == CROSSING:
        c.crossed_line(m, si)
    elif entry in (PASSING, SORTING):
        c._overtake(m, si, di)
    else:
        c.steer(m, si, cpu["EAX"] & 0xFFFF)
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
    armed, pending = None, None
    due, steers, sample_at = {MOVE, STEER}, 0, 0.0
    print("ready", flush=True)
    while True:
        if time.time() >= sample_at:
            due, steers, sample_at = {MOVE, STEER}, 0, time.time() + INTERVAL
        wanted = (PARTS[pending[0]["IP"]][0],) if pending else EVENTS + tuple(sorted(due))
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
                differences = compare(entry["IP"], entry, before, after)
            except (RuntimeError, ZeroDivisionError, OverflowError) as error:
                differences = {"error": repr(error)}
            log.write(json.dumps({
                "time": time.strftime("%H:%M:%S"), "part": name,
                "cycles": cpu["Cycles"] - entry["Cycles"], "differences": differences,
                "registers": {r: entry[r] & 0xFFFF for r in ("EAX", "ESI", "EDI")},
                "before": {f"{k:04X}": v.hex() for k, v in before.items()},
                "after": {f"{k:04X}": v.hex() for k, v in after.items()}}) + "\n")
            log.flush()
            seen[name + (" different" if differences else " identical")] += 1
            if differences or seen[name + " identical"] in (1, 10, 100):
                print(name, "different" if differences else "identical", dict(seen),
                      flush=True)
            if entry["IP"] == MOVE:
                due.discard(MOVE)
            elif entry["IP"] == STEER:
                steers += 1
                if steers >= STEERS:
                    due.discard(STEER)
        # Remove the breakpoints before resuming, so that the next ones are in place.
        wanted = (PARTS[pending[0]["IP"]][0],) if pending else EVENTS + tuple(sorted(due))
        if wanted != armed:
            armed = wanted
            set_breakpoints(CS, armed)
        call("resume_emulator")


if __name__ == "__main__":
    main()
