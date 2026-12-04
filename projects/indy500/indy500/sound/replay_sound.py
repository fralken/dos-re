"""The sound of the Instant Replay (original 0000:A0DD): from the places of the cars on the tape, the three engine sounds that the replay plays: the car the
camera follows (steps `A86A`, volume `A87D`) and the nearest car ahead and the nearest behind it (two slots, `A87A` the one that is current, steps `A86C` and
`A86E`, volumes `A87C` and `A87E`), as the variables `A864`-`A880` that the sound routine of the game reads (see `car_sound`).

For each car: how far it moved along the lap since the frame before and sideways (the tape holds three words a frame), where it is in the lateral plane of the
camera (`2E88`), the pan that this gives (a division of what the car's motion adds up to by its distance) and a factor taken from a table by its speed (`2F6A`);
the engine sound steps follow the average of that factor over the last 8 frames (a ring of 8 words).
"""
from indy500.core.fixed_math import angle_of, signed
from indy500.field.behaviour import distance_between as distance
from indy500.physics.suspension import off_track

ENTRY_PLACE, ENTRY_LATERAL, ENTRY_RECORD, ENTRY_OFFSET = 8, 0xA, 6, 4
FRAME, REFERENCE, NEAREST, CAMERA_LAP, TAPE_END = 0x2E8E, 0x2EAC, 0x2EAA, 0x3080, 0x3084
VIEW, WHEEL_BYTE, SPEED_BASE, SPEED_TABLE, SPEED_LIMIT = 0x2F4F, 0x96FF, 0x2F54, 0x2F6A, 0x4A
SPEED, MOVE_ALONG, MOVE_SIDE, PLACE, LATERAL, METRIC = 0x2F56, 0x2F58, 0x2F5A, 0x2F5C, 0x2F5E, 0x2F60
CAMERA_LATERAL, CAR_SIDE, FAR_CAR = 0x2E88, 0x985C, 0x3089
SLOT, OWNER, PAN, STEP, VOLUME, SUM, INDEX, RING = 0xA87A, 0xA870, 0xA866, 0xA86C, 0xA87C, 0xA824, 0xA828, 0xA82C
LEADER_STEP, LEADER_PAN, LEADER_VOLUME, LEADER_SUM, LEADER_INDEX, LEADER_RING, LEADER_FLAG = 0xA86A, 0xA864, 0xA87D, 0xA850, 0xA852, 0xA854, 0xA874
SMOOTH_IN, SMOOTH_OUT, DISTANCE_SCALE = 0xA87F, 0xA880, 0xA876


def abs16(value):
    return abs(signed(value & 0xFFFF)) & 0xFFFF


def sar(value, count):
    return (signed(value & 0xFFFF) >> count) & 0xFFFF


def idiv32(high, low, divisor):
    """`idiv`: (high:low) / divisor, signed; the divide error of the original if the quotient does not fit."""
    number = signed(high & 0xFFFF) << 16 | (low & 0xFFFF)
    divisor = signed(divisor & 0xFFFF)
    if divisor == 0:
        raise ZeroDivisionError
    quotient = abs(number) // abs(divisor)
    quotient = -quotient if (number < 0) != (divisor < 0) else quotient
    if not -0x8000 <= quotient <= 0x7FFF:
        raise ZeroDivisionError
    return quotient & 0xFFFF


def middle(product):
    """`mov al,ah; mov ah,dl` after a `mul`: bits 8 to 23 of the product."""
    return (product >> 8) & 0xFFFF


def car_geometry(m, buffer, entry, index, behind_distance):
    """A1A4-A21D (and the same in the other two parts): the pan and the speed factor of a car of the list. Sets the speed `2F56`; returns
    (pan, factor, metric, speed along, movement sideways, lateral, along place read from the tape)."""
    tape_place = buffer[index]
    moved = distance(m[entry + ENTRY_PLACE], tape_place)
    m[SPEED] = abs16(moved)
    bp = (moved - m[SPEED_BASE]) & 0xFFFF
    lateral = m[entry + ENTRY_LATERAL]
    across = sar(sar(lateral, 4) - m[CAMERA_LATERAL], 1)
    side_move = sar(sar((buffer[index + 2] - lateral) & 0xFFFF, 4), 1)
    total = (signed(side_move) * signed(across) + signed(behind_distance) * signed(bp)) & 0xFFFFFFFF
    metric = (abs16(behind_distance) + abs16(across)) & 0xFFFF
    if signed(m.data[VIEW]) >= 3:
        metric = (metric + 0x8C) & 0xFFFF
    metric = (metric + 1) & 0xFFFF
    pan = (-((idiv32(total >> 16, total & 0xFFFF, metric) - 0xD3) & 0xFFFF)) & 0xFFFF
    speed = min(m[SPEED], SPEED_LIMIT)
    factor = m[SPEED_TABLE + 2 * speed]
    return pan, factor, metric, moved, side_move, lateral, tape_place


def volume_of(metric):
    """`mov al,7Fh`, or 0EA60h / metric from a metric of 1D5h."""
    if signed(metric) < 0x1D5:
        return 0x7F
    return (0xEA60 // metric) & 0xFF


def car_flag(m, entry):
    m[CAR_SIDE] = 1 if m.data[(m[entry + ENTRY_RECORD] + 0x43) & 0xFFFF] & 0x80 else 0


def fill_ring(m, pointer, value):
    for k in range(8):
        m[(pointer + 2 * k) & 0xFFFF] = value


def update_slot(m, slot, pan, factor, metric):
    """A270-A2B5 (and A3E2-A434): the slot's ring of the last 8 factors, the step of its pitch and its volume."""
    ring, index = m[(RING + slot) & 0xFFFF], m[(INDEX + slot) & 0xFFFF]
    address = (ring + index) & 0xFFFF
    old = m[address]
    m[(SUM + slot) & 0xFFFF] = (m[(SUM + slot) & 0xFFFF] - old + factor) & 0xFFFF
    m[address] = factor
    m[(INDEX + slot) & 0xFFFF] = (index + 2) & 0xE
    value = middle(pan * m[(SUM + slot) & 0xFFFF])
    if m[CAR_SIDE] & 1:
        value >>= 1
    value = sar((value - m[(PAN + slot) & 0xFFFF]) & 0xFFFF, 2)
    m[(STEP + slot) & 0xFFFF] = value
    m.data[(VOLUME + slot) & 0xFFFF] = volume_of(metric)


def new_car(m, slot, pan, factor):
    """A243-A26B: a car the slot did not have: its ring is filled with the factor, and the pan and the sum start from it."""
    fill_ring(m, m[(RING + slot) & 0xFFFF], factor)
    total = (factor << 3) & 0xFFFF
    m[(PAN + slot) & 0xFFFF] = middle(pan * total)
    m[(SUM + slot) & 0xFFFF] = total


def reset(m):
    for address in (0xA864, 0xA866, 0xA868):
        m[address] = 0x800
    m[DISTANCE_SCALE] = 0x2000
    for address in (SLOT, 0xA86A, 0xA86C, 0xA86E, 0xA870, 0xA872, 0xA874):
        m[address] = 0
    for address in (0xA87D, 0xA87C, 0xA87E, 0xA880, 0xA87F):
        m.data[address] = 0


def next_candidate(m, buffer, entry, step, frame):
    """A14F-A189 and A2D2-A307: from the entry `step` (0: the list forward, 2: backward) on, the first entry that is not the reference one and
    whose place on the tape is not the one it has now (a car that does not move gives no sound); None when the list comes round."""
    first = m[NEAREST]
    if step == 0 and entry != m[REFERENCE]:
        pass
    else:
        entry = m[(entry + step) & 0xFFFF]
        while True:
            if entry == first:
                return None
            if entry == m[REFERENCE]:
                entry = m[(entry + step) & 0xFFFF]
                continue
            break
    while True:
        car_flag(m, entry)
        index = (m[(entry + ENTRY_OFFSET) & 0xFFFF] + frame) & 0xFFFF
        if m[(entry + ENTRY_PLACE) & 0xFFFF] != buffer[index]:
            return entry, index
        entry = m[(entry + step) & 0xFFFF]
        while True:
            if entry == first:
                return None
            if entry != m[REFERENCE]:
                break
            entry = m[(entry + step) & 0xFFFF]


def update(m, buffer):
    """A0DD."""
    if m.data[TAPE_END]:
        return reset(m)
    view = m.data[VIEW]
    base = (m.data[WHEEL_BYTE] - 256 if m.data[WHEEL_BYTE] > 127 else m.data[WHEEL_BYTE]) & 0xFFFF
    m[SPEED_BASE] = base if view in (0, 1, 4) else 0
    m.data[(m[SLOT] + VOLUME) & 0xFFFF] = 0
    frame = m[FRAME]

    # the first car of the list ahead of the camera, if it is near enough in front
    found = next_candidate(m, buffer, m[NEAREST], 0, frame)
    if found:
        entry, index = found
        ahead = distance(m[CAMERA_LAP], m[entry + ENTRY_PLACE])
        if not ahead & 0x8000 and signed(ahead) < 0x7D0:
            pan, factor, metric, *_ = car_geometry(m, buffer, entry, index, ahead)
            slot = m[SLOT]
            if entry == m[(OWNER + slot) & 0xFFFF]:
                pass
            elif entry == m[(OWNER + (slot ^ 2)) & 0xFFFF]:
                m[SLOT] = slot ^ 2
                m[(OWNER + slot) & 0xFFFF] = 0
                slot ^= 2
            else:
                new_car(m, slot, pan, factor)
            m[(OWNER + slot) & 0xFFFF] = entry
            update_slot(m, slot, pan, factor, metric)
    m.data[(VOLUME + (m[SLOT] ^ 2)) & 0xFFFF] = 0

    # the first car behind it
    found = next_candidate(m, buffer, m[NEAREST], 2, frame)
    if found:
        entry, index = found
        behind = (distance(m[CAMERA_LAP], m[entry + ENTRY_PLACE]) - 1) & 0xFFFF
        if behind & 0x8000 and signed(behind) > -0x7D0:
            pan, factor, metric, *_ = car_geometry(m, buffer, entry, index, behind)
            slot = m[SLOT]
            if entry == m[(OWNER + slot) & 0xFFFF]:
                m[(OWNER + slot) & 0xFFFF] = 0
            other = slot ^ 2
            if entry != m[(OWNER + other) & 0xFFFF]:
                new_car(m, other, pan, factor)
            m[(OWNER + other) & 0xFFFF] = entry
            update_slot(m, other, pan, factor, metric)

    # the car the camera follows
    m.data[LEADER_VOLUME] = 0
    m.data[FAR_CAR] = 0
    entry = m[REFERENCE]
    car_flag(m, entry)
    index = (m[entry + ENTRY_OFFSET] + frame) & 0xFFFF
    ahead = distance(m[CAMERA_LAP], m[entry + ENTRY_PLACE])
    if signed(ahead) > -0x7D0 and signed(ahead) < 0x7D0:
        m[PLACE] = m[entry + ENTRY_PLACE]
        pan, factor, metric, moved, side_move, lateral, _ = car_geometry(m, buffer, entry, index, ahead)
        m[MOVE_ALONG], m[MOVE_SIDE], m[LATERAL], m[METRIC] = moved, side_move, sar(lateral, 4), metric
        if not m[LEADER_FLAG] & 1:
            m[LEADER_FLAG] = 0xFFFF
            fill_ring(m, LEADER_RING, factor)
            total = (factor << 3) & 0xFFFF
            m[LEADER_PAN] = middle(pan * total)
            m[LEADER_SUM] = total
        position = m[LEADER_INDEX]
        address = (position + LEADER_RING) & 0xFFFF
        old = m[address]
        m[LEADER_SUM] = (m[LEADER_SUM] - old + factor) & 0xFFFF
        m[address] = factor
        m[LEADER_INDEX] = (position + 2) & 0xE
        value = middle(pan * m[LEADER_SUM])
        if m[CAR_SIDE] & 1:
            value >>= 1
        m[LEADER_STEP] = sar((value - m[LEADER_PAN]) & 0xFFFF, 2)
        m.data[LEADER_VOLUME] = volume_of(metric)
        lap = (-(m[PLACE] - 0x1B12)) & 0xFFFF
        if lap & 0x8000:
            lap = (lap + 0x9AB0) & 0xFFFF
        m[0x97B5] = lap
        across = m[LATERAL] if not m[LATERAL] & 0x8000 else 0
        if not off_track(lap, across) and (abs16(m[MOVE_SIDE]) + m[SPEED]) & 0xFFFF > 2:
            heading = angle_of(m[MOVE_ALONG], m[MOVE_SIDE])
            turn = abs16((heading - m[(entry + 0xC) & 0xFFFF]) & 0xFFFF)
            if turn >= 0x4000:
                turn = (-turn + 0x8000) & 0xFFFF
            if turn >= 0x190:
                turn -= 0x190
                m.data[FAR_CAR] = 0x7F
                if turn < 0x6F2:
                    m.data[FAR_CAR] = (turn // 0xE) & 0xFF
            m[DISTANCE_SCALE] = ((m[SPEED] << 5) + 0x1C00) & 0xFFFF
            value = m.data[FAR_CAR] << 8
            if m[METRIC] > 0x100:
                m.data[FAR_CAR] = (value // m[METRIC]) & 0xFF
    smooth = (m.data[FAR_CAR] - m.data[SMOOTH_IN] + 3) & 0xFFFF
    m.data[SMOOTH_OUT] = sar(smooth, 3) & 0xFF
