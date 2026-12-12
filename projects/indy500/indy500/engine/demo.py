"""The demo of the opening: a race of computer cars that the game records and shows with the cameras of the replay (original 0BBD, 0AB7C and 0088E5).

The replay flag `0272` is 1: the player's car is a record like the others (no physics, no contacts with it; its behaviour runs after the last record of the
rotation), the tape is filled by the same recording as in a session (9D63) and the view changes with a counter `307E` of the frames: the six sections of 150
frames (the camera view in `2F4F`, the header text in `30F2`), and in the last one the player's car crashes (`3088` = 1). After 900 frames the race starts again.
Status: `hypothesized` (the first frames of the tape were compared with those of the running game: `tests/test_demo.py`).
"""
from indy500.core import gamefiles
from indy500.core.fixed_math import stack_segment
from indy500.core.memory import Memory
from indy500.engine import boot
from indy500.field import field
from indy500.gameplay import effects, recording
from indy500.race import car_choice
from indy500.race import settings as s

TAPE_SEGMENT = 0x8000
TAPE_POINTER = 0x2C20
COUNTER, VIEW, TEXT, CRASH = 0x307E, 0x2F4F, 0x30F2, field.DEMO_CRASH
# (last frame of the section, text of the header, view, view number of the camera): ABAx in the original
SECTIONS = ((150, 0, 3), (300, 2, 4), (450, 4, 2), (600, 6, 1), (750, 8, 0), (900, 10, 3))
LAPS = 10


class Demo:
    def __init__(self, seed=0, prepare=None):
        """`prepare(m)` is called when a race starts (the program that shows the demo sets up its cameras there)."""
        self.seed, self.prepare = seed, prepare
        self.begin()

    def begin(self):
        """0BBD: a race session with the cars on the grid, the record of the replay empty, and the counter at 0."""
        m = self.m = Memory(boot.data_image())
        m.data[boot.REPLAY_FLAG] = 0
        s.load_settings(m, gamefiles.read("DEFSET.1")[:2 * s.FILE_WORDS])
        car_choice.choose(m, 1)
        m[car_choice.PLAYER_LIVERY] = car_choice.LIVERY[1]      # the player's car is blue, as in the original (the replay draws it with this livery)
        boot.start_session(m, s.RACE, LAPS, self.seed, demo=True)
        self.buffer = recording.new_buffer()
        self.stack = Memory(bytearray(stack_segment()))         # the particles of the effects of the race itself (the replay moves its own)
        m[TAPE_POINTER] = TAPE_SEGMENT
        recording.start(m, self.buffer)
        m.replay = self.buffer
        m[COUNTER] = 0
        m.data[CRASH] = 0
        m.data[VIEW], m.data[TEXT] = 3, 0
        self.seed += 1
        if self.prepare:
            self.prepare(m)

    def schedule(self):
        """AB7C: the section of the demo by the counter; the end of the last starts the race again."""
        m = self.m
        m[COUNTER] += 1
        counter = m[COUNTER]
        for last, text, view in SECTIONS:
            if counter <= last:
                m.data[TEXT], m.data[VIEW] = text, view
                if last == SECTIONS[-1][0] and m.data[CRASH] == 0:
                    m.data[CRASH] = 1
                return True
        self.begin()
        return False

    def step(self):
        """One frame of the demo: the section, the cars of the field, the frame into the tape."""
        if not self.schedule():
            return
        m = self.m
        effects.update(m, self.stack)                        # C77C: the effects of the earlier hits move
        _, hits = field.field_step(m)
        for hit in hits:                                     # sparks, debris and crashes (C8D1): performed and logged in the tape
            effects.effect(m, self.stack, *hit)
        recording.record_frame(m, self.buffer)
        effects.clear_flags(m)
