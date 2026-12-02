"""Compare one whole step of the cars of the field with the original in Spice86.

Usage: python3 -m indy500.live.live_field LOG.jsonl     (Spice86 running INDYU.EXE, MCP on port 8081)

The routine 8732 (the movement, order, contacts, crashes and behaviour of all the cars for one
step) is caught at its start every 2.5 seconds, with its return address read from the stack as
its end. The rebuild (field.py) is applied to the memory read at the start and compared with
the memory at the end, byte by byte for the bytes it writes. The replay buffer and the camera
(9D63) are not rebuilt; the camera queue is read but a byte written outside the memory read is
only counted. Steps with the cars driven from their records are skipped. Ends when the
emulator is closed.
"""
import collections, http.client, json, sys, time
from urllib.error import URLError

from indy500.sim import field as f
from indy500.sim import special as s
from indy500.sim import wall_response as w
from indy500.live.link import BASE_IMAGE, CS, Written, call, release, set_breakpoints, stopped_at

BLOCKS = tuple((start, 0x1000) for start in range(0, 0x10000, 0x1000))   # the whole data segment
START = 0x8732
INTERVAL, POLL = 2.5, 0.02
LONGEST_CALL = 100000           # a call of 8732 takes about 2000 cycles; the rare longer
                                # samples (about a million) had the whole frame in them


def read(ds):
    return {start: bytes.fromhex(call("read_memory", {"segment": ds, "offset": start,
                                                      "length": length})["Data"])
            for start, length in BLOCKS}


def compare(before, after):
    image = bytearray(BASE_IMAGE)
    for start, data in before.items():
        image[start:start + len(data)] = data
    m = w.Memory(image)
    m.data = Written(image)
    m.data.touched = set()
    try:
        f.field_step(m)
    except s.NotRebuilt as error:
        return None, f"not rebuilt: {error}"
    differences, outside = {}, 0
    for address in sorted(m.data.touched):
        for start, data in after.items():
            if start <= address < start + len(data):
                if m.data[address] != data[address - start]:
                    differences[f"{address:04X}"] = [image[address], m.data[address],
                                                     data[address - start]]
                break
        else:
            outside += 1
    return differences, f"{outside} bytes outside the memory read" if outside else ""


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    with open(sys.argv[1], "a") as log:
        seen = collections.Counter()
        try:
            watch(log, seen)
        except (URLError, ConnectionError, http.client.HTTPException):
            print("emulator closed:", dict(seen))
        except OSError as error:                # a timeout: the emulator was too busy
            print("stopped:", repr(error), dict(seen))
        finally:
            release()


def watch(log, seen):
    armed, pending, sample_at = None, None, 0.0
    print("ready", flush=True)
    while True:
        wanted = (pending[2],) if pending else ((START,) if time.time() >= sample_at else ())
        if wanted != armed:
            armed = wanted
            set_breakpoints(CS, armed)
        cpu = stopped_at(CS, armed) if armed else None
        if not cpu:
            time.sleep(POLL)
            continue
        if pending is None:
            stack = bytes.fromhex(call("read_memory", {"segment": cpu["SS"],
                                                       "offset": cpu["ESP"] & 0xFFFF,
                                                       "length": 2})["Data"])
            pending = cpu, read(cpu["DS"]), int.from_bytes(stack, "little")
        else:
            entry, before, _ = pending
            pending = None
            sample_at = time.time() + INTERVAL
            if cpu["ESP"] == (entry["ESP"] + 2) & 0xFFFFFFFF:
                after = read(cpu["DS"])
                elapsed = cpu["Cycles"] - entry["Cycles"]
                try:
                    if elapsed > LONGEST_CALL:   # more than one call fell between the two stops
                        differences, note = None, f"not one call: {elapsed} cycles"
                    else:
                        differences, note = compare(before, after)
                except (RuntimeError, ZeroDivisionError, OverflowError) as error:
                    differences, note = {"error": repr(error)}, ""
                log.write(json.dumps({
                    "time": time.strftime("%H:%M:%S"), "note": note,
                    "cycles": cpu["Cycles"] - entry["Cycles"], "differences": differences,
                    "before": None if not differences else {f"{k:04X}": v.hex() for k, v in before.items()},
                    "after": None if not differences else {f"{k:04X}": v.hex() for k, v in after.items()}}) + "\n")
                log.flush()
                kind = "skipped" if differences is None else (
                    "different" if differences else "identical")
                seen[kind] += 1
                if kind != "identical" or seen[kind] in (1, 10, 100):
                    print(kind, note, dict(seen), flush=True)
        wanted = (pending[2],) if pending else ((START,) if time.time() >= sample_at else ())
        if wanted != armed:
            armed = wanted
            set_breakpoints(CS, armed)
        call("resume_emulator")


if __name__ == "__main__":
    main()
