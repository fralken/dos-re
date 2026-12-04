"""Differential test of the barriers and collisions against the original bytes in Unicorn.

Usage: uv run --with unicorn python -m indy500.tests.test_barriers [segments] [situations]

Part 1 runs 0000:4647 and the rebuild on random movements and segments. Part 2 runs
0000:2D01-2FAF, with the repetitions after each contact, on cars near the walls and
barriers. The whole 64 KB data segment, the result and the calls of 0000:4F52 must match.
"""
import collections, random, struct, sys

from unicorn import UC_HOOK_CODE, UcError
from unicorn.x86_const import (UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_EFLAGS,
                               UC_X86_REG_SP, UC_X86_REG_SS)

from indy500.core import car_state
from indy500.physics import barriers as b
from indy500.track import track as k
from indy500.physics import wall_response as w
from indy500.core.memory import Memory
from indy500.tests.machine import DATA, DATA_IMAGE, STACK, events, machine

INTERSECT, COLLISIONS, END, RETURN = 0x4647, 0x2D01, 0x2FB0, 0xFFF0
reached = []


def stop_at_end(uc, address, size, data):
    if address == END:
        reached.append(True)
        uc.emu_stop()


def run(state, start):
    """Run from start; return (data segment, carry, events), or None after a fault."""
    machine.mem_write(DATA, bytes(state))
    machine.mem_write(STACK + 0xEFFE, struct.pack("<H", RETURN))
    for register, value in ((UC_X86_REG_CS, 0), (UC_X86_REG_DS, DATA >> 4),
                            (UC_X86_REG_SS, STACK >> 4), (UC_X86_REG_SP, 0xEFFE)):
        machine.reg_write(register, value)
    reached.clear()
    events.clear()
    try:
        machine.emu_start(start, RETURN if start == INTERSECT else 0, count=60000 if start == INTERSECT else 300000)
    except UcError:
        return None
    if start == COLLISIONS and not reached:
        return "unfinished"
    carry = machine.reg_read(UC_X86_REG_EFLAGS) & 1
    return bytes(machine.mem_read(DATA, 0x10000)), carry, list(events)


def differences(a, b_):
    return [f"{i:04X}: {a[i]:02X} != {b_[i]:02X}" for i in range(0x10000) if a[i] != b_[i]][:12]


def word(rng, low, high):
    return rng.randrange(low, high + 1) & 0xFFFF


def segment_state(rng):
    m = Memory(DATA_IMAGE)
    if rng.random() < 0.15:                     # anything
        for address in (car_state.X, car_state.Y, car_state.MOVE_X, car_state.MOVE_Y, car_state.VELOCITY_ANGLE, b.SEGMENT_X,
                        b.SEGMENT_Y, b.SEGMENT_DX, b.SEGMENT_DY):
            m[address] = rng.randrange(0x10000)
        return m
    size = rng.choice((3, 40, 400, 12000))
    x, y = rng.randrange(-9000, 9000), rng.randrange(6500, 7300)
    dx, dy = rng.randrange(-size, size + 1), rng.randrange(-size, size + 1)
    if rng.random() < 0.3:                      # along an axis, like the real barriers
        dx, dy = rng.choice(((dx, 0), (0, dy)))
    m[b.SEGMENT_X], m[b.SEGMENT_Y] = x & 0xFFFF, y & 0xFFFF
    m[b.SEGMENT_DX], m[b.SEGMENT_DY] = dx & 0xFFFF, dy & 0xFFFF
    # A point on or near the segment, and a movement that goes through or near it.
    where = rng.choice((0.0, 1.0, rng.uniform(-0.2, 1.2), rng.random(), rng.random()))
    px, py = x + round(dx * where), y + round(dy * where)
    reach = rng.choice((1, 4, 40, 200))
    mx, my = rng.randrange(-reach, reach + 1), rng.randrange(-reach, reach + 1)
    if rng.random() < 0.1:                      # parallel to the segment
        mx, my = dx >> 3, dy >> 3
    share = rng.choice((0.0, 1.0, rng.random(), rng.uniform(-0.3, 1.3)))
    jitter = rng.choice((0, 3, 5))
    m[car_state.X] = px - round(mx * share) + rng.randrange(-jitter, jitter + 1) & 0xFFFF
    m[car_state.Y] = py - round(my * share) + rng.randrange(-jitter, jitter + 1) & 0xFFFF
    m[car_state.MOVE_X], m[car_state.MOVE_Y] = mx & 0xFFFF, my & 0xFFFF
    m[car_state.VELOCITY_ANGLE] = rng.randrange(0x10000)
    return m


def test_segments(count, rng, seen):
    for number in range(count):
        m = segment_state(rng)
        for address in (b.CONTACT_X, b.CONTACT_Y, w.DEPTH, w.ALONG_SHIFT, w.WALL_NORMAL):
            m[address] = rng.randrange(0x10000)
        a = run(m.data, INTERSECT)
        try:
            hit = b.intersect(m)
        except ZeroDivisionError:
            hit = None
        except OverflowError:                   # the original reads outside its table
            seen["segment outside the arctangent table, not compared"] += 1
            continue
        if a is None or hit is None:
            if (a is None) != (hit is None):
                sys.exit(f"segment {number}: fault only in "
                         f"{'original' if a is None else 'rebuild'}")
            seen["segment divide fault in both"] += 1
            continue
        if a[0] != m.data or a[1] != hit:
            sys.exit(f"segment {number}: carry {a[1]} rebuild {hit} "
                     f"{differences(a[0], m.data)}")
        seen["segment identical, contact" if hit else "segment identical, no contact"] += 1


def barrier_points():
    """Every segment of the five shapes."""
    m = Memory(DATA_IMAGE)
    return [pair for shape in (b.PIT_WALL, b.PIT_ENTRY, b.BOX_SIDE, b.PIT_END, b.LAST_SHAPE)
            for pair in b.segments(m, shape)]


def situation(rng, points):
    """A car just after a step, near a barrier or near one of the lateral limits."""
    m = Memory(DATA_IMAGE)
    near_barrier = rng.random() < 0.6
    if near_barrier:
        (x, y), (end_x, end_y) = rng.choice(points)
        x, y, end_x, end_y = (v - 0x10000 if v & 0x8000 else v for v in (x, y, end_x, end_y))
        where = rng.choice((0.0, 1.0, rng.random(), rng.random()))
        x += round((end_x - x) * where) + rng.randrange(-30, 31)
        y += round((end_y - y) * where) + rng.randrange(-30, 31)
    elif rng.random() < 0.5:                    # a straight or a chute
        if rng.random() < 0.5:
            x = rng.randrange(-9900, 9901)
            y = rng.choice((-1, 1)) * (6722 + rng.choice((20, 580)) + rng.randrange(-40, 41))
        else:
            y = rng.randrange(-1980, 1981)
            x = rng.choice((-1, 1)) * (14642 + rng.choice((20, 640)) + rng.randrange(-40, 41))
    else:                                       # anywhere around the track
        x, y = rng.randrange(-15400, 15401), rng.randrange(-7500, 7501)
    m[car_state.X], m[car_state.Y] = x & 0xFFFF, y & 0xFFFF
    m[car_state.MOVE_X], m[car_state.MOVE_Y] = word(rng, -60, 60), word(rng, -60, 60)
    # The previous position is the one before the movement, usually on the same part.
    old = Memory(m.data)
    old[car_state.X], old[car_state.Y] = x + b.signed(m[car_state.MOVE_X]) & 0xFFFF, y + b.signed(m[car_state.MOVE_Y]) & 0xFFFF
    k.track_position(old)
    m[b.PREVIOUS_ALONG], m[b.PREVIOUS_LATERAL] = old[k.ALONG_LAP], old[k.LATERAL]
    if rng.random() < 0.1:
        m[b.PREVIOUS_ALONG] = rng.choice((0x99E7, 0x99E8, 0x25E3, 0x25E4, 0x1F3F, 0x1F40,
                                          0x20CF, 0x20D0, 0x24B7, 0x24B8, 0))
        m[b.PREVIOUS_LATERAL] = rng.choice((0x12B, 0x12C, 0xFFFF, 100))
    # The track direction is the one computed in the previous step, except now and then.
    try:
        k.track_direction(old, old[k.ALONG_LAP], old[k.LATERAL])
        m[k.TRACK_ANGLE] = old[k.TRACK_ANGLE]
    except OverflowError:
        m[k.TRACK_ANGLE] = rng.randrange(0x10000)
    if rng.random() < 0.1:
        m[k.TRACK_ANGLE] = rng.randrange(0x10000)
    m[car_state.VELOCITY_ANGLE] = rng.randrange(0x10000)
    m[car_state.HEADING] = rng.randrange(0x10000)
    for address, low, high in ((car_state.VELOCITY_X, -6000, 6000), (car_state.VELOCITY_Y, -6000, 6000),
                               (car_state.YAW_RATE, -1500, 1500), (car_state.SHAKE_A, -2000, 2000),
                               (car_state.SHAKE_B, -2000, 2000), (car_state.STEERING, -3200, 3200)):
        m[address] = word(rng, low, high)
    m[car_state.IMPACT] = rng.choice((0, 0, rng.randrange(1000)))
    for address in (car_state.X_FRACTION, car_state.Y_FRACTION):
        m.data[address] = rng.randrange(256)
    m.data[car_state.DAMAGE_FLAGS] = rng.randrange(256) if rng.random() < 0.3 else 0
    m.data[car_state.OPTIONS] = rng.choice((0, 3))
    return m


def test_collisions(count, rng, seen):
    points = barrier_points()
    original_response, original_intersect = b.respond_to_wall, b.intersect
    contacts, barrier_hits = [], []

    def count_response(m):
        contacts.append(True)
        return original_response(m)

    def count_barrier(m):
        hit = original_intersect(m)
        barrier_hits.extend([True] * hit)
        return hit

    b.respond_to_wall, b.intersect = count_response, count_barrier
    for number in range(count):
        m = situation(rng, points)
        a = run(m.data, COLLISIONS)
        if a == "unfinished":                   # still pushing after many instructions
            seen["situation too long, not compared"] += 1
            continue
        contacts.clear()
        barrier_hits.clear()
        try:
            sent = b.collisions(m, most=5000)
        except ZeroDivisionError:
            sent = None
        except OverflowError as error:
            if "outside" in str(error) or "arctangent" in str(error):   # reads past a table
                seen["situation outside a table, not compared"] += 1
                continue
            sent = None
        except RuntimeError:
            sent = "unfinished"
        if sent == "unfinished":
            sys.exit(f"situation {number}: only the original ends")
        if a is None or sent is None:
            if (a is None) != (sent is None):
                sys.exit(f"situation {number}: fault only in "
                         f"{'original' if a is None else 'rebuild'}")
            seen["situation divide fault in both"] += 1
            continue
        if a[0] != m.data or a[2] != sent:
            sys.exit(f"situation {number}: events {a[2]} rebuild {sent} "
                     f"{differences(a[0], m.data)}")
        seen["situation identical"] += 1
        seen["  with a barrier contact"] += bool(barrier_hits)
        seen["  with a limit contact only"] += bool(contacts) and not barrier_hits
        seen["  with more than one contact"] += len(contacts) > 1
    b.respond_to_wall, b.intersect = original_response, original_intersect


def main():
    arguments = [int(a) for a in sys.argv[1:]]
    segment_count, situation_count = (arguments + [200000, 100000][len(arguments):])[:2]
    machine.hook_add(UC_HOOK_CODE, stop_at_end)
    rng, seen = random.Random(500), collections.Counter()
    test_segments(segment_count, rng, seen)
    test_collisions(situation_count, rng, seen)
    print(dict(seen))


if __name__ == "__main__":
    main()
