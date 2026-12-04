"""Rebuilt logic: the field at the start of a session (original 0000:6036, 7B25-7CEC, 7CED-7E42
and 9CBF-9D15).

Every car record is prepared (its own acceleration and drag, its stall in the pit lane), then
the cars take their places: alone in qualifying, with random traffic in practice, or in rows of
three in the order of the qualifying in a race. Names are interpretations (see
docs/indy500/notes.md).
"""
from indy500.field import cars as c
from indy500.field import special as s
from indy500.field.behaviour import RANDOM_BASE, RANDOM_FIRST, RANDOM_SECOND, random
from indy500.track.tables import stack_word
from indy500.race.laps import OTHERS, OTHER_COUNT, PLAYER, RECORD_SIZE
from indy500.track.plane import DIRECTION, HEIGHT, X, Y, track_to_plane
from indy500.race.settings import PRACTICE, QUALIFYING, SESSION

SEED = 0x9865
LAPS_AT_START = 0xA518
PIT_OPEN, CRASH_FLAG = 0xA51C, 0xA51D
STALL_COUNTER = 0xA51B
TABLE_POINTER, TABLE_START = 0x2320, 0x2322     # one record of 15 bytes per car
LANE_SOURCE = 0x2C05
STALL_POSITION = 0x9A32
FASTEST, GRID_ALONG, GRID_LANE, GRID_SPEED = 0x9A4E, 0x9A34, 0x9A36, 0x9A38
QUALIFYING_PLACE, RACE_PLACE = 0x9A54, 0x9A52
SLOWER = 0x3A
ROTATION = 0x9A30
CAMERA = 0x2EBC
LAST_STALL, FIRST_STALL, STALL_STEP = 0x935D, 0xC03, 0x96
PIT_START_ALONG = 0x9A65
PIT_LATERAL = 0x270
LAST_RECORD = OTHERS + (OTHER_COUNT - 1) * RECORD_SIZE
END_OF_RECORDS = OTHERS + OTHER_COUNT * RECORD_SIZE
TRAFFIC_SPACING, TRAFFIC_CHANCE, TRAFFIC_SPEED = 0x4B0, 0x3A98, 0x3A98
ROW_ALONG, ROW_SPEED = 0x255, 0x237
FIRST_ROW_ALONG, FIRST_ROW_SPEED = 0x12C, 0x32C8


def seed_random(m, seed):
    """6036: fill the table of the random numbers from a seed."""
    value = seed
    for index in range(0x6C, -1, -2):
        value = (value + 3) & 0xFFFF
        m[RANDOM_BASE + index] = value
        value ^= seed
        value = ((value << 1) | (value >> 15)) & 0xFFFF
    m[RANDOM_FIRST], m[RANDOM_SECOND] = 0x2E, 0x6C


def prepare_cars(m):
    """7CED-7E42: clear every record and give each car its own acceleration and drag."""
    m[0x99AC] = 0
    m[PLAYER + c.LATERAL] = PIT_LATERAL
    m[PLAYER + c.ALONG] = PIT_START_ALONG
    m[c.FIRST_CAR] = m[c.LEADER] = PLAYER
    m[TABLE_POINTER] = TABLE_START
    m[STALL_POSITION] = PIT_START_ALONG
    m.data[STALL_COUNTER] = 0x21
    for address in (0x9A48, 0x9A4A):
        m[address] = 0
    m.data[0x9A4C] = m.data[0x9A4D] = 0
    car = PLAYER
    while True:
        for field in (c.NEXT, c.PREVIOUS, c.BEHIND, c.AHEAD):
            m[car + field] = car
        m[car + c.BEHAVIOUR] = s.RETIRED
        random(m)
        for address in (car + s.LANE_SAVED, car + 0x20, car + 0x21):
            m.data[address] = 4
        entry = m[TABLE_POINTER]
        if car != PLAYER:
            m[car + 0x19] = m[entry]
            m.data[car + 0x43] = m.data[entry + 2]
        for field, base, scale in ((0x22, 3, 5), (0x14, 7, 9), (0x16, 0xB, 0xD)):
            word = random(m)
            entry = m[TABLE_POINTER]
            m[car + field] = ((word * m[entry + scale]) >> 16) + m[entry + base] & 0xFFFF
            if field == 0x22:
                m[car + c.ACCELERATION] = m[car + field]
        m[TABLE_POINTER] = m[TABLE_POINTER] + 0xF
        m[car + s.STALL] = m[STALL_POSITION]
        position = (m[STALL_POSITION] - STALL_STEP) & 0xFFFF
        m[STALL_POSITION] = FIRST_STALL if position == LAST_STALL else position
        m.data[car + 5] = 0
        for field in (c.SPEED, c.LATERAL_SPEED, c.LATERAL_ACCELERATION, c.ANGLE, c.ANGLE_RATE):
            m[car + field] = 0
        m.data[car + c.FLAGS] = 0
        m.data[car + c.COUNTDOWN] = 6
        m.data[car + s.SERVICE] = 0
        m.data[car + s.ON_ROUTE] = 0
        m.data[car + s.REASON] = 0
        value = m.data[STALL_COUNTER]
        m.data[STALL_COUNTER] = (value - 1) & 0xFF
        m.data[car + 0x35] = value >> 1
        for field in (c.LINE_TIME, c.LINE_CLOCK, c.TIME_GAP):
            m[car + field] = 0
        m.data[car + c.LAP_GAP] = 0
        car += RECORD_SIZE
        if car == END_OF_RECORDS:
            break
    m[PLAYER + c.BEHAVIOUR] = s.PLAYER_ROUTE
    m.data[PLAYER + s.ON_ROUTE] = 0xFF
    if m.data[0x0272] == 1:
        m[PLAYER + c.BEHAVIOUR] = s.PIT_ROUTE
        m[PLAYER + 0x22] = m[PLAYER + c.ACCELERATION] = 0x2F8
        m[PLAYER + 0x14] = 0x251C
        m[PLAYER + 0x16] = 0x1388


def reset_camera(m):
    """9CBF-9D15: empty the replay and the camera queue (the replay buffer itself is elsewhere)."""
    m[0x2E74] = m[0x2E76] = 0
    m[0x2F44] = m[0x2F46] = 0xE808
    m[0x2F40] = m[0x2F42] = CAMERA
    if m[SESSION] == 2:
        m.data[CAMERA:CAMERA + 0x84] = bytes(0x84)
        m[0x2EB8] = m[c.LEADER]
        m.data[0x30AB] = 1


def _place(m, car, along, lane_index_along):
    """7B9B-7BB3 and 7C48-7C63: the lateral position of the lane at a distance."""
    lane = m.data[car + 0x21]
    base = m[LANE_SOURCE + lane]
    m[car + c.LATERAL] = m[car + c.TARGET] = stack_word(base, ((lane_index_along >> 7) << 1))


def _grid(m):
    """7B4C-7C21: the cars in rows of three in the order of the qualifying."""
    m[RACE_PLACE] = m[QUALIFYING_PLACE]
    car = m[FASTEST]
    m[c.LEADER] = car
    m[car + c.AHEAD] = 0
    m[GRID_ALONG], m[GRID_LANE], m[GRID_SPEED] = FIRST_ROW_ALONG, 0, FIRST_ROW_SPEED
    while True:
        m[car + c.ALONG] = m[GRID_ALONG]
        m.data[car + 0x21] = m[GRID_LANE] & 0xFF
        m[GRID_ALONG] = (m[GRID_ALONG] + 1) & 0xFFFF
        lane = (m[GRID_LANE] + 2) & 0xFFFF
        if lane == 6:
            lane = 0
            m[GRID_ALONG] = (m[GRID_ALONG] + ROW_ALONG) & 0xFFFF
            m[GRID_SPEED] = (m[GRID_SPEED] - ROW_SPEED) & 0xFFFF
        m[GRID_LANE] = lane
        _place(m, car, m[GRID_ALONG], m[GRID_ALONG])
        m[car + c.SPEED] = m[GRID_SPEED]
        m.data[car + c.LAPS_LEFT] = m.data[LAPS_AT_START]
        value = random(m)
        m.add(car + c.SPEED, (value & 0x1FF) - 0x100)
        low = value & 0x1F
        if value >> 8 > 0x1E:
            low = (low & 3) + 0x1F
        m.data[car + c.COUNTDOWN] = low + 2
        m[car + c.BEHAVIOUR] = s.DRIVING
        slower = m[car + SLOWER]
        m[car + c.BEHIND] = slower
        if not slower:
            break
        m[slower + c.AHEAD] = car
        m[slower + c.PREVIOUS] = car
        m[car + c.NEXT] = slower
        car = slower
    m[c.FIRST_CAR] = car
    pole = m[FASTEST]
    m[pole + c.PREVIOUS] = car
    m[car + c.NEXT] = pole
    m[PLAYER + c.BEHAVIOUR] = s.PLAYER_ROUTE
    m.data[PLAYER + s.ON_ROUTE] = 0
    if m.data[0x0272] == 1:
        m[PLAYER + c.BEHAVIOUR] = s.DRIVING


def _traffic(m):
    """7C24-7C94: practice, with other cars here and there."""
    m[c.FIRST_CAR] = PLAYER
    m[GRID_ALONG] = 0x9AB0
    head, last = PLAYER, PLAYER
    car = PLAYER
    while True:
        car += RECORD_SIZE
        m[GRID_ALONG] = (m[GRID_ALONG] - TRAFFIC_SPACING) & 0xFFFF
        if random(m) < TRAFFIC_CHANCE:
            m[car + c.ALONG] = m[GRID_ALONG]
            _place(m, car, m[GRID_ALONG], m[GRID_ALONG])
            m[car + c.SPEED] = TRAFFIC_SPEED
            m.data[car + c.COUNTDOWN] = (random(m) & 0x1F) + 2
            m[car + c.BEHAVIOUR] = s.DRIVING
            m[car + c.PREVIOUS] = head
            m[head + c.NEXT] = car
            m[car + c.NEXT] = last
            m[last + c.PREVIOUS] = car
            last = car
        if car == LAST_RECORD:
            break


def _alone(m):
    """7C95-7CAB: qualifying, the player alone, already moving."""
    m[PLAYER + c.ALONG] = 0x1770
    m[PLAYER + c.LATERAL] = 0x2080
    m[PLAYER + c.TARGET] = 0x2080
    m[PLAYER + c.SPEED] = 0x3A98


def setup_field(m):
    """7B25-7CEC: prepare the cars and place them; return the plane position of the player."""
    m.data[PIT_OPEN] = 0
    m.data[CRASH_FLAG] = 0
    seed_random(m, m[SEED])
    prepare_cars(m)
    session = m[SESSION]
    if session == PRACTICE:
        _traffic(m)
    elif session == QUALIFYING:
        _alone(m)
    else:
        _grid(m)
    m[ROTATION] = OTHERS
    reset_camera(m)
    saved = [m[address] for address in (X, Y, HEIGHT, DIRECTION)]
    track_to_plane(m, m[PLAYER + c.ALONG], m[PLAYER + c.LATERAL])
    position = m[X], m[Y]
    for address, value in zip((X, Y, HEIGHT, DIRECTION), saved):
        m[address] = value
    return position
