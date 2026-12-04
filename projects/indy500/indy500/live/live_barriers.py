"""Compare the rebuilt barriers with the original running in Spice86.

Usage: python3 -m indy500.live.live_barriers LOG.jsonl     (Spice86 running INDYU.EXE, MCP on port 8081)

A breakpoint at 2FA0 catches every contact with a barrier. The routine's inputs are still
in memory there, so the rebuild is run on that memory after blanking everything it has to
produce, and must give the same bytes. Every 2.5 seconds one whole frame is also sampled:
the bookkeeping from 2CCC to 2D01 and the barrier walk from 2F36 to its exit. Start it when
the car is on track. Ends when the emulator is closed.
"""
import collections, http.client, json, sys, time
from urllib.error import URLError

from indy500.core import car_state
from indy500.physics import barriers as b
from indy500.physics import wall_response as w
from indy500.core.memory import Memory
from indy500.gameplay import world
from indy500.core.fixed_math import DATA_SEGMENT, _table
from indy500.live.link import CS, call, set_breakpoints, stopped_at

SHAPES = 0x08D0, 0x0962                     # the barrier tables in the data segment
STORE, STORE_END, WALK, CONTACT, CLEAR = 0x2CCC, 0x2D01, 0x2F36, 0x2FA0, 0x2FB0
SAMPLED = (STORE, STORE_END, WALK, CONTACT, CLEAR)
INTERVAL = 2.5                              # seconds between sampled frames
COOLDOWN = 0.3                              # pause of the contact breakpoint after a contact
POLL = 0.02
MAX_CYCLES = 20000
START, LENGTH = 0x9580, 0x320


def words(*addresses):
    return {address + i for address in addresses for i in (0, 1)}


OUTPUTS = words(b.SEGMENT_X, b.SEGMENT_Y, b.SEGMENT_DX, b.SEGMENT_DY, b.CONTACT_X,
                b.CONTACT_Y, w.DEPTH, w.ALONG_SHIFT, w.WALL_NORMAL)
STORED = words(b.PREVIOUS_ALONG, b.PREVIOUS_LATERAL, car_state.IMPACT)


def read(ds, offset=START, length=LENGTH):
    return bytes.fromhex(call("read_memory", {"segment": ds, "offset": offset,
                                              "length": length})["Data"])


def memory(block):
    m = Memory(bytes(0x10000))
    first, end = SHAPES
    m.data[first:end] = bytes(_table(DATA_SEGMENT, first, end - first, "B"))
    m.data[START:START + LENGTH] = block
    return m


def compare(m, after, written):
    """Return (differences in the bytes the routine writes, other differences)."""
    differences = {START + i: [m.data[START + i], after[i]]
                   for i in range(LENGTH) if m.data[START + i] != after[i]}
    return [{f"{a:04X}": v for a, v in differences.items() if (a in written) == wanted}
            for wanted in (True, False)]


def check_walk(before, after, hit_in_original):
    m = memory(before)
    hit = b.barrier_contact(m)
    differences, other = compare(m, after, OUTPUTS)
    if hit != hit_in_original:
        differences["contact"] = [hit, hit_in_original]
    return differences, other


def check_contact(state):
    """Rebuild the outputs of a contact from the memory found at 2FA0."""
    m = memory(state)
    for address in OUTPUTS:
        m.data[address] ^= 0xA5
    hit = b.barrier_contact(m)
    # An output left blank would show up as a difference.
    differences, _ = compare(m, state, OUTPUTS)
    if not hit:
        differences["contact"] = [hit, True]
    return differences


def check_store(before, after):
    m = memory(before)
    events = world.after_motion(m)
    differences, other = compare(m, after, STORED)
    return differences, other, events


class Logger:
    def __init__(self, log):
        self.log, self.seen = log, collections.Counter()

    def write(self, part, differences, before, after, **extra):
        self.log.write(json.dumps({
            "time": time.strftime("%H:%M:%S"), "part": part, "differences": differences,
            **extra, "before": before.hex(), "after": after.hex()}) + "\n")
        self.log.flush()
        self.seen[part + (" discarded" if extra.get("same_pass") is False else
                          " different" if differences else " identical")] += 1


def paired(pending, cpu, limit=MAX_CYCLES):
    cycles = cpu["Cycles"] - pending[0]["Cycles"]
    return cpu["ESP"] == pending[0]["ESP"] and 0 <= cycles <= limit, cycles


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    with open(sys.argv[1], "a") as log:
        logger = Logger(log)
        try:
            watch(logger)
        except (URLError, ConnectionError, http.client.HTTPException):
            print("emulator closed:", dict(logger.seen))


def watch(logger):
    armed = SAMPLED
    checked = False
    sample_at = contact_at = 0.0
    store = walk = None
    set_breakpoints(CS, armed)
    print("ready", flush=True)
    while True:
        cpu = stopped_at(CS, armed)
        if not cpu:
            now = time.time()
            wanted = SAMPLED if now >= sample_at else (CONTACT,) if now >= contact_at else ()
            if wanted != armed:
                armed, store, walk = wanted, None, None
                set_breakpoints(CS, armed)
            time.sleep(POLL)
            continue
        ip = cpu["IP"]
        if not checked:                         # the tables used by the rebuild
            first, end = SHAPES
            if read(cpu["DS"], first, end - first) != bytes(memory(bytes(LENGTH)).data[first:end]):
                sys.exit("the barrier tables in memory differ from those in the executable")
            checked = True
        state = read(cpu["DS"])
        if ip == STORE:
            store = cpu, state
        elif ip == STORE_END and store:
            same, cycles = paired(store, cpu)
            differences, other, events = check_store(store[1], state)
            logger.write("store", differences, store[1], state, same_pass=same,
                         cycles=cycles, other_changes=other, events=events)
            store = None
        elif ip == WALK:
            walk = cpu, state
        elif ip in (CONTACT, CLEAR):
            if walk:
                same, cycles = paired(walk, cpu)
                differences, other = check_walk(walk[1], state, ip == CONTACT)
                logger.write("walk", differences, walk[1], state, same_pass=same,
                             cycles=cycles, other_changes=other, contact=ip == CONTACT)
                walk = None
            if ip == CONTACT:
                differences = check_contact(state)
                logger.write("contact", differences, state, state)
                contact_at = time.time() + COOLDOWN
                sample_at = max(sample_at, contact_at)
            else:
                sample_at = time.time() + INTERVAL
            armed, store = (), None
            call("clear_breakpoints")
            if time.time() >= contact_at:
                armed = (CONTACT,)
                set_breakpoints(CS, armed)
        call("resume_emulator")


if __name__ == "__main__":
    main()
