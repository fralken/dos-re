"""Compare the rebuilt motion step with the original running in Spice86.

Usage: python3 -m indy500.live.live_motion LOG.jsonl     (Spice86 running INDYU.EXE, MCP on port 8081)

Every physics step is captured at 2AC0 and at 2CCC. The rebuild is applied to the memory
read at the entry; the bytes it writes must then match those at the exit. The game stops
twice per step, so it runs in slow motion while this script is active.
Start it when the car is on track. Ends when the emulator is closed.
"""
import collections, http.client, json, sys, time
from urllib.error import URLError

from indy500.core import car_state
from indy500.live.link import CS, call, set_breakpoints, stopped_at
from indy500.physics import motion as p
from indy500.core.memory import Memory

ENTRY, EXIT = 0x2AC0, 0x2CCC
START, LENGTH = 0x9580, 0x300       # block of game variables used by the routine
MAX_CYCLES = 3000                   # one pass is a few hundred instructions plus interrupts
POLL = 0.05                         # seconds
WRITTEN = {address + i for address in (
    *(p.ALONG_FORCE + 2 * n for n in (2, 3)), *(p.ACROSS_FORCE + 2 * n for n in (2, 3)),
    p.LEFT_ALONG, p.RIGHT_ALONG, p.TOTAL_ALONG, p.REAR_ACROSS, p.FRONT_ACROSS,
    p.TOTAL_ACROSS, p.PREVIOUS_YAW_RATE, p.FOURTH_WHEEL_STATE, car_state.VELOCITY_X, car_state.VELOCITY_Y,
    car_state.YAW_RATE, car_state.HEADING, car_state.MOVE_X, car_state.MOVE_Y, car_state.VELOCITY_ANGLE, car_state.SPEED) for i in (0, 1)}
WRITTEN |= {car_state.X_FRACTION + i for i in range(3)} | {car_state.Y_FRACTION + i for i in range(3)}


def read(ds):
    data = call("read_memory", {"segment": ds, "offset": START, "length": LENGTH})["Data"]
    return bytes.fromhex(data)


def compare(before, after):
    """Return (differences in written bytes, other differences)."""
    image = bytearray(0x10000)
    image[START:START + LENGTH] = before
    m = Memory(image)
    p.step(m)
    expected = m.data[START:START + LENGTH]
    differences = {START + i: [before[i], expected[i], after[i]]
                   for i in range(LENGTH) if expected[i] != after[i]}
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
                call("resume_emulator")
        except (URLError, ConnectionError, http.client.HTTPException):
            print("emulator closed:", dict(seen))


if __name__ == "__main__":
    main()
