"""Compare the rebuilt contacts between cars with the original in Spice86.

Usage: python3 -m indy500.live.live_contacts LOG.jsonl     (Spice86 running INDYU.EXE, MCP on port 8081)

Every call of the contact tests 9AA0 and 9AB8 is caught at its start, with the return address
read from the stack as its end. The rebuild is applied to the memory read at the start and
compared with the memory at the end and with the carry returned. The graphical effect C8D1
is not rebuilt: its writes outside the compared memory are ignored. Best used in a race
with contacts. Ends when the emulator is closed.
"""
import collections, http.client, json, sys, time
from urllib.error import URLError

from indy500.sim import crash as k
from indy500.sim import wall_response as w
from indy500.live.link import BASE_IMAGE, CS, Written, call, release, set_breakpoints, stopped_at

BLOCKS = tuple((start, 0x1000) for start in range(0, 0x10000, 0x1000))   # the whole data segment
ENTRIES = (0x9AA0, 0x9AB8)
POLL = 0.02


def read(ds):
    return {start: bytes.fromhex(call("read_memory", {"segment": ds, "offset": start,
                                                      "length": length})["Data"])
            for start, length in BLOCKS}


def compare(entry, cpu, before, after, carry):
    image = bytearray(BASE_IMAGE)
    for start, data in before.items():
        image[start:start + len(data)] = data
    m = w.Memory(image)
    m.data = Written(image)
    m.data.touched = set()
    car, other, distance = (cpu[r] & 0xFFFF for r in ("ESI", "EDI", "EBP"))
    function = k.collide if entry == 0x9AA0 else k.collide_near
    touching, _ = function(m, car, other, distance)
    differences = {}
    if touching != carry:
        differences["carry"] = [touching, carry]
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
        except OSError as error:                # a timeout: the emulator was too busy
            print("stopped:", repr(error), dict(seen))
        finally:
            release()


def watch(log, seen):
    armed, pending = None, None
    print("ready", flush=True)
    while True:
        wanted = (pending[2],) if pending else ENTRIES
        if wanted != armed:
            armed = wanted
            set_breakpoints(CS, armed)
        cpu = stopped_at(CS, armed)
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
            if cpu["ESP"] == (entry["ESP"] + 2) & 0xFFFFFFFF:
                after = read(cpu["DS"])
                name = f"{entry['IP']:04X}"
                try:
                    if cpu["Cycles"] - entry["Cycles"] > 100000:     # more than one call
                        differences = None
                    else:
                        differences = compare(entry["IP"], entry, before, after,
                                              bool(cpu["CarryFlag"]))
                except (RuntimeError, ZeroDivisionError, OverflowError) as error:
                    differences = {"error": repr(error)}
                log.write(json.dumps({
                    "time": time.strftime("%H:%M:%S"), "entry": name,
                    "cycles": cpu["Cycles"] - entry["Cycles"], "differences": differences,
                    "registers": {r: entry[r] & 0xFFFF for r in ("ESI", "EDI", "EBP")},
                    "before": None if not differences else {f"{k_:04X}": v.hex() for k_, v in before.items()},
                    "after": None if not differences else {f"{k_:04X}": v.hex() for k_, v in after.items()}}) + "\n")
                log.flush()
                kind = name + (" skipped" if differences is None else " different" if differences else " identical")
                seen[kind] += 1
                if differences or seen[kind] in (1, 10, 100):
                    print(kind, dict(seen), flush=True)
        wanted = (pending[2],) if pending else ENTRIES
        if wanted != armed:
            armed = wanted
            set_breakpoints(CS, armed)
        call("resume_emulator")


if __name__ == "__main__":
    main()
