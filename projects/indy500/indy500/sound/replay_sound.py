"""The sound of the Instant Replay (original 0000:A0DD): from the places of the cars on the tape, the three engine sounds that the replay plays: the car the
camera follows (steps `A86A`, volume `A87D`) and the nearest car ahead and the nearest behind it (two slots, `A87A` the one that is current, steps `A86C` and
`A86E`, volumes `A87C` and `A87E`), as the variables `A864`-`A880` that the sound routine of the game reads (see `car_sound`).

For each car: how far it moved along the lap since the frame before and sideways (the tape holds three words a frame), where it is in the lateral plane of the
camera (`2E88`), the pan that this gives (a division of what the car's motion adds up to by its distance) and a factor taken from a table by its speed (`2F6A`);
the engine sound steps follow the average of that factor over the last 8 frames (a ring of 8 words).
"""
from indy500.sound.layer import CAR_LEVELS, ENGINE_LEVEL, POSITION as FREQUENCIES, SPEED as STEPS_AND_OTHERS, SQUEAL_LEVEL, SQUEAL_STEP
from indy500.core.fixed_math import DWORD, MAX_SIGNED, SIGN, WORD, abs16, angle_of, signed
from indy500.field.behaviour import distance_between as distance
from indy500.field.cars import GAP_SIGN
from indy500.physics.suspension import BUMP_PHASE, off_track
from indy500.track.track_limits import LAP_LENGTH

ENTRY_PLACE, ENTRY_LATERAL, ENTRY_RECORD, ENTRY_OFFSET = 0x08, 0x0A, 0x06, 0x04      # in an entry of the replay (replay/cars.py)
FRAME, REFERENCE, NEAREST, CAMERA_LAP, TAPE_END = 0x2E8E, 0x2EAC, 0x2EAA, 0x3080, 0x3084
TAPE_HEADING = 0x0C                      # in an entry of the replay: the heading of the camera's car, as seen in the previous frame
VIEW, WHEEL_BYTE, SPEED_BASE, SPEED_TABLE, SPEED_LIMIT = 0x2F4F, 0x96FF, 0x2F54, 0x2F6A, 74
SPEED, MOVE_ALONG, MOVE_SIDE, PLACE, LATERAL, METRIC = 0x2F56, 0x2F58, 0x2F5A, 0x2F5C, 0x2F5E, 0x2F60
CAMERA_LATERAL, CAR_SIDE, FAR_CAR = 0x2E88, 0x985C, 0x3089
SLOT, OWNER, PAN, STEP, VOLUME, SUM, INDEX, RING = 0xA87A, 0xA870, 0xA866, 0xA86C, 0xA87C, 0xA824, 0xA828, 0xA82C
LEADER_STEP, LEADER_PAN, LEADER_VOLUME, LEADER_SUM, LEADER_INDEX, LEADER_RING, LEADER_FLAG = 0xA86A, 0xA864, 0xA87D, 0xA850, 0xA852, 0xA854, 0xA874
SMOOTH_IN, SMOOTH_OUT, DISTANCE_SCALE = 0xA87F, 0xA880, 0xA876


def sar(value, count):
    return (signed(value & WORD) >> count) & WORD


def idiv32(high, low, divisor):
    """`idiv`: (high:low) / divisor, signed; the divide error of the original if the quotient does not fit."""
    number = signed(high & WORD) << 16 | (low & WORD)
    divisor = signed(divisor & WORD)
    if divisor == 0:
        raise ZeroDivisionError
    quotient = abs(number) // abs(divisor)
    quotient = -quotient if (number < 0) != (divisor < 0) else quotient
    if not -SIGN <= quotient <= MAX_SIGNED:
        raise ZeroDivisionError
    return quotient & WORD


def middle(product):
    """`mov al,ah; mov ah,dl` after a `mul`: bits 8 to 23 of the product."""
    return (product >> 8) & WORD


def car_geometry(m, buffer, entry, index, behind_distance):
    """A1A4-A21D (and the same in the other two parts): the pan and the speed factor of a car of the list. Sets the speed `2F56`; returns
    (pan, factor, metric, speed along, movement sideways, lateral, along place read from the tape)."""
    tape_place = buffer[index]
    moved = distance(m[entry + ENTRY_PLACE], tape_place)
    m[SPEED] = abs16(moved)
    bp = (moved - m[SPEED_BASE]) & WORD
    lateral = m[entry + ENTRY_LATERAL]
    across = sar(sar(lateral, 4) - m[CAMERA_LATERAL], 1)
    side_move = sar(sar((buffer[index + 2] - lateral) & WORD, 4), 1)
    total = (signed(side_move) * signed(across) + signed(behind_distance) * signed(bp)) & DWORD
    metric = (abs16(behind_distance) + abs16(across)) & WORD
    if signed(m.data[VIEW]) >= 3:
        metric = (metric + 140) & WORD
    metric = (metric + 1) & WORD
    pan = (-((idiv32(total >> 16, total & WORD, metric) - 211) & WORD)) & WORD
    speed = min(m[SPEED], SPEED_LIMIT)
    factor = m[SPEED_TABLE + 2 * speed]
    return pan, factor, metric, moved, side_move, lateral, tape_place


def volume_of(metric):
    """127 (`mov al,7Fh`), or 60000 / metric from a metric of 469."""
    if signed(metric) < 469:
        return 127
    return (60000 // metric) & 0xFF


def car_flag(m, entry):
    m[CAR_SIDE] = 1 if m.data[(m[entry + ENTRY_RECORD] + GAP_SIGN) & WORD] & 0x80 else 0


def fill_ring(m, pointer, value):
    for k in range(8):
        m[(pointer + 2 * k) & WORD] = value


def _start_ring(m, ring, sum_at, pan_at, pan, factor):
    """A car new to a sound: its ring of the last eight speed factors is filled with the factor, and the pan and the sum start from it."""
    fill_ring(m, ring, factor)
    total = (factor << 3) & WORD
    m[pan_at] = middle(pan * total)
    m[sum_at] = total


def _pitch_step(m, ring, index_at, sum_at, pan_at, pan, factor):
    """The ring of the last eight speed factors takes the new one in place of the oldest; return the step of the pitch: a quarter of the way from the
    pitch now to the pan times the sum (half of it for a car on the other side)."""
    index = m[index_at]
    address = (ring + index) & WORD
    m[sum_at] = m[sum_at] - m[address] + factor
    m[address] = factor
    m[index_at] = (index + 2) & 0xE
    value = middle(pan * m[sum_at])
    if m[CAR_SIDE] & 1:
        value >>= 1
    return sar((value - m[pan_at]) & WORD, 2)


def update_slot(m, slot, pan, factor, metric):
    """A270-A2B5 (and A3E2-A434): the step of the pitch of the car in a slot, and its volume."""
    m[(STEP + slot) & WORD] = _pitch_step(m, m[(RING + slot) & WORD], (INDEX + slot) & WORD, (SUM + slot) & WORD, (PAN + slot) & WORD, pan, factor)
    m.data[(VOLUME + slot) & WORD] = volume_of(metric)


def new_car(m, slot, pan, factor):
    """A243-A26B: a car the slot did not have."""
    _start_ring(m, m[(RING + slot) & WORD], (SUM + slot) & WORD, (PAN + slot) & WORD, pan, factor)


def reset(m):
    for address in FREQUENCIES:
        m[address] = 2048
    m[DISTANCE_SCALE] = 0x2000
    for address in (SLOT, *STEPS_AND_OTHERS):
        m[address] = 0
    for address in (ENGINE_LEVEL, *CAR_LEVELS, SQUEAL_STEP, SQUEAL_LEVEL):
        m.data[address] = 0


def _following(m, entry, step, first):
    """The entry after this one in the list (step 0 forward, 2 backward), passing over the reference one; None when the list comes back to `first`."""
    while True:
        entry = m[(entry + step) & WORD]
        if entry == first:
            return None
        if entry != m[REFERENCE]:
            return entry


def next_candidate(m, buffer, entry, step, frame):
    """A14F-A189 and A2D2-A307: from the entry `step` (0: the list forward, 2: backward) on, the first entry that is not the reference one and
    whose place on the tape is not the one it has now (a car that does not move gives no sound); None when the list comes round."""
    first = m[NEAREST]
    if step != 0 or entry == m[REFERENCE]:
        entry = _following(m, entry, step, first)
    while entry is not None:
        car_flag(m, entry)
        index = (m[(entry + ENTRY_OFFSET) & WORD] + frame) & WORD
        if m[(entry + ENTRY_PLACE) & WORD] != buffer[index]:
            return entry, index
        entry = _following(m, entry, step, first)
    return None


def update(m, buffer):
    """A0DD: the engine sounds of the replay: the first moving car ahead of the camera and the one behind it (two slots), and the car the
    camera follows (its pitch, volume and the sound of the wind by how much it turns); nothing at the end of the tape."""
    if m.data[TAPE_END]:
        return reset(m)
    view = m.data[VIEW]
    base = signed(m.data[WHEEL_BYTE], 8) & WORD
    m[SPEED_BASE] = base if view in (0, 1, 4) else 0
    m.data[(m[SLOT] + VOLUME) & WORD] = 0
    frame = m[FRAME]

    # the first car of the list ahead of the camera, if it is near enough in front
    found = next_candidate(m, buffer, m[NEAREST], 0, frame)
    if found:
        entry, index = found
        ahead = distance(m[CAMERA_LAP], m[entry + ENTRY_PLACE])
        if not ahead & SIGN and signed(ahead) < 2000:
            pan, factor, metric, *_ = car_geometry(m, buffer, entry, index, ahead)
            slot = m[SLOT]
            if entry == m[(OWNER + slot) & WORD]:
                pass
            elif entry == m[(OWNER + (slot ^ 2)) & WORD]:
                m[SLOT] = slot ^ 2
                m[(OWNER + slot) & WORD] = 0
                slot ^= 2
            else:
                new_car(m, slot, pan, factor)
            m[(OWNER + slot) & WORD] = entry
            update_slot(m, slot, pan, factor, metric)
    m.data[(VOLUME + (m[SLOT] ^ 2)) & WORD] = 0

    # the first car behind it
    found = next_candidate(m, buffer, m[NEAREST], 2, frame)
    if found:
        entry, index = found
        behind = (distance(m[CAMERA_LAP], m[entry + ENTRY_PLACE]) - 1) & WORD
        if behind & SIGN and signed(behind) > -2000:
            pan, factor, metric, *_ = car_geometry(m, buffer, entry, index, behind)
            slot = m[SLOT]
            if entry == m[(OWNER + slot) & WORD]:
                m[(OWNER + slot) & WORD] = 0
            other = slot ^ 2
            if entry != m[(OWNER + other) & WORD]:
                new_car(m, other, pan, factor)
            m[(OWNER + other) & WORD] = entry
            update_slot(m, other, pan, factor, metric)

    # the car the camera follows
    m.data[LEADER_VOLUME] = 0
    m.data[FAR_CAR] = 0
    entry = m[REFERENCE]
    car_flag(m, entry)
    index = (m[entry + ENTRY_OFFSET] + frame) & WORD
    ahead = distance(m[CAMERA_LAP], m[entry + ENTRY_PLACE])
    if signed(ahead) > -2000 and signed(ahead) < 2000:
        m[PLACE] = m[entry + ENTRY_PLACE]
        pan, factor, metric, moved, side_move, lateral, _ = car_geometry(m, buffer, entry, index, ahead)
        m[MOVE_ALONG], m[MOVE_SIDE], m[LATERAL], m[METRIC] = moved, side_move, sar(lateral, 4), metric
        if not m[LEADER_FLAG] & 1:
            m[LEADER_FLAG] = WORD
            _start_ring(m, LEADER_RING, LEADER_SUM, LEADER_PAN, pan, factor)
        m[LEADER_STEP] = _pitch_step(m, LEADER_RING, LEADER_INDEX, LEADER_SUM, LEADER_PAN, pan, factor)
        m.data[LEADER_VOLUME] = volume_of(metric)
        lap = (-(m[PLACE] - 6930)) & WORD
        if lap & SIGN:
            lap = (lap + LAP_LENGTH) & WORD
        m[BUMP_PHASE] = lap
        across = m[LATERAL] if not m[LATERAL] & SIGN else 0
        if not off_track(lap, across) and (abs16(m[MOVE_SIDE]) + m[SPEED]) & WORD > 2:
            heading = angle_of(m[MOVE_ALONG], m[MOVE_SIDE])
            turn = abs16((heading - m[(entry + TAPE_HEADING) & WORD]) & WORD)
            if turn >= 0x4000:                       # the angle to the line of the car, whichever way it points
                turn = (SIGN - turn) & WORD
            if turn >= 400:
                turn -= 400
                m.data[FAR_CAR] = 127
                if turn < 1778:
                    m.data[FAR_CAR] = (turn // 14) & 0xFF
            m[DISTANCE_SCALE] = (m[SPEED] << 5) + 7168
            value = m.data[FAR_CAR] << 8
            if m[METRIC] > 256:
                m.data[FAR_CAR] = (value // m[METRIC]) & 0xFF
    smooth = (m.data[FAR_CAR] - m.data[SMOOTH_IN] + 3) & WORD
    m.data[SMOOTH_OUT] = sar(smooth, 3) & 0xFF
