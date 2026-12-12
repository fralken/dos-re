"""The state of the game before the first session, built from the files of the game.

The executable holds the initial values of the data segment, and a settings file (DEFSET.n or
SETTING.n) the setup of the car. Everything else is made by the rebuilt routines when a
session starts. No recording of a game in progress is needed.
"""
from indy500.core import car_state
from indy500.physics import barriers
from indy500.race import laps, session
from indy500.race import settings as s
from indy500.field import start as grid
from indy500.track import track
from indy500.core.memory import Memory
from indy500.core.fixed_math import DATA_SEGMENT, WORD, _table
from indy500.core.car_state import ALONG_LAP, LATERAL

REPLAY_FLAG = 0x0272            # 1 when the cars are driven from their records


def data_image():
    """The data segment of the executable, as loaded."""
    return bytes(_table(DATA_SEGMENT, 0, 0xFFFF, "B")).ljust(0x10000, b"\0")


def initial_memory(settings):
    """A data segment image with the car set up as a settings file says (practice)."""
    m = Memory(data_image())
    m.data[REPLAY_FLAG] = 0
    m[s.SESSION] = s.PRACTICE
    s.load_settings(m, settings)
    return m


def start_session(m, kind, laps_in_race, seed, demo=False):
    """Start a practice, a qualifying or a race: the cars are placed and the player's car readied.

    The settings of the car stay as they are in m. Return the plane position of the car.
    """
    m[s.SESSION] = kind
    m.data[car_state.OPTIONS] = 0
    m.data[REPLAY_FLAG] = 1 if demo else 0               # the demo of the opening is a race of computer cars only
    m[grid.SEED] = seed
    m.data[grid.LAPS_AT_START] = (laps_in_race + 1) & 0xFF       # the menu stores the laps plus one (3Dh for 60, C9h for 200)
    if kind == s.RACE and not m[laps.FASTEST]:          # no qualifying: last on the grid
        laps.qualifying_result(m, laps.SLOWEST_SPEED - 1)
    x, y = grid.setup_field(m)                         # the cars and the player's record
    session.start_session(m)
    if kind == s.RACE:                                  # the rules of the race chosen
        m.data[car_state.OPTIONS] = 3 if laps_in_race >= 60 else 1 if laps_in_race >= 30 else 0
    return x, y


def place_car(m, x, y):
    """Put the player's car at a plane position and find where it is on the track."""
    m[car_state.X], m[car_state.Y] = x & WORD, y & WORD
    m[car_state.IMPACT] = 0
    track.track_position(m)
    m[barriers.PREVIOUS_ALONG], m[barriers.PREVIOUS_LATERAL] = m[ALONG_LAP], m[LATERAL]
    track.track_direction(m, m[ALONG_LAP], m[LATERAL])
