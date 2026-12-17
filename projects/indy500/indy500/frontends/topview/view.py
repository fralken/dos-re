"""Drive the rebuilt car on the rebuilt track, seen from above (the stylised view).

Usage: python3 -m indy500.frontends.topview [SETTINGS_FILE] [--no-sound]      (DEFSET.1 to 3 or SETTING.1 to 3)

Only the rebuilt logic runs: no emulator and no original code. The tables are read from the
user's own copy of the unpacked executable, and the setup of the car from a settings file of
the game (DEFSET.1 by default), both in work/indy500/run (see CLAUDE.md), so nothing from the
game is stored here. The simulation advances 15 times a second, as the original does (see
docs/README.md).

Keys:  H shows the list of all the keys over the window. Arrows or A/D steer, Up/W/N throttle, Space/B/S brake, Down/X reverse (pedals at
       rest), C hold speed, T practice from the pit, Q qualifying, R start the session
       again, O practice standing on the main straight, P pause, Ctrl+S the sound (on, low, off), G damage on/off, PageUp/PageDown
       zoom, K the car (red, blue or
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
from math import cos, pi, sin
import sys
import time
import tkinter

from indy500.core import car_state, messages
from indy500.core.fixed_math import WORD, cos_sin, signed
from indy500.core.memory import Memory
from indy500.drivers import palette
from indy500.drivers.adlib import AdlibDriver
from indy500.engine.game import STEPS_PER_SECOND, starting_state
from indy500.field import cars, special
from indy500.gameplay.rules import GONE
from indy500.frontends.platform import audio
from indy500.frontends.topview.car import Car
from indy500.frontends.topview.help import FOOTER, help_text
from indy500.frontends.topview.setup import tyre_lines
from indy500.physics import barriers as b
from indy500.physics.suspension import off_track
from indy500.race import car_choice, laps as g, settings as s
from indy500.track import plane, track as k
from indy500.track.track_limits import LAP_LENGTH


SCANCODES = {"left": 0x4B, "right": 0x4D, "up": 0x48, "down": 0x50, "a": 0x1E, "d": 0x20,
             "w": 0x11, "n": 0x31, "x": 0x2D, "s": 0x1F, "b": 0x30, "space": 0x30,
             "c": 0x2E}
CONTROL = 0x04                              # the bit of Ctrl in the state of a key event of tkinter
CORNER_MIDDLE = 300                         # a lateral inside the asphalt
CAR_NAMES = ("red", "blue", "yellow")      # the value of 348Ah: the dashboard and the engine
RACE_LENGTHS = (10, 30, 60, 200)            # laps, as in the game


def edge_points(m):
    """Plane points of the two lateral limits and of the border of the grass, along a lap."""
    inner, outer, grass = [], [], []
    for along in range(0, LAP_LENGTH + 1, 100):
        along %= LAP_LENGTH
        place = plane_point(along)
        scratch = Memory(m.data)
        x, y = place(CORNER_MIDDLE)
        scratch[car_state.X], scratch[car_state.Y] = x & WORD, y & WORD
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
    straights = ((0, 9900, lambda lateral: (2 * (along - 4950), 6722 + lateral)),
                 (15840 - 1980, 1980,
                  lambda lateral: (14642 + lateral, 2 * (14850 - along))),
                 (29700 - 9900, 9900,
                  lambda lateral: (2 * (24750 - along), -6722 - lateral)),
                 (35640 - 1980, 1980,
                  lambda lateral: (-14642 - lateral, 2 * (along - 34650))))
    for first, size, place in straights:
        if first <= along < first + size:
            return place
    # Otherwise a quarter circle: its first along, centre and first angle (clockwise).
    for first, centre_x, centre_y, angle in ((9900, 9900, 1980, pi / 2),
                                             (15840, 9900, -1980, 0),
                                             (29700, -9900, -1980, -pi / 2),
                                             (35640, -9900, 1980, -pi)):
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


class TopView:
    """The stylised view from above of the car on the track, with the other cars, the panels and the keys of the game."""

    EXTRA_HELP = ""                 # what a program that adds keys says in the help line
    GAME = False                    # the help panel lists the keys of the full game too

    def window_size(self):
        """A window that is wide and tall enough for the map with the panels at the sides (and the list of the keys) without covering the track: most of the screen."""
        screen_width, screen_height = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        return (max(1200, min(int(screen_width * 0.9), 3200)), max(820, min(int(screen_height * 0.9), 2000)))

    def draw_help(self, replay=False, centred=False):
        """The list of the keys, if it is open (key H): at the right of the map, below the tyres, where it does not cover the car in the middle; over the picture when `centred`."""
        if self.help_open:
            width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
            if centred:
                self.box(width / 2, height / 2, "center", help_text(self.GAME, replay), "#ffd23f")
            else:
                self.box(width - 16, 290, "ne", help_text(self.GAME, replay), "#ffd23f")

    def extra_key(self, name):
        """A key that a program built on this one handles before the others; True if it did."""
        return False

    def paused(self):
        """True if the simulation must not step (a program that shows something else than the driving)."""
        return self.car.driving_paused

    def idle(self):
        """Called by the loop when no step was due."""

    def __init__(self, car, no_sound=False):
        self.car, self.scale = car, 0.35
        self.control = False                     # Ctrl is held with the key being handled
        self.keys, self.releases = {}, {}
        self.help_open = False
        self.root = tkinter.Tk()
        self.root.title("Rebuilt track")
        width, height = self.window_size()
        self.canvas = tkinter.Canvas(self.root, width=width, height=height, background="#2f6b2f",
                                     highlightthickness=0)
        self.root.geometry("+10+10")
        self.canvas.pack(fill="both", expand=True)
        self.root.bind("<KeyPress>", self.press)
        self.root.bind("<KeyRelease>", self.release)
        self.root.bind("<FocusOut>", lambda event: self.keys.clear())
        self.audio = audio.AudioOutput(car)
        if self.audio.available and not no_sound:
            car.driver = AdlibDriver()
            car.reset()                         # starts the car sounds
            self.audio.start()
        self.root.protocol("WM_DELETE_WINDOW", self.quit)
        self.edges = edge_points(car.m)
        self.draw_world()
        self.next_step = time.monotonic()

    def sound_changed(self):
        """The option of the sound changed (the game view also marks it in the Setup menu)."""

    def quit(self):
        self.audio.stop()
        self.root.destroy()

    def press(self, event):
        name = event.keysym.lower()
        if name in self.releases:               # automatic repetition, not a real release
            self.root.after_cancel(self.releases.pop(name))
        if name in self.keys:                   # still held, even if a panel has opened
            return
        self.control = bool(event.state & CONTROL)
        if self.extra_key(name):
            return
        if name == "s" and self.control:  # Ctrl+S: the sound on, low (no engine), off, as in the game
            self.keys.clear()
            self.car.sound_key()
            self.sound_changed()
            self.draw()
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
        elif name == "m":
            self.audio.muted = not self.audio.muted    # the program's own switch, music included (Ctrl+S is the game's)
            self.car.say("sound off" if self.audio.muted else "sound on", 2)
            self.draw()
        elif name == "p":                       # the pause of the game (3811)
            self.keys.clear()
            self.car.pause()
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
        elif name in ("r", "o", "t", "q", "e"):
            if name in ("t", "q", "e"):
                self.car.session = {"t": s.PRACTICE, "q": s.QUALIFYING}.get(name, s.RACE)
            self.keys.clear()
            self.car.reset(on_straight=name == "o")
        elif name == "h":                        # (F1 is the lap information of the status bar, as in the game)
            self.help_open = not self.help_open
            self.draw()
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
        scratch[car_state.X], scratch[car_state.Y] = x & WORD, y & WORD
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
        found, record = [], m[g.PLAYER + cars.NEXT]
        while record != g.PLAYER and len(found) <= g.OTHER_COUNT:
            if m[record + cars.LATERAL] != GONE:
                plane.track_to_plane(scratch, m[record + cars.ALONG], m[record + cars.LATERAL])
                found.append((signed(scratch[plane.X]), signed(scratch[plane.Y]),
                              scratch[plane.DIRECTION], m[record + cars.BEHAVIOUR], m[record + cars.COLOURS]))
            record = m[record + cars.NEXT]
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
            c_turn, s_turn = (v / 0x4000 for v in cos_sin(turn & WORD))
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

    def draw(self):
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
        text = self.car.error or ("PAUSED" if self.car.driving_paused else
                                  self.car.message if self.car.steps < self.car.message_until else "")
        canvas.create_text(width / 2, 40, text=text, fill="yellow",
                           font=("sans", 16, "bold"), tags="panel")
        canvas.create_text(width / 2, height - 6, anchor="s", justify="center", fill="white", font=("sans", 9), tags="panel",
                           text=FOOTER.format(extra=self.EXTRA_HELP))
        self.draw_help()

    def tick(self):
        now = time.monotonic()
        if now - self.next_step > 1:            # fell far behind: do not try to catch up
            self.next_step = now
        stepped = False
        while now >= self.next_step:
            if not self.paused():
                self.car.step(set(self.keys.values()))
            self.next_step += 1 / STEPS_PER_SECOND
            stepped = True
        self.audio.pump(now)
        if stepped:
            self.draw()
        else:
            self.idle()
        self.root.after(5, self.tick)

    def run(self):
        self.root.after(50, self.tick)
        self.root.mainloop()


def main():
    arguments = [a for a in sys.argv[1:] if a != "--no-sound"]
    if len(arguments) > 1:
        sys.exit(__doc__)
    TopView(Car(starting_state(arguments[0] if arguments else "DEFSET.1")), no_sound="--no-sound" in sys.argv).run()



if __name__ == "__main__":
    main()
