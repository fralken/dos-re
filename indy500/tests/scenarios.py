"""Random fields of cars, shared by the tests that run the original on the whole field.

Every function builds the data segment of a game in the state a test needs (valid lists of the
cars, behaviours, queues, crashed cars) from a random generator, so that the same seed gives
the same scenario to the original and to the rebuild.
"""

from indy500.track import tables
from indy500.field import behaviour as b
from indy500.field import cars as c
from indy500.field import crash as k
from indy500.field import field as f
from indy500.field import special as s
from indy500.core.memory import Memory
from indy500.race.laps import OTHER_COUNT, OTHERS, PLAYER, RECORD_SIZE, SESSION_TIME
from indy500.field.player import REPLAY_FLAG
from indy500.race.settings import SELECTED, SESSION
from indy500.track.track_limits import LAP_LENGTH
from indy500.tests.machine import DATA_IMAGE

CARS = [PLAYER + RECORD_SIZE * number for number in range(OTHER_COUNT + 1)]


def random_cars(rng):
    """Records with both lists valid; the lap order is mostly by distance."""
    m = Memory(DATA_IMAGE)
    m.data[0x9A40:0xA320] = rng.randbytes(0xA320 - 0x9A40)
    count = rng.choice((OTHER_COUNT + 1, OTHER_COUNT + 1, rng.randrange(2, 8)))
    cars = CARS[:count]
    crowd = rng.choice((LAP_LENGTH, 3000, 300))
    base = rng.choice((0, rng.randrange(LAP_LENGTH), LAP_LENGTH - crowd))
    for car in cars:
        m[car + c.ALONG] = (base + rng.randrange(crowd)) % LAP_LENGTH
        if rng.random() < 0.3:                  # about to cross
            m[car + c.ALONG] = rng.choice((0, 0, 1, LAP_LENGTH - 1))
        m[car + c.SPEED] = rng.choice((rng.randrange(18000), rng.randrange(0x10000), 0))
        for offset, spread in ((c.LATERAL_SPEED, 60), (c.LATERAL_ACCELERATION, 8)):
            m[car + offset] = rng.randrange(-spread, spread)
        m.data[car + c.LAPS_LEFT] = rng.choice((0, 1, 2, 5, 6, rng.randrange(256)))
        m.data[car + c.COUNTDOWN] = rng.choice((1, 1, 2, rng.randrange(256)))
        m.data[car + c.FLAGS] = rng.choice((0, 0, 0, 1, 0xFF))
        m[car + c.BEHAVIOUR] = rng.choice((c.DRIVING, c.SPECIAL, 0x8918, c.SLOWING_DOWN))
    order = sorted(cars, key=lambda car: m[car + c.ALONG])
    for _ in range(rng.choice((0, 0, 1, 5))):
        i, j = rng.randrange(count), rng.randrange(count)
        order[i], order[j] = order[j], order[i]
    for place, car in enumerate(order):
        m[car + c.NEXT] = order[(place + 1) % count]
        m[car + c.PREVIOUS] = order[place - 1]
    m[c.FIRST_CAR] = order[0] if rng.random() < 0.8 else rng.choice(order)
    race = rng.sample(cars, count) if rng.random() < 0.4 else list(order)
    for place, car in enumerate(race):          # from the last to the leader
        m[car + c.BEHIND] = race[place - 1] if place else 0
        m[car + c.AHEAD] = race[place + 1] if place + 1 < count else 0
    m[c.LEADER] = race[-1]
    if rng.random() < 0.1:                      # the car behind a leading player crosses
        race.remove(PLAYER)
        race.append(PLAYER)
        for place, car in enumerate(race):
            m[car + c.BEHIND] = race[place - 1] if place else 0
            m[car + c.AHEAD] = race[place + 1] if place + 1 < count else 0
        m[c.LEADER] = PLAYER
        chaser = race[-2]
        m[chaser + c.ALONG], m[chaser + c.SPEED] = 0, 12000
        m.data[chaser + c.FLAGS] = 0
    m[SESSION] = rng.choice((0, 1, 2, 2))
    m[SELECTED] = rng.choice((0, 0, 3))
    m.data[0x9854] = rng.choice((0, 0xFF))         # the redraw request
    m[SESSION_TIME] = rng.randrange(0x10000)
    m[c.RACE_PLACE] = rng.randrange(1, 34)
    return m, cars


def lane_situation(rng):
    m, cars = random_cars(rng)
    car = rng.choice(cars)
    for each in cars:
        m[each + c.ALONG] = (m[car + c.ALONG] + rng.choice(
            (rng.randrange(-80, 80), rng.randrange(-600, 600), rng.randrange(-20000, 20000)))
        ) % 39600 if rng.random() < 0.7 else m[each + c.ALONG]
        m.data[each + 0x35] = rng.choice((1, 2, 5, 16, rng.randrange(256)))
        m.data[each + b.WANTED_LANE] = rng.choice((0, 2, 4))
        m.data[each + b.LANE] = rng.choice((0, 2, 4))
        m[each + c.TARGET] = rng.choice((
            tables.stack_word(rng.choice(b.LANE_TABLES), (m[each + c.ALONG] >> 7) << 1)
            + rng.randrange(-900, 900), rng.randrange(0x10000)))
        m[each + c.LATERAL] = rng.randrange(0, 12000)
        m[each + c.SPEED] = rng.choice((rng.randrange(18000), m[car + c.SPEED]))
        m[each + 0x26] = rng.choice((0x9614, c.DRIVING, c.DRIVING))
    behind = m[car + c.PREVIOUS]
    if behind != car and rng.random() < 0.5:    # values at the edges of the tests
        distance = rng.choice((90, 91, 180, 178, 182, 1000, 998, 1002, 270, 19800, 19798, 19802))
        m[behind + c.ALONG] = (m[car + c.ALONG] - distance) % 39600
        along = m[car + c.ALONG] - (m[car + c.SPEED] >> 4)
        index = ((along % 39600) >> 7) << 1
        urge = ((b.NEAR - b.distance(m, car, behind)) << 2) & 0xFFFF
        if rng.random() < 0.5:
            m[behind + c.SPEED] = (m[car + c.SPEED] + urge) & 0xFFFF
        m[behind + c.LATERAL] = rng.choice((0, 0xFFFF, m[car + c.LATERAL] - 1))
        if rng.random() < 0.5:
            m[behind + c.TARGET] = (tables.stack_word(b.INNER, index) - b.LANE_SIZE
                                    + rng.choice((-1, 0, 0, 1))) & 0xFFFF
        else:
            m[behind + c.TARGET] = (tables.stack_word(b.OUTER, index) + b.LANE_SIZE
                                    + rng.choice((-1, 0, 0, 1))) & 0xFFFF
        m[behind + 0x26] = c.DRIVING
    for address in (b.RANDOM_FIRST, b.RANDOM_SECOND):
        m[address] = 2 * rng.randrange(0x37)
    m.data[b.RANDOM_BASE:b.RANDOM_FIRST] = rng.randbytes(b.RANDOM_FIRST - b.RANDOM_BASE)
    for address in (b.RANDOM_FIRST, b.RANDOM_SECOND):
        m[address] = 2 * rng.randrange(0x37)
    along = (m[car + c.ALONG] - (m[car + c.SPEED] >> 4)) % 39600
    index = (along >> 7) << 1
    if rng.random() < 0.15:                     # the random number at the edge of the chance
        m.data[car + b.CHANCE_COUNTER] = 1
        banking = (-c._BANKED[m.data[car + c.ALONG + 1]]) & 0xFF
        chance = ((banking - 0x100 if banking & 0x80 else banking) << 4) + 2 & 0xFFFF
        wanted = (chance + rng.choice((-1, 0, 1, 2))) & 0xFFFF
        second = m[b.RANDOM_BASE + m[b.RANDOM_SECOND]]
        m[b.RANDOM_BASE + m[b.RANDOM_FIRST]] = (wanted - second) & 0xFFFF
    pair = m[m[car + c.PREVIOUS] + c.PREVIOUS]
    near = m[car + c.PREVIOUS]
    if rng.random() < 0.25 and near != car and pair not in (car, near):
        # two cars behind that leave no room, or room exactly at a lane or between two
        lanes = [tables.stack_word(base, index) for base in b.LANE_TABLES]
        centre = rng.choice((lanes[0], lanes[1], lanes[2], (lanes[0] + lanes[1]) // 2,
                             (lanes[1] + lanes[2]) // 2)) + rng.choice((-1, 0, 0, 1))
        for other, gap, side, shift in ((near, 50, 100, -b.LANE_SIZE),
                                        (pair, 60, 9000, b.LANE_SIZE)):
            m[other + c.ALONG] = (m[car + c.ALONG] - gap) % 39600
            m[other + c.LATERAL] = side
            m[other + c.TARGET] = (centre + shift) & 0xFFFF
            m[other + 0x26] = c.DRIVING
        m[car + c.LATERAL] = 5000
    m.data[car + c.ALONG + 1] &= 0xFF
    m.data[b.BLOCKED] = m.data[b.COUNT] = 0
    for word in (b.LIMIT_LOW, b.LIMIT_HIGH, b.PRESSURE, b.PRESSURE + 2, b.PRESSURE + 4):
        m[word] = rng.randrange(0x10000)
    m[c.LEADER] = m[c.LEADER]
    return m, car


def listed_cars(m):
    first = m[c.FIRST_CAR]
    cars, car = [first], m[first + c.NEXT]
    while car != first:
        cars.append(car)
        car = m[car + c.NEXT]
    return cars


def reorder(m, cars):
    """Valid lists: round the lap by distance, and the race order, both from the records."""
    order = sorted(cars, key=lambda car: m[car + c.ALONG])
    for place, car in enumerate(order):
        m[car + c.NEXT] = order[(place + 1) % len(order)]
        m[car + c.PREVIOUS] = order[place - 1]
    m[c.FIRST_CAR] = order[0]
    race = list(order)
    for place, car in enumerate(race):
        m[car + c.BEHIND] = race[place - 1] if place else 0
        m[car + c.AHEAD] = race[place + 1] if place + 1 < len(race) else 0
    m[c.LEADER] = race[-1]


def race_field(rng):
    m, car = lane_situation(rng)
    cars = listed_cars(m)
    reorder(m, cars)
    behaviours = (s.DRIVING, s.DRIVING, s.DRIVING, s.PIT_ROUTE, s.FOLLOW_QUEUE, s.FOLLOWING,
                  s.RETIRED)
    previous = 0
    for each in cars:
        m[each + c.SPEED] = rng.randrange(3000, 17000)
        m[each + c.ALONG] = rng.randrange(39600)
        m[each + c.LATERAL] = rng.randrange(3000, 9500)
        m[each + c.LATERAL_SPEED] = rng.randrange(-30, 30) & 0xFFFF
        m[each + c.LATERAL_ACCELERATION] = 0
        m[each + c.TARGET] = m[each + c.LATERAL]
        m.data[each + c.LAPS_LEFT] = rng.choice((5, 6, 8, 200))
        m.data[each + c.FLAGS] = 0
        m[each + c.DRAG] = rng.randrange(0x400, 0x2000)
        m[each + c.CORNER_DRAG] = rng.randrange(0x400, 0x2000)
        m[each + c.ACCELERATION] = rng.randrange(-300, 300) & 0xFFFF
        m[each + s.QUEUE] = 0
        m.data[each + s.SERVICE] = 0
        m.data[each + c.COUNTDOWN] = rng.choice((1, 3, 20, 200))
        m[each + 0x26] = rng.choice(behaviours) if each != PLAYER else s.PLAYER_ROUTE
        m.data[each + 0x35] = rng.randrange(1, 17)
        m.data[each + s.ON_ROUTE] = rng.choice((0, 0xFF))
        m.data[each + s.LAPS_DONE] = rng.randrange(0, 5)
        m[each + s.STALL] = rng.randrange(39600)
        m[each + c.ANGLE] = rng.randrange(-300, 300) & 0xFFFF
        m[each + c.ANGLE_RATE] = rng.randrange(-30, 30) & 0xFFFF
    for each in range(PLAYER, OTHERS + OTHER_COUNT * RECORD_SIZE, RECORD_SIZE):
        if each not in cars:                   # records outside the lists still get their turn
            m[each + 0x26] = s.RETIRED
    reorder(m, cars)
    chain = [each for each in cars if each != PLAYER and rng.random() < 0.15]
    for each in chain:                         # the crashed cars
        m[each + 0x26] = s.CRASH
    m[k.CRASHED] = chain[0] if chain else 0
    for first, second in zip(chain, chain[1:] + [0]):
        m[first + k.CRASHED_NEXT] = second
    m.data[REPLAY_FLAG] = 0
    m[s.PIT_LAST] = rng.choice(cars)
    m[f.ROTATION] = OTHERS + 4 * RECORD_SIZE * rng.randrange(
        0, 8)
    m[0x99A0] = rng.choice((rng.randrange(0x10000), rng.randrange(20000)))
    return m, cars
