"""Compare the rebuilt wall response with the original running in Spice86.

Usage: python3 -m indy500.live.live_wall_response LOG.jsonl     (Spice86 running INDYU.EXE, MCP on port 8081)

Every call of 0000:44E0 is captured at its entry and at its return. The rebuild is applied
to the memory read at the entry; the game variables must then match those at the return.
Start it when the car is on track. Ends when the emulator is closed.
"""
import collections, http.client, json, sys, time
from urllib.error import URLError

from indy500.core import car_state
from indy500.live.link import CS, call, set_breakpoints, stopped_at
from indy500.physics import wall_response as w
from indy500.core.memory import Memory

ENTRY, RETURN = 0x44E0, 0x4644
START, LENGTH = 0x9580, 0x300               # block of game variables used by the routine
TABLES, TABLES_LENGTH = w.LIGHT_TABLE, 16
MAX_CYCLES = 2000       # one call is about 460 instructions, plus timer interrupts
# Bytes that 0000:44E0 can write; other bytes of the block may change during interrupts.
WRITTEN = {address + i for address in (
    w.ALONG_SHIFT, w.PUSH_X, w.PUSH_Y, car_state.MOVE_X, car_state.MOVE_Y, car_state.IMPACT, w.HEADING_ERROR,
    w.TURN_AWAY, car_state.X, car_state.Y, car_state.VELOCITY_X, car_state.VELOCITY_Y, car_state.SPEED, car_state.VELOCITY_ANGLE,
    car_state.HEADING, car_state.YAW_RATE, car_state.SHAKE_A, car_state.SHAKE_B, car_state.STEERING) for i in (0, 1)}
WRITTEN |= {car_state.X_FRACTION, car_state.Y_FRACTION, car_state.DAMAGE_FLAGS}
POLL = 0.2              # seconds


def read(ds, offset, length):
    data = call("read_memory", {"segment": ds, "offset": offset, "length": length})["Data"]
    return bytes.fromhex(data)


def compare(before, tables, after):
    """Return (events, differences in written bytes, other differences)."""
    image = bytearray(0x10000)
    image[START:START + LENGTH] = before
    image[TABLES:TABLES + TABLES_LENGTH] = tables
    m = Memory(image)
    events = w.respond_to_wall(m)
    expected = m.data[START:START + LENGTH]
    differences = {START + i: [before[i], expected[i], after[i]]
                   for i in range(LENGTH) if expected[i] != after[i]}
    split = [{f"{a:04X}": v for a, v in differences.items() if (a in WRITTEN) == wanted}
             for wanted in (True, False)]
    return (events, *split)


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    seen, pending = collections.Counter(), None
    with open(sys.argv[1], "a") as log:
        try:
            set_breakpoints(CS, (ENTRY, RETURN))
            print("ready", flush=True)
            while True:
                cpu = stopped_at(CS, (ENTRY, RETURN))
                if not cpu:
                    time.sleep(POLL)
                    continue
                ds = cpu["DS"]
                if cpu["IP"] == ENTRY:
                    pending = cpu, read(ds, START, LENGTH), read(ds, TABLES, TABLES_LENGTH)
                elif pending:
                    entry, before, tables = pending
                    pending = None
                    events, differences, other = compare(before, tables, read(ds, START, LENGTH))
                    cycles = cpu["Cycles"] - entry["Cycles"]
                    # With events the routine calls other code, so it takes longer.
                    same_pass = cpu["ESP"] == entry["ESP"] and (bool(events) or 0 <= cycles <= MAX_CYCLES)
                    log.write(json.dumps({
                        "time": time.strftime("%H:%M:%S"), "cycles": cycles,
                        "same_pass": same_pass, "events": events, "differences": differences,
                        "other_changes": other,
                        "before": before.hex()}) + "\n")
                    log.flush()
                    kind = "discarded" if not same_pass else "different" if differences else "identical"
                    seen[kind] += 1
                    seen["with damage"] += bool(events)
                call("resume_emulator")
        except (URLError, ConnectionError, http.client.HTTPException):
            print("emulator closed:", dict(seen))


if __name__ == "__main__":
    main()
