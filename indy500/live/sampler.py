"""The loop that samples one routine of the running game and compares the rebuild with it.

A comparison is a small module that sets ENTRY, EXIT, REBUILD, WRITTEN (and, where it differs
from the default, BLOCKS, MAX_CYCLES and INTERVAL) on this module and calls main(). At the entry
the memory is read; at the exit the rebuild applied to the first image must give, in the bytes
of WRITTEN, those of the second. The breakpoints are removed between samples, so that the game
stays playable. Ends when the emulator is closed.
"""
import collections, http.client, json, sys, time
from urllib.error import URLError

from indy500.live.link import CS, call, set_breakpoints, stopped_at
from indy500.sim import wall_response as w

ENTRY = EXIT = REBUILD = None       # set by the comparison
WRITTEN = set()                     # set by the comparison
BLOCKS = ((0x9580, 0x300), (0xA870, 0x20))     # game variables, then sound variables
MAX_CYCLES = 3000                   # one pass is a few hundred instructions plus interrupts
POLL = 0.02                         # seconds
INTERVAL = 1.0                      # seconds of free running between samples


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
