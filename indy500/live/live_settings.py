"""Compare the rebuilt car settings with the original running in Spice86.

Usage: python3 -m indy500.live.live_settings LOG.jsonl     (Spice86 running INDYU.EXE, MCP on port 8081)

Breakpoints at the handlers of the setting keys: ".", ",", Enter, the boost keys and the
anti-roll bar keys. At each one the memory is read, the handler runs up to its return, and
the rebuild applied to the first reading must give the second one. The game only pauses when
one of these keys is pressed. Ends when the emulator is closed.
"""
import collections, http.client, json, sys, time
from urllib.error import URLError

from indy500.live import live_tyre_forces as live
from indy500.sim import settings as s
from indy500.sim import wall_response as w
from spice86_client import call, set_breakpoints, stopped_at

CS = live.CS
UP, DOWN, ENTER, BOOST = 0x3BE8, 0x3BDC, 0x3B9E, 0x3AA0
BARS = {0x3AB6: (s.FRONT_BAR, -1), 0x3AC7: (s.FRONT_BAR, 1),
        0x3AD8: (s.REAR_BAR, -1), 0x3AE9: (s.REAR_BAR, 1)}
ENTRIES = (UP, DOWN, ENTER, BOOST, *BARS)
NAMES = {UP: ".", DOWN: ",", ENTER: "enter", BOOST: "boost", 0x3AB6: "front bar -",
         0x3AC7: "front bar +", 0x3AD8: "rear bar -", 0x3AE9: "rear bar +"}
START, LENGTH = 0x9540, 0x360
POLL = 0.02


def read(segment, offset, length):
    return bytes.fromhex(call("read_memory", {"segment": segment, "offset": offset,
                                              "length": length})["Data"])


def compare(entry, bx, before, after):
    """Return (differences, selected item), or None for a key outside the settings."""
    image = bytearray(0x10000)
    image[START:START + LENGTH] = before
    m = w.Memory(image)
    item = m[s.SELECTED]
    if entry in (UP, DOWN):
        if item < s.FUEL_ITEM:                  # the standings list, not rebuilt
            return None
        s.change(m, 1 if entry == UP else -1)
    elif entry == ENTER:
        if item < s.FUEL_ITEM:
            return None
        s.confirm(m)
    elif entry == BOOST:
        s.turbo_boost(m, (bx & 0xFF) - 1)
    else:
        s.anti_roll_bar(m, *BARS[entry])
    return {f"{START + i:04X}": [before[i], m.data[START + i], after[i]]
            for i in range(LENGTH) if m.data[START + i] != after[i]}, item


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    seen, pending = collections.Counter(), None
    with open(sys.argv[1], "a") as log:
        try:
            set_breakpoints(CS, ENTRIES)
            print("ready", flush=True)
            while True:
                offsets = ENTRIES if pending is None else (pending[2],)
                cpu = stopped_at(CS, offsets)
                if not cpu:
                    time.sleep(POLL)
                    continue
                if pending and cpu["ESP"] != pending[0]["ESP"] + 2:
                    call("resume_emulator")     # the return of a key handled in between
                    continue
                state = read(cpu["DS"], START, LENGTH)
                if pending is None:             # at a handler: stop again where it returns
                    stack = read(cpu["SS"], cpu["ESP"] & 0xFFFF, 2)
                    pending = cpu, state, stack[0] | stack[1] << 8
                    set_breakpoints(CS, (pending[2],))
                else:
                    entry, before, _ = pending
                    pending = None
                    try:
                        result = compare(entry["IP"], entry["EBX"], before, state)
                    except (ZeroDivisionError, OverflowError) as error:
                        result = {"error": repr(error)}, None
                    key = NAMES[entry["IP"]]
                    if result is None:
                        seen[key + " not a setting"] += 1
                    else:
                        differences, item = result
                        log.write(json.dumps({
                            "time": time.strftime("%H:%M:%S"), "key": key, "item": item,
                            "differences": differences,
                            "cycles": cpu["Cycles"] - entry["Cycles"],
                            "before": before.hex(), "after": state.hex()}) + "\n")
                        log.flush()
                        seen["different" if differences else "identical"] += 1
                        print(key, "item", item, differences or "identical", flush=True)
                    set_breakpoints(CS, ENTRIES)
                call("resume_emulator")
        except (URLError, ConnectionError, http.client.HTTPException):
            print("emulator closed:", dict(seen))


if __name__ == "__main__":
    main()
