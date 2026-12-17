"""The screens of the menus for the game program: the credits, then the main menu and its submenus, drawn by the rebuilt engine (`menus/`) on a video model.

`MenuScreen` is a small state machine: `step` advances the credits with the clock, `key` handles a key of the window and returns what the program must do
(`None` to stay in the menus, else a tuple: `("start", session, laps)`, `("resume",)`, `("replay",)`, `("car", model)`, `("sound", mode)` or `("quit",)`).
The copy-protection question of the original is not rebuilt: the credits go straight to the main menu (docs/menu.md). The items of the File menu do nothing yet.
"""
import time

import numpy as np

from indy500.core import archive, bitmap, gamefiles, messages
from indy500.core.memory import Memory
from indy500.drivers import gfx, palette
from indy500.drivers.text import Text
from indy500.engine.boot import data_image
from indy500.hardware.ega import Ega
from indy500.menus import menu as engine, opening, screens
from indy500.drivers.adlib import AdlibDriver
from indy500.race import settings as s
from indy500.render3d import status_bar
from indy500.sound import layer as sound
from indy500.core.fixed_math import WORD

WIDTH, HEIGHT = 320, 200
TICKS_PER_SECOND = 60
SCAN_CODES = {"escape": engine.ESCAPE, "return": engine.ENTER, "kp_enter": engine.ENTER, "space": engine.SPACE, "down": engine.DOWN, "tab": engine.TAB,
              "iso_left_tab": engine.TAB, "backspace": engine.BACKSPACE, "up": engine.UP}
RACE_LAPS = (10, 30, 60, 200)               # the four items of the Race menu
TEAM_MODELS = (1, 0, 2)                     # the car (0 red, 1 blue, 2 yellow) of each item of Teams: blue, red, yellow (as the user says the game has them)
RESUME, REPLAY, PRACTICE, QUALIFY, RACE, TEAMS, FILE, SETUP, QUIT = range(9)
KEY_LOOP_STAGES = ("main", "race", "teams", "file", "setup")   # the menus that wait in the key loop B4CB (it prints the messages, it takes Ctrl+S)
AVAILABLE = 7                               # the attribute of an item that can be chosen (8 is dim)


class MenuScreen:
    def __init__(self):
        self.ega, self.code = Ega(), palette.segment()
        self.m = Memory(data_image())
        self.menu = engine.Menu(self.m, self.ega, self.code)
        self.palettes = [colours for _, _, colours in palette.load()]
        self.dac = self.palettes[0]                         # the credits use palette 0 of the driver (pale background), the menus palette 1 (black)
        self.indy1 = gamefiles.read("INDY.1")
        self.stage = "credits"
        self.driver = self.layer = None                      # the music, if the program has sound
        self.sound, self.detail = 0, 0                      # as the Setup menu shows them: sound on, graphics detail automatic
        self.index = np.zeros((HEIGHT, WIDTH), dtype=np.uint8)
        self.changed = True
        self.started = time.monotonic()
        opening.start(self.m, self.ega, self.indy1)
        gfx.load_emblem(self.ega, bitmap.decode(archive.item(gamefiles.read("INDY.2"), gfx.EMBLEM_ITEM)))

    def start_music(self):
        """The title music (INDY.1 item 0) on a driver of its own: the sound layer at its state after the start of the game (C4DD with the counter at 1:
        flags 0, waiting 1), seen in the running game from the first credit to the demo. It goes through `driver` and `layer`, as the car does."""
        self.driver = AdlibDriver()
        m = self.m
        m[sound.MUSIC_SEGMENT] = 0x4000
        m.data[sound.FLAGS], m.data[sound.WAITING] = 0, 1
        self.layer = sound.SoundLayer(m, self.driver, archive.item(self.indy1, 0))
        self.layer.start_music()

    def stop_music(self):
        """C4FD, which the game calls at a key (and the end of the title): the music stops once."""
        if self.layer is not None and self.m[sound.DISPATCH] == sound.MUSIC_TICK:
            self.layer.count_down_music()

    def enable_driving(self):
        """C0D7: a session has started: Resume Driving and Instant Replay can be chosen (their attributes at `323E` go from 8, dim, to 7)."""
        self.m.data[screens.MAIN["attributes"] + RESUME] = AVAILABLE
        self.m.data[screens.MAIN["attributes"] + REPLAY] = AVAILABLE

    def has_session(self):
        """Whether a session has started (bit 0 of `3226` clear: C0D7 clears it when one starts; here, whether driving can be resumed)."""
        return self.m.data[screens.MAIN["attributes"] + RESUME] == AVAILABLE

    def enable_replay(self):
        """0BCFF: a replay was loaded: Instant Replay can be chosen if the game has a session (bit 0 of `3226`: here, if driving can be resumed)."""
        attributes = screens.MAIN["attributes"]
        if self.has_session():
            self.m.data[attributes + REPLAY] = AVAILABLE

    def open_main(self, selected=PRACTICE, silence=True):
        """Draw the main menu on a black screen; the title music stops (the menus are silent)."""
        if silence:
            self.stop_music()
        self.stage = "main"
        self.paint_background()
        self.show(screens.MAIN, selected)

    def paint_background(self):
        """The menus stand on a black screen (seen in the running game): the page cleared, the palette with the black background."""
        for plane in self.ega.planes:
            plane[:gfx.HIDDEN_PAGE] = bytes(gfx.HIDDEN_PAGE)
        self.dac = self.palettes[1]

    def show(self, description, selected=0):
        self.menu.show(selected=selected, **description)
        self.menu.draw_frame()
        self.menu.draw_items()
        self.changed = True

    def post(self, event):
        """4F52 in the menus: the message of an event, printed by the key loop."""
        messages.post(self.m, event)

    def sound_key(self, option):
        """B529-B577 after Ctrl+S, whose C368 changed the option of the sound to `option` (the program's car keeps it): its message, and in the
        Setup menu the mark and the selection on it."""
        self.post(sound.SOUND_EVENTS[option])
        if screens.sound_key(self.m, option):
            self.sound = option
            self.menu.draw_items()
            self.changed = True

    def show_messages(self):
        """B4CB: each turn of the key loop of a menu prints the message of an event (4F84) at row 1, column 3, over the black screen."""
        self.m[messages.TICKS] = int((time.monotonic() - self.started) * TICKS_PER_SECOND) & WORD
        address = status_bar.message_text(self.m)
        if address is not None:
            Text(self.ega, self.m, self.code).run(address)
            self.changed = True

    def step(self):
        """The credits follow the clock (60 ticks a second); when the script is over, the demo. The menus print the messages of the events."""
        if self.stage in KEY_LOOP_STAGES:
            return self.show_messages()
        if self.stage != "credits":
            return
        self.m[opening.TICKS] = int((time.monotonic() - self.started) * TICKS_PER_SECOND) & WORD
        before = self.m[opening.POINTER]
        over = opening.step(self.m, self.ega, self.code)
        self.changed |= self.m[opening.POINTER] != before
        if over:
            self.stage = "demo"                                  # the credits are over: the demo, with the music still playing, until Escape

    def key(self, name):
        """A key of the window. Return None, or what the program has to do (see the module's docstring)."""
        if self.stage == "demo":
            if name == "escape":                                 # "PRESS ESCAPE TO DRIVE": the music stops and the menus come
                self.open_main()
            return None
        if self.stage == "credits":
            if name in SCAN_CODES:                              # any key ends the script: its last screen, then the menu
                self.stop_music()
                self.m[opening.TICKS] = 0
                opening.step(self.m, self.ega, self.code, key_pressed=True)
                self.open_main()
            return None
        if self.stage == "team_ready":
            if name in ("return", "kp_enter"):
                self.open_main(self.parent)
                return ("car", self.team)
            return None
        if self.stage == "message":
            if name in ("return", "kp_enter"):
                after, self.after = self.after, None
                if after == "resume":
                    return ("resume",)
                if after == "replay":                              # a replay was loaded: back to the main menu on Instant Replay
                    return self.open_main(REPLAY)
                self.open_main(FILE if after is None else after)
            return None
        if self.stage == "quit":
            if name == "y":
                return ("quit",)
            if name in ("n", "escape"):
                self.open_main(QUIT)
            return None
        code = SCAN_CODES.get(name)
        if code is None:
            return None
        outcome = self.menu.key(code, shift=name == "iso_left_tab")
        self.changed = True
        if outcome is None:
            return None
        if self.stage == "setup" and outcome == "choose":
            return self.choose_setup()
        if outcome == "cancel":
            if self.stage == "main":
                return None                                      # Esc in the main menu stays there
            self.open_main(self.parent)
            return None
        return self.choose()

    def choose(self):
        """Enter on an item of the menu on the screen."""
        item = self.m[engine.SELECTED]
        if self.stage == "main":
            self.parent = item
            if item == RESUME:
                return ("resume",)
            if item == REPLAY:
                return ("replay",)
            if item == PRACTICE:
                return ("start", s.PRACTICE, 10)
            if item == QUALIFY:
                return ("start", s.QUALIFYING, 10)
            if item == RACE:
                self.stage = "race"
                self.show(screens.RACE)
            elif item == TEAMS:
                self.stage = "teams"
                self.show(screens.TEAMS)
            elif item == FILE:
                self.stage = "file"
                self.show(screens.FILE)
            elif item == SETUP:
                self.stage = "setup"
                screens.setup(self.menu, self.sound, self.detail)
                self.menu.draw_frame()
                self.menu.draw_items()
            elif item == QUIT:
                self.stage = "quit"
                screens.quit_question(self.menu)
            return None
        if self.stage == "race":
            return ("start", s.RACE, RACE_LAPS[item])
        if self.stage == "teams":
            self.stage, self.team = "team_ready", TEAM_MODELS[item]       # the game says that the new team has its default settings
            screens.message_box(self.menu, screens.TEAM_READY)
            return None
        if self.stage == "file" and item < 6:                       # 0BAE6 and 0BB93: the three settings files, to load and to save
            return ("load" if item < 3 else "save", item % 3 + 1)
        if self.stage == "file":                                   # 0BBEA and 0BD1F: the instant replay
            return ("load_replay",) if item == 6 else ("save_replay",)
        return None

    def say(self, text, after=None):
        """A message box of the File menu (0C0ED); Enter closes it and goes back to the main menu (on File, or on the item `after` when it is a
        number), to the car when `after` is 'resume', or to the main menu on Instant Replay when it is 'replay'."""
        self.stage, self.after = "message", after
        screens.message_box(self.menu, text)
        self.changed = True

    def choose_setup(self):
        """B97E-B99C: the first three items are the sound (on, engine only, off: C32D), the next four the detail of the graphics (automatic,
        low, medium, high: 102A; it has no effect here). One choice closes the menu: the main menu comes back on Setup (`3202` = 7)."""
        item = self.m[engine.SELECTED]
        if item < 3:
            self.sound = item
        else:
            self.detail = item - 3
        self.open_main(SETUP)
        return ("sound", self.sound) if item < 3 else None

    def ppm(self):
        """The screen as a PPM image: pixel p has the colour p of the palette if p < 8, else p + 8 (the attribute registers of the title)."""
        rows = np.arange(HEIGHT)[:, None] * 40 + np.arange(WIDTH // 8)[None, :]
        self.index = np.zeros((HEIGHT, WIDTH), dtype=np.uint8)
        for number, plane in enumerate(self.ega.planes):
            bytes_ = np.frombuffer(bytes(plane[:HEIGHT * 40]), dtype=np.uint8)[rows]
            self.index |= (np.unpackbits(bytes_, axis=1) << number).astype(np.uint8)
        table = np.array([self.dac[p if p < 8 else p + 8] for p in range(16)], dtype=np.uint8)
        return b"P6 %d %d 255\n" % (WIDTH, HEIGHT) + table[self.index].tobytes()
