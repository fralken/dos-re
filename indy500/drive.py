"""Drive the rebuilt car on the rebuilt track, seen from above.

Usage: drive.py [STATE.jsonl]

Only the rebuilt logic runs: no emulator and no original code. The tables are read from the
user's own copy of the unpacked executable, and the starting state of the car from a log
recorded in play (by default the first standing car found in work/indy500/*.jsonl), so
nothing from the game is stored here. The simulation advances 15 times a second, as the
original does (see docs/indy500/notes.md).

Keys:  arrows or A/D steer, Up/W/N throttle, Space/B/S brake, Down/X reverse (pedals at
       rest), C hold speed, T practice from the pit, Q qualifying, R start the session
       again, P practice standing on the main straight, G damage on/off, PageUp/PageDown
       zoom, Esc quit.
Sessions: as in the game. Practice starts in the pit box with cold tyres and no damage;
       qualifying starts moving before the line, with damage, and is the average of four
       laps. Standing in the box opens the pit board (Space and Backspace choose, . and ,
       change the fuel, Enter refuels or mounts a new tyre).
Setup: as in the game. F3 to F10 open a panel (the same key or Esc closes it); in it
       . and , change, Space and Backspace choose, Enter refuels or mounts a new tyre.
       1 to 9 turbo boost; the two keys right of 0 front anti-roll bar, the two right of P
       rear bar. Outside practice the panels work only in the pit box. The settings and
       the best lap are kept when a session starts.
"""
import json, sys, time, tkinter
from math import cos, pi, sin
from pathlib import Path

import barriers as b
import controls as c
import engine as e
import laps as g
import session
import track as k
import wall_response as w
import world
import settings as s
from drive_setup import Setup, bar_position, boost_level, tyre_lines
from fixed_math import DATA_SEGMENT, _table, cos_sin, signed
from suspension import ALONG_LAP, LATERAL, TRACK_ANGLE, off_track
from track_limits import LAP_LENGTH

LOGS = Path(__file__).parent.parent / "work/indy500"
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
SESSION_NAMES = ("practice", "qualifying", "race")


def starting_state(paths):
    """A data segment image holding a standing, undamaged car recorded in play."""
    image = bytearray(bytes(_table(DATA_SEGMENT, 0, 0xFFFF, "B")).ljust(0x10000, b"\0"))
    for path in paths:
        for line in path.read_text().splitlines():
            block = bytes.fromhex(json.loads(line).get("before", ""))
            if len(block) < 0x300:
                continue
            m = w.Memory(image)
            base = OTHER_BASES.get(len(block), BLOCK)
            m.data[base:base + len(block)] = block
            if (m[w.SPEED] < 30 and not m.data[w.DAMAGE_FLAGS] and m[e.FUEL + 2]
                    and m[LATERAL] < 100):
                return bytes(m.data)
    sys.exit("no standing car found in the logs; give a log recorded from the pit lane")


def lap_time(m, text):
    """One of the game's time texts as m:ss.hh."""
    digits = m.data[text:text + 5].decode("ascii", "replace")
    return f"{digits[0]}:{digits[1:3]}.{digits[3:]}"


class Car:
    """The state of the car, and the messages and results to show."""

    def __init__(self, image):
        self.start = image
        self.m, self.setup, self.session = None, Setup(), s.PRACTICE
        self.reset()

    def reset(self, on_straight=False):
        """Start the current session again; on_straight starts a practice on the straight."""
        if on_straight:
            self.session = s.PRACTICE
        old, self.m = self.m, w.Memory(self.start)
        m = self.m
        if old is None:
            m[g.BEST_SPEED] = 0
            m.data[g.BEST_TEXT:g.BEST_TEXT + 5] = b"00000"
        else:                                   # the game keeps these between sessions
            self.setup.carry(old, m)
            m[g.BEST_SPEED] = old[g.BEST_SPEED]
            m.data[g.BEST_TEXT:g.BEST_TEXT + 5] = old.data[g.BEST_TEXT:g.BEST_TEXT + 5]
        m[s.SESSION] = self.session
        record = session.QUALIFYING_RECORD if self.session == s.QUALIFYING else \
            session.PRACTICE_RECORD
        for offset, value in zip((session.RECORD_ALONG, session.RECORD_LATERAL,
                                  session.RECORD_SPEED), record):
            m[g.PLAYER + offset] = value
        session.start_session(m)
        # The game also sets the plane position (7B25, not rebuilt): use the drawing inverse.
        x, y = plane_point(m[ALONG_LAP])(signed(m[LATERAL]))
        if on_straight:
            x, y = -4000, 6722 + 450
            m[w.HEADING] = m[w.VELOCITY_ANGLE] = 0
            m[g.CROSSING] = 0                   # the first crossing only starts the timing
            m[g.LAP_TIME] = 0
            m.data[g.CURRENT_TEXT:g.CURRENT_TEXT + 5] = b"00000"
        m[w.X], m[w.Y] = x & 0xFFFF, y & 0xFFFF
        m[w.IMPACT] = 0
        k.track_position(m)
        m[b.PREVIOUS_ALONG], m[b.PREVIOUS_LATERAL] = m[ALONG_LAP], m[LATERAL]
        k.track_direction(m, m[ALONG_LAP], m[LATERAL])
        self.setup.close_pit()
        self.steps = 0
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
            calls = world.world_step(m, keys) + g.laps_and_pit(m)
        except (ZeroDivisionError, OverflowError, RuntimeError) as problem:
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
            elif (kind, number) == g.STANDINGS:
                self.result = "\n".join((
                    "QUALIFYING RESULT",
                    f"average lap {lap_time(m, g.AVERAGE_TEXT)}",
                    f"average     {m[g.AVERAGE_SPEED] / 100:.2f} mph",
                    f"position    {m[g.PLAYER_PLACE]} of {g.OTHER_COUNT + 1}",
                    "", "Enter or Esc close   Q try again"))
        if not m.data[s.PIT_FLAGS] & 1:
            self.setup.close_pit()

    def report(self):
        m = self.m
        damaged = [name for bit, name in enumerate(DAMAGE)
                   if m.data[w.DAMAGE_FLAGS] & 1 << bit]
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
        else:
            timing.append(f"laps     {m[g.LAPS]:9d}")
        return "\n".join((
            SESSION_NAMES[m[s.SESSION]].upper(),
            f"speed    {m[w.SPEED] * MPH:6.1f} mph",
            f"gear     {m[e.GEAR] + 1:6d}",
            f"engine   {m[e.RPM]:6d} rpm",
            f"fuel     {m[e.FUEL + 2] / 32:6.1f} gal",
            f"steering {signed(m[w.STEERING]):6d}",
            f"lap      {m[ALONG_LAP] / LAP_LENGTH:6.1%}",
            f"lateral  {signed(m[LATERAL]):6d}",
            *timing,
            f"damage   {'on' if m.data[w.OPTIONS] & w.DAMAGE_ENABLED else 'off':>6}",
            f"boost    {boost_level(m):6d}",
            f"bars  front {bar_position(m, s.FRONT_BAR)} rear {bar_position(m, s.REAR_BAR)}",
            *(f" broken: {name}" for name in damaged)))


def edge_points(m):
    """Plane points of the two lateral limits and of the border of the grass, along a lap."""
    inner, outer, grass = [], [], []
    for along in range(0, LAP_LENGTH + 1, 100):
        along %= LAP_LENGTH
        place = plane_point(along)
        scratch = w.Memory(m.data)
        x, y = place(CORNER_MIDDLE)
        scratch[w.X], scratch[w.Y] = x & 0xFFFF, y & 0xFFFF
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


class View:
    def __init__(self, car):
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
        self.edges = edge_points(car.m)
        self.draw_world()
        self.next_step = time.monotonic()

    def press(self, event):
        name = event.keysym.lower()
        if name in self.releases:               # automatic repetition, not a real release
            self.root.after_cancel(self.releases.pop(name))
        if name in self.keys:                   # still held, even if a panel has opened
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
            self.root.destroy()
        elif name in ("r", "p", "t", "q"):
            if name in ("t", "q"):
                self.car.session = s.QUALIFYING if name == "q" else s.PRACTICE
            self.keys.clear()
            self.car.reset(on_straight=name == "p")
        elif name == "g":
            self.car.m.data[w.OPTIONS] ^= w.DAMAGE_ENABLED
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
        scratch = w.Memory(self.car.m.data)
        x, y = line(CORNER_MIDDLE)
        scratch[w.X], scratch[w.Y] = x & 0xFFFF, y & 0xFFFF
        k.track_position(scratch)
        ends = [line(signed(scratch[limit])) for limit in (k.LIMIT_INNER, k.LIMIT_OUTER)]
        canvas.create_line(self.screen(ends), fill="white", width=5, dash=(6, 4),
                           tags="world")
        for shape in (b.PIT_WALL, b.PIT_ENTRY, b.BOX_SIDE, b.PIT_END, b.LAST_SHAPE):
            for start, end in b.segments(self.car.m, shape):
                ends = [(signed(x), signed(y)) for x, y in (start, end)]
                canvas.create_line(self.screen(ends), fill="#ffd23f", width=2, tags="world")

    def draw_car(self, x, y):
        m = self.car.m
        cosine, sine = (v / 0x4000 for v in cos_sin(m[w.HEADING]))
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

        box(0, 0, 90, 16, fill="#d7261e")               # drawing size only, not game data
        box(8, 0, 30, 24, fill="#d7261e")
        box(44, 0, 6, 34, fill="#f4f4f4")
        box(-42, 0, 8, 36, fill="#f4f4f4")
        for wheel, (along, across) in enumerate(((-30, 18), (-30, -18), (28, 17), (28, -17))):
            broken = m.data[w.DAMAGE_FLAGS] & 1 << wheel
            turn = signed(m[w.STEERING]) if wheel >= 2 else 0
            box(along, across, 18, 10, turn, fill="#ff9f1c" if broken else "#111111")

    def box(self, x, y, anchor, text, colour="white"):
        """Text on a dark background."""
        shown = self.canvas.create_text(x, y, anchor=anchor, text=text, fill=colour,
                                        font=("monospace", 9), tags="panel")
        left, top, right, bottom = self.canvas.bbox(shown)
        shade = self.canvas.create_rectangle(left - 8, top - 6, right + 8, bottom + 6,
                                             fill="#1b1b1b", outline="", tags="panel")
        self.canvas.tag_lower(shade, shown)

    def draw(self):
        canvas, m = self.canvas, self.car.m
        width, height = canvas.winfo_width(), canvas.winfo_height()
        x, y = signed(m[w.X]), signed(m[w.Y])
        offset = (width / 2 - x * self.scale, height / 2 - y * self.scale)
        canvas.move("world", offset[0] - self.offset[0], offset[1] - self.offset[1])
        self.offset = offset
        canvas.delete("car", "panel")
        self.draw_car(width / 2, height / 2)
        self.box(16, 14, "nw", self.car.report())
        self.box(width - 16, 180, "ne", "\n".join(tyre_lines(m)))
        # Map of the whole track
        small, centre = 0.008, (width - 140, 90)
        for edge in self.edges[:2]:
            points = [centre[i] + point[i] * small for point in edge for i in (0, 1)]
            canvas.create_line(points, fill="white", tags="panel")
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
                           text="arrows drive · Space brake · C hold · T practice · Q qualify"
                                " · R restart · P straight\nF3-F10 setup · 1-9 boost"
                                " · G damage · PgUp/PgDn zoom · Esc quit")

    def tick(self):
        now = time.monotonic()
        if now - self.next_step > 1:            # fell far behind: do not try to catch up
            self.next_step = now
        stepped = False
        while now >= self.next_step:
            self.car.step(set(self.keys.values()))
            self.next_step += 1 / STEPS_PER_SECOND
            stepped = True
        if stepped:
            self.draw()
        self.root.after(5, self.tick)

    def run(self):
        self.root.after(50, self.tick)
        self.root.mainloop()


def main():
    if len(sys.argv) > 2:
        sys.exit(__doc__)
    paths = [Path(sys.argv[1])] if len(sys.argv) == 2 else \
        sorted(LOGS.glob("live*.jsonl"), reverse=True)
    View(Car(starting_state(paths))).run()


if __name__ == "__main__":
    main()
