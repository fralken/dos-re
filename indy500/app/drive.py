"""Drive the rebuilt car on the rebuilt track, seen from above.

Usage: python3 -m indy500.app.drive [SETTINGS_FILE] [--no-sound] [--zoom=N]      (DEFSET.1 to 3 or SETTING.1 to 3)

Only the rebuilt logic runs: no emulator and no original code. The tables are read from the
user's own copy of the unpacked executable, and the setup of the car from a settings file of
the game (DEFSET.1 by default), both in work/indy500/run (see CLAUDE.md), so nothing from the
game is stored here. The simulation advances 15 times a second, as the original does (see
docs/indy500/notes.md).

Keys:  arrows or A/D steer, Up/W/N throttle, Space/B/S brake, Down/X reverse (pedals at
       rest), C hold speed, T practice from the pit, Q qualifying, R start the session
       again, P practice standing on the main straight, G damage on/off, PageUp/PageDown
       zoom, V the view from the cockpit (the scene of the game, 320x200), K the car (red, blue or
       yellow: its dashboard and its engine), Esc quit.
Sessions: as in the game. E starts a race with the 32 other cars; L chooses its length: 10,
       30 (yellow flags), 60 or 200 laps (yellow flags and damage). Practice starts in the
       pit box with cold tyres and no damage; qualifying starts moving before the line, with
       damage, and is the average of four laps. Standing in the box opens the pit board (Space and Backspace choose, . and ,
       change the fuel, Enter refuels or mounts a new tyre).
Setup: as in the game. F3 to F10 open a panel (the same key or Esc closes it); in it
       . and , change, Space and Backspace choose, Enter refuels or mounts a new tyre.
       1 to 9 turbo boost; the two keys right of 0 front anti-roll bar, the two right of P
       rear bar. Outside practice the panels work only in the pit box. The settings and
       the best lap are kept when a session starts.
"""
import sys
import time
import tkinter
from math import cos, pi, sin

from indy500.core import car_state
from indy500.race import car_choice
from indy500.sim import effects, replay, replay_play, scene
from indy500.drivers import palette
from indy500.physics import barriers as b
from indy500.field.cars import RACE_PLACE
from indy500.physics import controls as c
from indy500.physics import engine as e
from indy500.field import cars
from indy500.field import field
from indy500.race import laps as g
from indy500.track import plane
from indy500.gameplay import rules
from indy500.field import special
from indy500.sim import boot
from indy500.sound import car_sound
from indy500.core import gamefiles
from indy500.app import audio
from indy500.app.cockpit import Cockpit
from indy500.drivers.adlib import AdlibDriver
from random import Random
from indy500.track import track as k
from indy500.core.memory import Memory
from indy500.sim import world
from indy500.race import settings as s
from indy500.app.drive_setup import Setup, bar_position, boost_level, tyre_lines
from indy500.core.fixed_math import cos_sin, signed
from indy500.physics.suspension import off_track
from indy500.core.car_state import ALONG_LAP, LATERAL
from indy500.track.track_limits import LAP_LENGTH

BLOCK = 0x9580
STEPS_PER_SECOND = 15
MPH = 15 * 3600 / (128 * 6 * 5280)          # speed units to miles per hour
EVENTS = {0x04: "speed hold off", 0x08: "speed hold on", 0x1C: "out of fuel",
          0x20: "engine failure", 0x24: "damage", 0x28: "the damaged car has stopped"}
DAMAGE = ("rear left", "rear right", "front left", "front right", "engine", "no drive")
SCANCODES = {"left": 0x4B, "right": 0x4D, "up": 0x48, "down": 0x50, "a": 0x1E, "d": 0x20,
             "w": 0x11, "n": 0x31, "x": 0x2D, "s": 0x1F, "b": 0x30, "space": 0x30,
             "c": 0x2E}
CORNER_MIDDLE = 300                         # a lateral inside the asphalt
OTHER_BASES = {0x360: 0x9540, 0xA320 - 0x9540: 0x9540}  # logs that start lower, by length
ALONG_RECORD = 6
SESSION_NAMES = ("practice", "qualifying", "race")
ZOOM = 3                                    # the size of the cockpit view: the 320x200 screen times this (--zoom N)
CAR_NAMES = ("red", "blue", "yellow")      # the value of 348Ah: the dashboard and the engine
RACE_LENGTHS = (10, 30, 60, 200)            # laps, as in the game


def starting_state(settings="DEFSET.1"):
    """A data segment image with the car set up as a settings file of the game says, the car of that file and its engine."""
    m = boot.initial_memory(gamefiles.read(settings))
    car_choice.choose(m, car_choice.car_of_file(settings))
    return bytes(m.data)


def c_next():
    return cars.NEXT


def special_error():
    return special.NotRebuilt


def lap_time(m, text):
    """One of the game's time texts as m:ss.hh."""
    digits = m.data[text:text + 5].decode("ascii", "replace")
    return f"{digits[0]}:{digits[1:3]}.{digits[3:]}"


class Car:
    """The state of the car, and the messages and results to show."""

    def __init__(self, image):
        self.start = image
        self.m, self.setup, self.session = None, Setup(), s.PRACTICE
        self.stack = self.replay = None
        self.model = None                           # the car, 348Ah; the one of the settings until K chooses
        self.random, self.laps = Random(), 10
        self.driver = self.layer = None            # the sound, once the program wants it
        self.reset()

    def choose(self, model):
        """The car of the garage: its default setup and engine (`sim/car_choice.py`), and the session starts again."""
        self.start = starting_state(car_choice.CAR_FILES[model])
        self.model = model
        self.reset(fresh=True)

    def reset(self, on_straight=False, fresh=False):
        """Start the current session again; on_straight starts a practice on the straight."""
        if on_straight:
            self.session = s.PRACTICE
        old, self.m = (None if fresh else self.m), Memory(self.start)
        m = self.m
        if self.model is None:
            self.model = min(m[0x348A], 2)
        m.data[0x348A] = self.model
        m[car_choice.PLAYER_LIVERY] = car_choice.LIVERY[self.model]            # the colour of the car in the views from outside (the replay)
        if old is None:
            m[g.BEST_SPEED] = 0
            m.data[g.BEST_TEXT:g.BEST_TEXT + 5] = b"00000"
        else:                                   # the game keeps these between sessions
            self.setup.carry(old, m)
            m[g.BEST_SPEED] = old[g.BEST_SPEED]
            m.data[g.BEST_TEXT:g.BEST_TEXT + 5] = old.data[g.BEST_TEXT:g.BEST_TEXT + 5]
        x, y = boot.start_session(m, self.session, self.laps, self.random.randrange(0x10000))
        if on_straight:
            x, y = -4000, 6722 + 450
            m[car_state.HEADING] = m[car_state.VELOCITY_ANGLE] = 0
            m[g.CROSSING] = 0                   # the first crossing only starts the timing
            m[g.LAP_TIME] = 0
            m.data[g.CURRENT_TEXT:g.CURRENT_TEXT + 5] = b"00000"
        boot.place_car(m, x, y)
        self.setup.close_pit()
        if self.driver is not None:
            self.driver, self.layer = audio.new_driver_and_layer(m, self.driver)
        self.steps, self.flags = 0, 0
        self.stack = None                           # the stack segment of the game: the points of the effects
        self.replay = None                          # the recording of the last 20 seconds
        self.error = self.result = None
        self.message, self.message_until = "", 0

    def say(self, text, seconds=2):
        self.message = text
        self.message_until = self.steps + seconds * STEPS_PER_SECOND

    def step(self, keys):
        if self.error:
            return
        m = self.m
        try:
            if self.stack is None:
                self.stack = Memory(bytearray(scene.stack_segment()))
            m.stack = self.stack                 # for the view of the cockpit
            if self.replay is None:
                self.replay = replay.new_buffer()
                m[0x2C20] = 0x8000               # the segment of the recording (kept here)
                replay.start(m, self.replay)
            m.replay = self.replay
            effects.update(m, self.stack)        # C77C at the start of the step: the effects of the earlier hits move
            calls = world.world_step(m, keys, self.stack) + g.laps_and_pit(m)
            more, hits = field.field_step(m)
            calls += more
            for hit in hits:                     # sparks, debris and crashes: the effect of each hit (C8D1)
                effects.effect(m, self.stack, *hit)
            replay.record_frame(m, self.replay)  # 88E1: the cars of this frame in the recording of the replay
            effects.clear_flags(m)               # the drawing of the frame (C88D) marks the effects as seen
            car_sound.engine_and_nearby(m)
            if m[s.SESSION] == s.RACE:
                calls += rules.director(m)
        except (ZeroDivisionError, OverflowError, RuntimeError, special_error()) as problem:
            self.error = f"the rebuild stopped ({problem}): press R"
            return
        self.steps += 1
        for kind, number in calls:
            if kind == "event" and number in EVENTS:
                self.say(EVENTS[number])
            elif (kind, number) == c.PIT_BOARD:
                self.setup.open_pit(m)
            elif (kind, number) == g.LAP_INFO and m.data[g.LAP_FLAG] and m[g.LAPS] > 1:
                self.say(f"timed lap {m[g.LAPS] - 1} of {g.QUALIFYING_LAPS}: "
                         f"{lap_time(m, g.LAST_TEXT)}", 4)
            elif (kind, number) == g.STANDINGS and m[s.SESSION] == s.RACE:
                self.result = "\n".join((
                    "RACE FINISHED",
                    f"position   {m[RACE_PLACE]} of {g.OTHER_COUNT + 1}",
                    "", "Enter or Esc close   E new race"))
            elif (kind, number) == g.STANDINGS:
                self.result = "\n".join((
                    "QUALIFYING RESULT",
                    f"average lap {lap_time(m, g.AVERAGE_TEXT)}",
                    f"average     {m[g.AVERAGE_SPEED] / 100:.2f} mph",
                    f"position    {m[g.PLAYER_PLACE]} of {g.OTHER_COUNT + 1}",
                    "", "Enter or Esc close   Q try again"))
        if not m.data[s.PIT_FLAGS] & 1:
            self.setup.close_pit()
        flags = m.data[g.FLAG_STATE]
        if m[s.SESSION] == s.RACE and flags != self.flags:
            self.flags = flags
            if flags & 2:
                self.say("YELLOW FLAG", 4)
            elif flags & 0x04:
                self.say("LAST LAP", 4)

    def report(self):
        m = self.m
        damaged = [name for bit, name in enumerate(DAMAGE)
                   if m.data[car_state.DAMAGE_FLAGS] & 1 << bit]
        timing = [f"this lap {lap_time(m, g.CURRENT_TEXT):>9}"]
        for name, speed, text in (("last lap", g.LAST_SPEED, g.LAST_TEXT),
                                  ("best lap", g.BEST_SPEED, g.BEST_TEXT)):
            if m[speed]:
                timing.append(f"{name} {lap_time(m, text):>9} {m[speed] / 100:6.2f} mph")
            else:
                timing.append(f"{name} {'-':>9}")
        if m[s.SESSION] == s.QUALIFYING:
            timing.append(f"timed laps  {max(m[g.LAPS] - 1, 0)} of {g.QUALIFYING_LAPS}")
            if m[g.AVERAGE_SPEED]:
                timing.append(f"average  {lap_time(m, g.AVERAGE_TEXT):>9} "
                              f"{m[g.AVERAGE_SPEED] / 100:6.2f} mph")
        elif m[s.SESSION] == s.RACE:
            timing.append(f"place    {m[RACE_PLACE]:4d} of {g.OTHER_COUNT + 1}")
            timing.append(f"laps left {m.data[g.PLAYER + 4]:8d}")
        else:
            timing.append(f"laps     {m[g.LAPS]:9d}")
        return "\n".join((
            SESSION_NAMES[m[s.SESSION]].upper(),
            f"speed    {m[car_state.SPEED] * MPH:6.1f} mph",
            f"gear     {m[e.GEAR] + 1:6d}",
            f"engine   {m[e.RPM]:6d} rpm",
            f"fuel     {m[e.FUEL + 2] / 32:6.1f} gal",
            f"steering {signed(m[car_state.STEERING]):6d}",
            f"lap      {m[ALONG_LAP] / LAP_LENGTH:6.1%}",
            f"lateral  {signed(m[LATERAL]):6d}",
            *timing,
            f"damage   {'on' if m.data[car_state.OPTIONS] & car_state.DAMAGE_ENABLED else 'off':>6}",
            f"boost    {boost_level(m):6d}",
            f"bars  front {bar_position(m, s.FRONT_BAR)} rear {bar_position(m, s.REAR_BAR)}",
            *(f" broken: {name}" for name in damaged)))


def edge_points(m):
    """Plane points of the two lateral limits and of the border of the grass, along a lap."""
    inner, outer, grass = [], [], []
    for along in range(0, LAP_LENGTH + 1, 100):
        along %= LAP_LENGTH
        place = plane_point(along)
        scratch = Memory(m.data)
        x, y = place(CORNER_MIDDLE)
        scratch[car_state.X], scratch[car_state.Y] = x & 0xFFFF, y & 0xFFFF
        k.track_position(scratch)
        limits = signed(scratch[k.LIMIT_INNER]), signed(scratch[k.LIMIT_OUTER])
        border = next((across for across in range(limits[0], 0x129)
                       if not off_track(along, across)), 0x128)
        inner.append(place(limits[0]))
        outer.append(place(limits[1]))
        grass.append(place(border))
    return inner, outer, grass


def plane_point(along):
    """Inverse of the track position, for drawing: a function from lateral to (x, y)."""
    straights = ((0, 9900, lambda lateral: (2 * (along - 0x1356), 6722 + lateral)),
                 (0x3DE0 - 1980, 1980,
                  lambda lateral: (14642 + lateral, 2 * (0x3A02 - along))),
                 (0x7404 - 9900, 9900,
                  lambda lateral: (2 * (0x60AE - along), -6722 - lateral)),
                 (0x8B38 - 1980, 1980,
                  lambda lateral: (-14642 - lateral, 2 * (along - 0x875A))))
    for first, size, place in straights:
        if first <= along < first + size:
            return place
    # Otherwise a quarter circle: its first along, centre and first angle (clockwise).
    for first, centre_x, centre_y, angle in ((0x26AC, 9900, 1980, pi / 2),
                                             (0x3DE0, 9900, -1980, 0),
                                             (0x7404, -9900, -1980, -pi / 2),
                                             (0x8B38, -9900, 1980, -pi)):
        if first <= along < first + k.CORNER_LENGTH:
            break
    angle -= pi / 2 * (along - first) / k.CORNER_LENGTH

    def place(lateral):
        radius = k.CORNER_RADIUS + lateral
        return (round(centre_x + radius * cos(angle)), round(centre_y + radius * sin(angle)))
    return place


def livery_colours(livery):
    """The colours of a car as the game's palette gives them: the body and the wings. The livery word has the colour that replaces the template's 0Ch in
    its low byte (the smaller parts: the wings) and the one that replaces 09h in its high byte (most of the car: the body)."""
    dac = palette.load()[1][2]

    def rgb(number):
        r, g_, b = dac[number if number < 8 else number + 8]
        return f"#{r:02x}{g_:02x}{b:02x}"
    return rgb(livery >> 8 & 0xF), rgb(livery & 0xF)


class View:
    def __init__(self, car, no_sound=False):
        self.car, self.scale = car, 0.35
        self.keys, self.releases = {}, {}
        self.root = tkinter.Tk()
        self.root.title("Rebuilt track")
        self.canvas = tkinter.Canvas(self.root, width=1200, height=820, background="#2f6b2f",
                                     highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.root.bind("<KeyPress>", self.press)
        self.root.bind("<KeyRelease>", self.release)
        self.root.bind("<FocusOut>", lambda event: self.keys.clear())
        self.audio = audio.AudioOutput(car)
        self.cockpit, self.view_cockpit = None, False
        self.tape = None
        self.tape_keys, self.tape_down = set(), set()
        self.wipe = None
        self.timer_last, self.timer_owed = time.monotonic(), 0.0
        self.zoom = ZOOM
        if self.audio.available and not no_sound:
            car.driver = AdlibDriver()
            car.reset()                         # starts the car sounds
            self.audio.start()
        self.root.protocol("WM_DELETE_WINDOW", self.quit)
        self.edges = edge_points(car.m)
        self.draw_world()
        self.next_step = time.monotonic()

    def quit(self):
        self.audio.stop()
        self.root.destroy()

    def press(self, event):
        name = event.keysym.lower()
        if name in self.releases:               # automatic repetition, not a real release
            self.root.after_cancel(self.releases.pop(name))
        if name in self.keys:                   # still held, even if a panel has opened
            return
        if self.tape is not None and self.replay_key(name):
            return
        if self.car.result and name in ("escape", "return", "kp_enter"):
            self.car.result = None
            self.draw()
        elif self.car.setup.key(self.car.m, name):
            self.keys.pop(name, None)
            self.draw()
        elif name in SCANCODES:
            self.keys[name] = SCANCODES[name]
        elif name == "escape":
            self.quit()
        elif name == "i":
            self.toggle_replay()
        elif name == "v":
            self.view_cockpit = not self.view_cockpit
            self.canvas.itemconfigure("world", state="hidden" if self.view_cockpit else "normal")
            self.canvas.delete("cockpit")
            self.draw()
        elif name == "m":
            self.audio.muted = not self.audio.muted
            self.car.say("sound off" if self.audio.muted else "sound on", 2)
            self.draw()
        elif name == "k":                       # the car: its dashboard in the cockpit and the engine of the sound
            model = (self.car.model + 1) % 3     # as in the garage: its setup and its engine, a new session
            self.keys.clear()
            self.car.choose(model)
            self.car.say(f"car: {CAR_NAMES[model]}", 3)
            self.draw()
        elif name == "l":                       # the length of the next race
            lengths = RACE_LENGTHS
            self.car.laps = lengths[(lengths.index(self.car.laps) + 1) % len(lengths)] \
                if self.car.laps in lengths else lengths[0]
            self.car.say(f"next race: {self.car.laps} laps", 3)
            self.draw()
        elif name in ("r", "p", "t", "q", "e"):
            if name in ("t", "q", "e"):
                self.car.session = {"t": s.PRACTICE, "q": s.QUALIFYING}.get(name, s.RACE)
            self.keys.clear()
            self.car.reset(on_straight=name == "p")
        elif name == "g":
            self.car.m.data[car_state.OPTIONS] ^= car_state.DAMAGE_ENABLED
        elif name in ("prior", "next", "kp_add", "kp_subtract"):
            factor = 0.8 if name in ("next", "kp_subtract") else 1.25
            self.scale = min(max(self.scale * factor, 0.02), 1.5)
            self.draw_world()

    def release(self, event):
        name = event.keysym.lower()

        def forget():
            self.keys.pop(name, None)
            self.releases.pop(name, None)
        if name in self.keys:
            self.releases[name] = self.root.after(30, forget)

    def screen(self, points):
        return [value * self.scale for point in points for value in point]

    def draw_world(self):
        canvas = self.canvas
        canvas.delete("all")
        self.offset = (0, 0)
        inner, outer, grass = self.edges
        canvas.create_polygon(self.screen(outer), fill="#55565a", outline="", tags="world")
        canvas.create_polygon(self.screen(grass), fill="#3d7d35", outline="", tags="world")
        canvas.create_polygon(self.screen(inner), fill="#2f6b2f", outline="", tags="world")
        for edge in (inner, outer):
            canvas.create_line(self.screen(edge), fill="#e8e8e8", width=3, tags="world")
        for index in range(0, len(outer) - 1, 5):       # marks that show the movement
            canvas.create_line(self.screen((grass[index], outer[index])), fill="#77787c",
                               tags="world")
        line = plane_point(g.FINISH_LINE)
        scratch = Memory(self.car.m.data)
        x, y = line(CORNER_MIDDLE)
        scratch[car_state.X], scratch[car_state.Y] = x & 0xFFFF, y & 0xFFFF
        k.track_position(scratch)
        ends = [line(signed(scratch[limit])) for limit in (k.LIMIT_INNER, k.LIMIT_OUTER)]
        canvas.create_line(self.screen(ends), fill="white", width=5, dash=(6, 4),
                           tags="world")
        for shape in (b.PIT_WALL, b.PIT_ENTRY, b.BOX_SIDE, b.PIT_END, b.LAST_SHAPE):
            for start, end in b.segments(self.car.m, shape):
                ends = [(signed(x), signed(y)) for x, y in (start, end)]
                canvas.create_line(self.screen(ends), fill="#ffd23f", width=2, tags="world")

    def positions(self):
        """The plane position, direction and behaviour of the other cars that are on the track.

        The cars in the circular list round the lap are on the track; the others are parked
        or not placed, and their records hold old values.
        """
        m = self.car.m
        scratch = Memory(m.data)
        found, record = [], m[g.PLAYER + c_next()]
        while record != g.PLAYER and len(found) <= g.OTHER_COUNT:
            if m[record + 0x8] != 0xD8F0:
                plane.track_to_plane(scratch, m[record + ALONG_RECORD], m[record + 8])
                found.append((signed(scratch[plane.X]), signed(scratch[plane.Y]),
                              scratch[plane.DIRECTION], m[record + 0x26], m[record + 0x19]))
            record = m[record + c_next()]
        return found

    def draw_others(self, found, centre_x, centre_y, player_x, player_y):
        """The cars near enough to be in the window."""
        for x, y, direction, behaviour, livery in found:
            if abs(x - player_x) * self.scale > centre_x + 100 \
                    or abs(y - player_y) * self.scale > centre_y + 100:
                continue                                  # outside the window
            body, accent = livery_colours(livery)
            body = {special.CRASH: "#9b30d0", special.RETIRED: "#2c3e50"}.get(behaviour, body)
            self.draw_shape(centre_x + (x - player_x) * self.scale,
                            centre_y + (y - player_y) * self.scale, direction, body,
                            0b1111 if behaviour == special.CRASH else 0, accent=accent)

    def draw_car(self, x, y):
        m = self.car.m
        body, accent = livery_colours(m[car_choice.PLAYER_LIVERY])
        self.draw_shape(x, y, m[car_state.HEADING], body, m.data[car_state.DAMAGE_FLAGS],
                        signed(m[car_state.STEERING]), accent=accent)

    def draw_shape(self, x, y, heading, body, broken=0, steering=0, accent="#f4f4f4"):
        """The shape of a car seen from above (drawing size only, not game data)."""
        cosine, sine = (v / 0x4000 for v in cos_sin(heading))
        forward, left = (cosine, -sine), (-sine, -cosine)

        def box(along, across, length, width, turn=0, **style):
            c_turn, s_turn = (v / 0x4000 for v in cos_sin(turn & 0xFFFF))
            points = []
            for i, j in ((1, 1), (1, -1), (-1, -1), (-1, 1)):
                u, v = i * length / 2, j * width / 2
                a = along + u * c_turn - v * s_turn
                c_ = across + u * s_turn + v * c_turn
                points += [x + self.scale * (a * forward[0] + c_ * left[0]),
                           y + self.scale * (a * forward[1] + c_ * left[1])]
            self.canvas.create_polygon(points, tags="car", **style)

        box(0, 0, 90, 16, fill=body)
        box(8, 0, 30, 24, fill=body)
        box(44, 0, 6, 34, fill=accent)
        box(-42, 0, 8, 36, fill=accent)
        for wheel, (along, across) in enumerate(((-30, 18), (-30, -18), (28, 17), (28, -17))):
            turn = steering if wheel >= 2 else 0
            box(along, across, 18, 10, turn, fill="#ff9f1c" if broken & 1 << wheel else "#111111")

    def box(self, x, y, anchor, text, colour="white"):
        """Text on a dark background."""
        shown = self.canvas.create_text(x, y, anchor=anchor, text=text, fill=colour,
                                        font=("monospace", 9), tags="panel")
        left, top, right, bottom = self.canvas.bbox(shown)
        shade = self.canvas.create_rectangle(left - 8, top - 6, right + 8, bottom + 6,
                                             fill="#1b1b1b", outline="", tags="panel")
        self.canvas.tag_lower(shade, shown)

    VIEW_NAMES = ("IN CAR", "BEHIND", "TRACK", "TV", "SKY", "LEADER")

    def toggle_replay(self):
        """I: the Instant Replay of the last seconds (the tape the car records); I again or Esc leaves it."""
        if self.tape is not None:
            self.leave_replay()
            self.draw()
            return
        recording = self.car.replay
        if recording is None or self.car.m[replay.FRAMES] < 3:
            self.car.say("nothing recorded yet", 2)
            return self.draw()
        m = Memory(bytearray(self.car.m.data))
        stack = Memory(bytearray((getattr(self.car.m, "stack", None) or self.cockpit_stack()).data))
        self.tape = (m, Memory(bytearray(recording.data)), stack)
        self.wipe = None
        self.driving_sound = (self.car.driver, self.car.layer)
        if self.car.driver is not None:                          # the sound of the replay: the same sound layer on the memory of the tape
            self.car.driver, self.car.layer = audio.new_driver_and_layer(m, self.car.driver)
        replay_play.start(m)
        self.keys.clear()
        self.view_cockpit = True
        self.canvas.itemconfigure("world", state="hidden")
        self.canvas.delete("cockpit")
        self.draw()

    def leave_replay(self):
        self.tape = None
        if getattr(self, "driving_sound", None) is not None:
            self.car.driver, self.car.layer = self.driving_sound
            self.driving_sound = None
            if self.car.layer is not None:
                self.car.driver, self.car.layer = audio.new_driver_and_layer(self.car.m, self.car.driver)

    def cockpit_stack(self):
        if self.cockpit is None:
            self.cockpit = Cockpit()
        return self.cockpit.stack

    REPLAY_KEYS = {"space": "space", "down": "down", "up": "up", "tab": "tab", "iso_left_tab": "tab", "backspace": "backspace", "p": "p",
                   "left": "left", "right": "right", "comma": "comma", "period": "period", "escape": "escape", "i": "escape"}

    def replay_key(self, name):
        """The keys of the replay are the game's (A798, `replay_play.keys`): Space, Down, Tab the next view, Shift-Tab, Backspace, Up the previous,
        Right/full stop forward fast (a step when paused), Left/comma backward, P pause, Escape (or I) leave. They reach the next frame of the tape."""
        key = self.REPLAY_KEYS.get(name)
        if key:
            self.tape_keys.add(key)
            if name == "iso_left_tab":
                self.tape_down.add("lshift")
        return True

    def draw_replay(self):
        m, buffer, stack = self.tape
        if self.cockpit is None:
            self.cockpit = Cockpit()
        if self.wipe is None:
            left = replay_play.step(m, buffer, stack, self.tape_keys, self.tape_down)
            self.tape_keys, self.tape_down = set(), set()
            if left:
                self.leave_replay()
                return self.draw()
            if m.data[replay_play.OVER]:                 # the end of the tape: the rolling line of the game (entry 64h) brings in the next frame
                self.cockpit.begin_wipe(m, stack)
                self.wipe = 0
            else:
                self.cockpit.render_replay(m, stack)
        else:
            self.cockpit.wipe(self.wipe)
            self.wipe += 2
            if self.wipe > 0x7A:
                self.wipe, m.data[replay_play.OVER] = None, 0
        self.advance_timer()
        self.show_cockpit()
        self.canvas.create_text(12, 12, anchor="nw", fill="yellow", font=("sans", 14, "bold"), tags="panel",
                                text=f"REPLAY · VIEW: {self.VIEW_NAMES[m.data[0x2F4F]]}")
        self.canvas.create_text(self.canvas.winfo_width() / 2, self.canvas.winfo_height() - 6, anchor="s", fill="white",
                                font=("sans", 9), tags="panel",
                                text="Space/Tab view · Left/Right backwards/forward fast · P pause · I or Esc leave")

    def advance_timer(self):
        """The timer of the game ticks 60 times a second: the colours of the tyres turn with the speed of the wheel."""
        now = time.monotonic()
        owed = self.timer_owed + (now - self.timer_last) * 60
        self.timer_last, ticks = now, int(owed)
        self.timer_owed = owed - ticks
        if self.cockpit is not None:
            self.cockpit.advance(self.car.m, min(ticks, 12))

    def draw_cockpit(self):
        """The view from the car: the scene of the game at 320x200, three times larger."""
        if self.cockpit is None:
            self.cockpit = Cockpit()
        self.advance_timer()
        self.cockpit.render(self.car.m)
        self.show_cockpit()

    def show_cockpit(self):
        """Show the frame just drawn: the picture for the step of the colour cycle now; the pictures of the two
        other steps are made when the cycle gets there (the palette of the original changes 60 times a second,
        the pictures are only made when the scene is redrawn, 15 times a second)."""
        canvas = self.canvas
        self.cockpit_images = {}
        width, height = canvas.winfo_width(), canvas.winfo_height()
        canvas.delete("cockpit", "car", "panel")
        self.cockpit_item = canvas.create_image(width / 2, height / 2, tags="cockpit")
        self.cockpit_state = None
        self.show_palette()
        text = self.car.error or (self.car.message if self.car.steps < self.car.message_until else "")
        canvas.create_text(width / 2, 24, text=text, fill="yellow", font=("sans", 16, "bold"), tags="panel")
        canvas.create_text(width / 2, height - 6, anchor="s", fill="white", font=("sans", 9), tags="panel",
                           text="V top view · K car · arrows drive · Space brake · R restart · Esc quit")

    def show_palette(self):
        """Put on the canvas the picture for the step of the colour cycle (it changes at the speed of the timer)."""
        state = self.cockpit.show_colours()
        if state == self.cockpit_state:
            return
        image = self.cockpit_images.get(state)
        if image is None:
            image = self.cockpit_images[state] = tkinter.PhotoImage(data=self.cockpit.ppm(state)).zoom(self.zoom)
        self.canvas.itemconfigure(self.cockpit_item, image=image)
        self.cockpit_state = state

    def draw(self):
        if self.tape is not None:
            return self.draw_replay()
        if self.view_cockpit:
            return self.draw_cockpit()
        canvas, m = self.canvas, self.car.m
        width, height = canvas.winfo_width(), canvas.winfo_height()
        x, y = signed(m[car_state.X]), signed(m[car_state.Y])
        offset = (width / 2 - x * self.scale, height / 2 - y * self.scale)
        canvas.move("world", offset[0] - self.offset[0], offset[1] - self.offset[1])
        self.offset = offset
        canvas.delete("car", "panel")
        found = self.positions()
        self.draw_others(found, width / 2, height / 2, x, y)
        self.draw_car(width / 2, height / 2)
        self.box(16, 14, "nw", self.car.report())
        self.box(width - 16, 180, "ne", "\n".join(tyre_lines(m)))
        # Map of the whole track
        small, centre = 0.008, (width - 140, 90)
        for edge in self.edges[:2]:
            points = [centre[i] + point[i] * small for point in edge for i in (0, 1)]
            canvas.create_line(points, fill="white", tags="panel")
        for other_x, other_y, _, behaviour, _ in found:        # the other cars on the map
            colour = "#9b30d0" if behaviour == special.CRASH else "#2a6fdb"
            canvas.create_oval(centre[0] + other_x * small - 2, centre[1] + other_y * small - 2,
                               centre[0] + other_x * small + 2, centre[1] + other_y * small + 2,
                               fill=colour, outline="", tags="panel")
        dot = centre[0] + x * small, centre[1] + y * small
        canvas.create_oval(dot[0] - 4, dot[1] - 4, dot[0] + 4, dot[1] + 4, fill="red",
                           tags="panel")
        panel = self.car.setup.text(m)
        if panel:
            self.box(width - 16, height - 85, "se", panel, "#ffd23f")
        if self.car.result:
            self.box(width / 2 - 100, height - 180, "center", self.car.result, "#ffd23f")
        text = self.car.error or (
            self.car.message if self.car.steps < self.car.message_until else "")
        canvas.create_text(width / 2, 40, text=text, fill="yellow",
                           font=("sans", 16, "bold"), tags="panel")
        canvas.create_text(width / 2, height - 6, anchor="s", justify="center",
                           fill="white", font=("sans", 9), tags="panel",
                           text="arrows drive · Space brake · C hold · R restart · P straight\n"
                                f"T practice · Q qualify · E race {self.car.laps} laps · "
                                "L race length (10, 30, 60, 200)\n"
                                "F3-F10 setup · 1-9 boost · G damage · M sound · V cockpit · PgUp/PgDn zoom · Esc quit")

    def tick(self):
        now = time.monotonic()
        if now - self.next_step > 1:            # fell far behind: do not try to catch up
            self.next_step = now
        stepped = False
        while now >= self.next_step:
            if self.tape is None:
                self.car.step(set(self.keys.values()))
            self.next_step += 1 / STEPS_PER_SECOND
            stepped = True
        self.audio.pump(now)
        if stepped:
            self.draw()
        elif self.view_cockpit and self.cockpit is not None:
            self.advance_timer()
            self.show_palette()                          # only the colours moved
        self.root.after(5, self.tick)

    def run(self):
        self.root.after(50, self.tick)
        self.root.mainloop()


def main():
    arguments = [a for a in sys.argv[1:] if a not in ("--no-sound",) and not a.startswith("--zoom")]
    if len(arguments) > 1:
        sys.exit(__doc__)
    view = View(Car(starting_state(arguments[0] if arguments else "DEFSET.1")), no_sound="--no-sound" in sys.argv)
    for argument in sys.argv:
        if argument.startswith("--zoom="):
            view.zoom = max(1, min(int(argument[7:]), 4))
    view.run()


if __name__ == "__main__":
    main()
