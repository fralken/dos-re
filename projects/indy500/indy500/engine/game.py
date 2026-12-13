"""The game without a screen or a sound: the state of a session and the step that moves everything, in the order of the original's loop.

A `Game` holds the data segment `m` of the player's car (and of the whole field: the cars are records in it), the stack segment where the points of the effects live, the recording
of the replay and the choices of the session (the car, its kind, the length of a race). `step(keys)` is one step of the simulation (15 a second in the original): the effects move,
the player's car, the field, the hits and their effects, the recording, the sound variables and the race director. It returns the events of the step (the calls that the original
makes to the routines of the screen: a message, the pit board, the standings) for the program that shows them; what to do with them is not decided here.
`reset` starts the session again. Programs that show the game (`frontends`) subclass it, and may override `carry_settings` (what of the old car goes to the new one) and
`session_started` (what to do when a session has started).
"""
from random import Random

from indy500.core import car_state, gamefiles
from indy500.core.fixed_math import stack_segment
from indy500.core.memory import Memory
from indy500.engine import boot
from indy500.field import field, special
from indy500.gameplay import effects, recording, rules, world
from indy500.race import car_choice
from indy500.race import laps as g
from indy500.race import settings as s
from indy500.sound import car_sound

STEPS_PER_SECOND = 15
TAPE_SEGMENT = 0x8000
TAPE_POINTER = 0x2C20                       # the segment of the recording (kept here)


def starting_state(settings="DEFSET.1"):
    """A data segment image with the car set up as a settings file of the game says, the car of that file and its engine."""
    m = boot.initial_memory(gamefiles.read(settings))
    car_choice.choose(m, car_choice.car_of_file(settings))
    return bytes(m.data)


class Game:
    def __init__(self, image, session=s.PRACTICE, laps=10):
        self.start = image
        self.m, self.session = None, session
        self.stack = self.replay = None
        self.model = None                           # the car, 348Ah; the one of the settings until `choose`
        self.random, self.laps = Random(), laps
        self.steps = 0
        self.error = None
        self.reset()

    def choose(self, model):
        """The car of the garage: its default setup and engine (`race/car_choice.py`), and the session starts again."""
        self.start = starting_state(car_choice.CAR_FILES[model])
        self.model = model
        self.reset(fresh=True)

    def load_settings(self, data):
        """The File menu loads a settings file: the car now (as the game does, without a new session) and the image that a new session starts from."""
        s.load_settings(self.m, data)
        first = Memory(self.start)
        s.load_settings(first, data)
        self.start = bytes(first.data)

    def carry_settings(self, old, new):
        """What of the old car goes to the new one when a session starts again (a program with settings to keep overrides this)."""

    def session_started(self):
        """Called when a session has started (a program that shows it overrides this)."""

    def reset(self, on_straight=False, fresh=False):
        """Start the current session again; on_straight starts a practice on the straight."""
        if on_straight:
            self.session = s.PRACTICE
        previous = self.m
        old, self.m = (None if fresh else previous), Memory(self.start)
        m = self.m
        if self.model is None:
            self.model = min(m[car_choice.CAR], 2)
        m.data[car_choice.CAR] = self.model
        m[car_choice.PLAYER_LIVERY] = car_choice.LIVERY[self.model]            # the colour of the car in the views from outside (the replay)
        if old is None:
            m[g.BEST_SPEED] = 0
            m.data[g.BEST_TEXT:g.BEST_TEXT + 5] = b"00000"
        else:                                   # the game keeps these between sessions
            self.carry_settings(old, m)
            m[g.BEST_SPEED] = old[g.BEST_SPEED]
            m.data[g.BEST_TEXT:g.BEST_TEXT + 5] = old.data[g.BEST_TEXT:g.BEST_TEXT + 5]
        if previous is not None:                # the grid of the next race, also with a new team (0BE26 does not touch it)
            g.keep_qualifying(previous, m)
        x, y = boot.start_session(m, self.session, self.laps, self.random.randrange(0x10000))
        if on_straight:
            x, y = -4000, 6722 + 450
            m[car_state.HEADING] = m[car_state.VELOCITY_ANGLE] = 0
            m[g.CROSSING] = 0                   # the first crossing only starts the timing
            m[g.LAP_TIME] = 0
            m.data[g.CURRENT_TEXT:g.CURRENT_TEXT + 5] = b"00000"
        boot.place_car(m, x, y)
        self.steps = 0
        self.stack = None                           # the stack segment of the game: the points of the effects
        self.replay = None                          # the recording of the last 20 seconds
        self.error = None
        self.session_started()

    def step(self, keys):
        """One step of the simulation; the events of the step (`(kind, number)` calls to the screen routines), or None if it stopped (`error` says why)."""
        if self.error:
            return None
        m = self.m
        try:
            if self.stack is None:
                self.stack = Memory(bytearray(stack_segment()))
            m.stack = self.stack                 # for the view of the cockpit
            if self.replay is None:
                self.replay = recording.new_buffer()
                m[TAPE_POINTER] = TAPE_SEGMENT
                recording.start(m, self.replay)
            m.replay = self.replay
            effects.update(m, self.stack)        # C77C at the start of the step: the effects of the earlier hits move
            calls = world.world_step(m, keys, self.stack) + g.laps_and_pit(m)
            more, hits = field.field_step(m)
            calls += more
            for hit in hits:                     # sparks, debris and crashes: the effect of each hit (C8D1)
                effects.effect(m, self.stack, *hit)
            recording.record_frame(m, self.replay)   # 88E1: the cars of this frame in the recording of the replay
            effects.clear_flags(m)               # the drawing of the frame (C88D) marks the effects as seen
            car_sound.engine_and_nearby(m)
            if m[s.SESSION] == s.RACE:
                calls += rules.director(m)
        except (ZeroDivisionError, OverflowError, RuntimeError, special.NotRebuilt) as problem:
            self.error = f"the rebuild stopped ({problem})"
            return None
        self.steps += 1
        return calls
