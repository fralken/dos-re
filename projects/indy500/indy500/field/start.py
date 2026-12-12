"""Rebuilt logic: the field at the start of a session (original 0000:6036, 7B25-7CEC, 7CED-7E42
and 9CBF-9D15).

Every car record is prepared (its own acceleration and drag, its stall in the pit lane), then
the cars take their places: alone in qualifying, with random traffic in practice, or in rows of
three in the order of the qualifying in a race. Names are interpretations (see
docs/README.md).
"""
from indy500.field import cars as c
from indy500.field import special as s
from indy500.field.behaviour import RANDOM_BASE, RANDOM_FIRST, RANDOM_SECOND, random
from indy500.track.tables import stack_word
from indy500.track.track_limits import LAP_LENGTH
from indy500.race.laps import OTHERS, OTHER_COUNT, PLAYER, RECORD_SIZE
from indy500.track.plane import DIRECTION, HEIGHT, X, Y, track_to_plane
from indy500.race.settings import PRACTICE, QUALIFYING, SESSION
from indy500.core.fixed_math import WORD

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
CRASHED_LIST, REPLAY_FLAG = 0x99AC, 0x0272          # head of the crashed cars; 1 while the cars are driven from their records
RECORD_WRITE, RECORD_FRAMES, LOG_START, LOG_WRITE = 0x2E74, 0x2E76, 0x2F44, 0x2F46      # the replay recording (gameplay/recording.py)
CAMERA_FOLLOW, CAMERA_QUEUE, CAMERA_CAR, LEADER_FLAG = 0x2F40, 0x2F42, 0x2EB8, 0x30AB
REPLAY_RESTART, CAMERA_SIZE = 0xE808, 132             # where the log of the effects starts again; the camera block
LANE, WANTED_LANE = 0x21, 0x20                         # bytes of a record (0, 2 or 4)
LAST_STALL, FIRST_STALL, STALL_STEP = 37725, 3075, 150
PIT_START_ALONG = 0x9A65
PIT_LATERAL = 624
LAST_RECORD = OTHERS + (OTHER_COUNT - 1) * RECORD_SIZE
END_OF_RECORDS = OTHERS + OTHER_COUNT * RECORD_SIZE
TRAFFIC_SPACING, TRAFFIC_CHANCE, TRAFFIC_SPEED = 1200, 15000, 15000
ROW_ALONG, ROW_SPEED = 597, 567
FIRST_ROW_ALONG, FIRST_ROW_SPEED = 300, 13000


def seed_random(m, seed):
    """6036: fill the table of the random numbers from a seed."""
    value = seed
    for index in range(108, -1, -2):
        value = (value + 3) & WORD
        m[RANDOM_BASE + index] = value
        value ^= seed
        value = ((value << 1) | (value >> 15)) & WORD
    m[RANDOM_FIRST], m[RANDOM_SECOND] = 46, 108


def prepare_cars(m):
    """7CED-7E42: clear every record and give each car its own acceleration and drag."""
    m[CRASHED_LIST] = 0
    m[PLAYER + c.LATERAL] = PIT_LATERAL
    m[PLAYER + c.ALONG] = PIT_START_ALONG
    m[c.FIRST_CAR] = m[c.LEADER] = PLAYER
    m[TABLE_POINTER] = TABLE_START
    m[STALL_POSITION] = PIT_START_ALONG
    m.data[STALL_COUNTER] = 33
    for address in (c.GAP_AHEAD, c.GAP_BEHIND):
        m[address] = 0
    m.data[c.GAP_AHEAD_LAPS] = m.data[c.GAP_BEHIND_LAPS] = 0
    car = PLAYER
    while True:
        for field in (c.NEXT, c.PREVIOUS, c.BEHIND, c.AHEAD):
            m[car + field] = car
        m[car + c.BEHAVIOUR] = s.RETIRED
        random(m)
        for address in (car + s.LANE_SAVED, car + WANTED_LANE, car + LANE):
            m.data[address] = 4
        entry = m[TABLE_POINTER]
        if car != PLAYER:
            m[car + c.COLOURS] = m[entry]
            m.data[car + c.GAP_SIGN] = m.data[entry + 2]
        for field, base, scale in ((c.CHANGING, 3, 5), (c.DRAG, 7, 9), (c.CORNER_DRAG, 11, 13)):
            word = random(m)
            entry = m[TABLE_POINTER]
            m[car + field] = ((word * m[entry + scale]) >> 16) + m[entry + base] & WORD
            if field == c.CHANGING:
                m[car + c.ACCELERATION] = m[car + field]
        m[TABLE_POINTER] = m[TABLE_POINTER] + 15
        m[car + s.STALL] = m[STALL_POSITION]
        position = (m[STALL_POSITION] - STALL_STEP) & WORD
        m[STALL_POSITION] = FIRST_STALL if position == LAST_STALL else position
        m.data[car + c.POSITION] = 0
        for field in (c.SPEED, c.LATERAL_SPEED, c.LATERAL_ACCELERATION, c.ANGLE, c.ANGLE_RATE):
            m[car + field] = 0
        m.data[car + c.FLAGS] = 0
        m.data[car + c.COUNTDOWN] = 6
        m.data[car + s.SERVICE] = 0
        m.data[car + s.ON_ROUTE] = 0
        m.data[car + s.REASON] = 0
        value = m.data[STALL_COUNTER]
        m.data[STALL_COUNTER] = (value - 1) & 0xFF
        m.data[car + c.CHANCE_COUNTER] = value >> 1
        for field in (c.LINE_TIME, c.LINE_CLOCK, c.TIME_GAP):
            m[car + field] = 0
        m.data[car + c.LAP_GAP] = 0
        car += RECORD_SIZE
        if car == END_OF_RECORDS:
            break
    m[PLAYER + c.BEHAVIOUR] = s.PLAYER_ROUTE
    m.data[PLAYER + s.ON_ROUTE] = 0xFF
    if m.data[REPLAY_FLAG] == 1:
        m[PLAYER + c.BEHAVIOUR] = s.PIT_ROUTE
        m[PLAYER + c.CHANGING] = m[PLAYER + c.ACCELERATION] = 760
        m[PLAYER + c.DRAG] = 9500
        m[PLAYER + c.CORNER_DRAG] = 5000


def reset_camera(m):
    """9CBF-9D15: empty the replay and the camera queue (the replay buffer itself is elsewhere)."""
    m[RECORD_WRITE] = m[RECORD_FRAMES] = 0
    m[LOG_START] = m[LOG_WRITE] = REPLAY_RESTART
    m[CAMERA_FOLLOW] = m[CAMERA_QUEUE] = CAMERA
    if m[SESSION] == 2:
        m.data[CAMERA:CAMERA + CAMERA_SIZE] = bytes(CAMERA_SIZE)
        m[CAMERA_CAR] = m[c.LEADER]
        m.data[LEADER_FLAG] = 1


def _place(m, car, along, lane_index_along):
    """7B9B-7BB3 and 7C48-7C63: the lateral position of the lane at a distance."""
    lane = m.data[car + LANE]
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
        m.data[car + LANE] = m[GRID_LANE] & 0xFF
        m[GRID_ALONG] = m[GRID_ALONG] + 1
        lane = (m[GRID_LANE] + 2) & WORD
        if lane == 6:
            lane = 0
            m[GRID_ALONG] = m[GRID_ALONG] + ROW_ALONG
            m[GRID_SPEED] = m[GRID_SPEED] - ROW_SPEED
        m[GRID_LANE] = lane
        _place(m, car, m[GRID_ALONG], m[GRID_ALONG])
        m[car + c.SPEED] = m[GRID_SPEED]
        m.data[car + c.LAPS_LEFT] = m.data[LAPS_AT_START]
        value = random(m)
        m.add(car + c.SPEED, (value & 0x1FF) - 256)
        low = value & 0x1F
        if value >> 8 > 30:
            low = (low & 3) + 31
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
    if m.data[REPLAY_FLAG] == 1:
        m[PLAYER + c.BEHAVIOUR] = s.DRIVING


def _traffic(m):
    """7C24-7C94: practice, with other cars here and there."""
    m[c.FIRST_CAR] = PLAYER
    m[GRID_ALONG] = LAP_LENGTH
    head, last = PLAYER, PLAYER
    car = PLAYER
    while True:
        car += RECORD_SIZE
        m[GRID_ALONG] = m[GRID_ALONG] - TRAFFIC_SPACING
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
    m[PLAYER + c.ALONG] = 6000
    m[PLAYER + c.LATERAL] = 8320
    m[PLAYER + c.TARGET] = 8320
    m[PLAYER + c.SPEED] = 15000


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
