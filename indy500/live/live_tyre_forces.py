"""Compare the rebuilt tyre forces with the original running in Spice86.

Usage: python3 -m indy500.live.live_tyre_forces LOG.jsonl     (Spice86 running INDYU.EXE, MCP on port 8081)

One physics step per second is captured at 26DC and at 2AC0. The rebuild is applied to
the memory read at the entry; the bytes it writes must then match those at the exit. The
breakpoints are removed between samples, so that the game stays playable.
Start it when the car is on track. Ends when the emulator is closed.
"""
import collections, http.client, json, sys, time
from pathlib import Path
from urllib.error import URLError

sys.path.insert(0, str(Path(__file__).parents[2] / "scripts"))
from spice86_client import call, set_breakpoints, stopped_at
from indy500.sim import tyre_forces as t
from indy500.sim import wall_response as w
from indy500.sim.motion import ACROSS_FORCE, ALONG_FORCE

CS = 0x17D
ENTRY, EXIT = 0x26DC, 0x2AC0
BLOCKS = ((0x9580, 0x300), (0xA870, 0x20))     # game variables, then sound variables
MAX_CYCLES = 3000                   # one pass is a few hundred instructions plus interrupts
REBUILD = t.tyre_forces             # other live checkers replace these settings
POLL = 0.02                         # seconds
INTERVAL = 1.0                      # seconds of free running between samples
WORDS = [t.SOUND_COPY, t.DEMAND, t.DEMAND + 2, t.SIGN_ALONG, t.SIGN_ACROSS, t.SHARE_ACROSS,
         t.SHARE_ALONG, t.TILT_A, t.TILT_B]
WORDS += [array + 2 * wheel for wheel in range(4) for array in
          (t.SLIDE_LIMIT, t.SLIDE_AMOUNT, t.GRIP_COPY, ACROSS_FORCE, ALONG_FORCE, t.WORK)]
WRITTEN = {address + i for address in WORDS for i in (0, 1)}
WRITTEN |= {t.SQUEAL, t.SQUEAL_PEAK, t.SQUEAL_STEP}


def read(ds):
    """Return the blocks of game memory, one after the other."""
    return b"".join(bytes.fromhex(call(
        "read_memory", {"segment": ds, "offset": start, "length": length})["Data"])
        for start, length in BLOCKS)


def compare(before, after):
    """Return (differences in written bytes, other differences)."""
    image, at = bytearray(0x10000), 0
    addresses = []
    for start, length in BLOCKS:
        image[start:start + length] = before[at:at + length]
        addresses += range(start, start + length)
        at += length
    m = w.Memory(image)
    REBUILD(m)
    differences = {a: [before[i], m.data[a], after[i]]
                   for i, a in enumerate(addresses) if m.data[a] != after[i]}
    return [{f"{a:04X}": v for a, v in differences.items() if (a in WRITTEN) == wanted}
            for wanted in (True, False)]


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    seen, pending = collections.Counter(), None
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
                    pending = cpu, read(cpu["DS"])
                elif pending:
                    entry, before = pending
                    pending = None
                    cycles = cpu["Cycles"] - entry["Cycles"]
                    same_pass = cpu["ESP"] == entry["ESP"] and 0 <= cycles <= MAX_CYCLES
                    try:
                        differences, other = compare(before, read(cpu["DS"]))
                    except (ZeroDivisionError, OverflowError) as error:
                        differences, other = {"error": repr(error)}, {}
                    log.write(json.dumps({
                        "time": time.strftime("%H:%M:%S"), "cycles": cycles,
                        "same_pass": same_pass, "differences": differences,
                        "other_changes": other, "before": before.hex()}) + "\n")
                    log.flush()
                    seen["discarded" if not same_pass else
                         "different" if differences else "identical"] += 1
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
