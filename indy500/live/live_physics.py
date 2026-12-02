"""Compare a whole rebuilt physics step with the original running in Spice86.

Usage: python3 -m indy500.live.live_physics LOG.jsonl     (Spice86 running INDYU.EXE, MCP on port 8081)

Every few seconds a burst of consecutive steps is captured at 1297 and at 2CCC. For each
step the rebuild is applied to the memory read at the entry, and the bytes the blocks write
must then match those at the exit. Between two steps of a burst, the bytes changed by the
rest of the frame are noted too: they show what the step receives from outside.
The key table lies in the code segment and is read at the entry. Between bursts the
breakpoints are removed, so that the game stays playable. Start it when the car is on
track. Ends when the emulator is closed.
"""
import collections, importlib, json, sys, time
from urllib.error import URLError

from indy500.live import live_motion
from indy500.live import live_tyre_forces as live

WRITTEN = set(live_motion.WRITTEN)
WRITTEN |= live.WRITTEN                     # of the tyre forces, before the others change it
for name in ("live_controls", "live_air", "live_tyres", "live_suspension",
             "live_wheel_slip", "live_engine"):
    importlib.import_module("indy500.live." + name)
    WRITTEN |= live.WRITTEN

from indy500.sim import controls as c
from indy500.sim import physics
from indy500.sim import wall_response as w
from indy500.sim import wheel_slip as s
from indy500.sim import suspension as q
import http.client
from spice86_client import call, set_breakpoints, stopped_at

CS = live.CS
ENTRY, EXIT = 0x1297, 0x2CCC
BLOCKS = ((0x9580, 0x320), (0xA870, 0x20), (s.GRIP_CURVE, 0x90), (q.BUMP_TABLE, 0x200))
BURST = 5                                   # consecutive steps
INTERVAL = 6.0                              # seconds of free running between bursts
POLL = 0.02
MAX_CYCLES = 40000
ADDRESSES = [a for start, length in BLOCKS for a in range(start, start + length)]


def read(ds):
    return b"".join(bytes.fromhex(call(
        "read_memory", {"segment": ds, "offset": start, "length": length})["Data"])
        for start, length in BLOCKS)


def read_keys():
    table = call("read_memory", {"segment": CS, "offset": c.KEY_TABLE, "length": 128})["Data"]
    return sorted(key for key, state in enumerate(bytes.fromhex(table)) if state & 1)


def image(sample):
    data = bytearray(0x10000)
    for address, value in zip(ADDRESSES, sample):
        data[address] = value
    return data


def compare(before, after, keys):
    """Return (differences in written bytes, other differences, calls of the rebuild)."""
    m = w.Memory(image(before))
    calls = physics.physics_step(m, set(keys))
    differences = {a: [before[i], m.data[a], after[i]]
                   for i, a in enumerate(ADDRESSES) if m.data[a] != after[i]}
    written, other = [{f"{a:04X}": v for a, v in differences.items()
                       if (a in WRITTEN) == wanted} for wanted in (True, False)]
    return written, other, calls


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    seen, burst = collections.Counter(), 0
    pending = previous = None
    done = 0
    with open(sys.argv[1], "a") as log:
        try:
            set_breakpoints(CS, (ENTRY, EXIT))
            print("ready", flush=True)
            while True:
                cpu = stopped_at(CS, (ENTRY, EXIT))
                if not cpu:
                    time.sleep(POLL)
                    continue
                if cpu["IP"] == ENTRY:
                    pending = cpu, read(cpu["DS"]), read_keys()
                elif pending:
                    entry, before, keys = pending
                    pending = None
                    after = read(cpu["DS"])
                    cycles = cpu["Cycles"] - entry["Cycles"]
                    same_pass = cpu["ESP"] == entry["ESP"] and 0 <= cycles <= MAX_CYCLES
                    try:
                        differences, other, calls = compare(before, after, keys)
                    except (ZeroDivisionError, OverflowError) as error:
                        differences, other, calls = {"error": repr(error)}, {}, []
                    record = {"time": time.strftime("%H:%M:%S"), "burst": burst,
                              "step": done, "cycles": cycles, "same_pass": same_pass,
                              "keys": keys, "calls": calls, "differences": differences,
                              "other_differences": other, "before": before.hex(),
                              "after": after.hex()}
                    log.write(json.dumps(record) + "\n")
                    log.flush()
                    seen["discarded" if not same_pass else
                         "different" if differences else "identical"] += 1
                    done += 1
                    if done == BURST:
                        done, burst = 0, burst + 1
                        call("clear_breakpoints")
                        call("resume_emulator")
                        time.sleep(INTERVAL)
                        set_breakpoints(CS, (ENTRY, EXIT))
                        continue
                call("resume_emulator")
        except (URLError, ConnectionError, http.client.HTTPException):
            print("emulator closed:", dict(seen))


if __name__ == "__main__":
    main()
