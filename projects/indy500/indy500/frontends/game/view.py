"""The full game: the car on the track seen from above, from the cockpit (the 3D scene of the game) and in the Instant Replay.

Usage: python3 -m indy500.frontends.game [SETTINGS_FILE] [--no-sound] [--no-menu] [--won] [--zoom]      (--zoom: the graphic screen as large as the window allows, not 3 times the 320x200 screen)
        (DEFSET.1 to 3 or SETTING.1 to 3)

Only the rebuilt logic runs: no emulator and no original code. The tables are read from the
user's own copy of the unpacked executable, and the setup of the car from a settings file of
the game (DEFSET.1 by default), both in work/indy500/run (see CLAUDE.md), so nothing from the
game is stored here. The simulation advances 15 times a second, as the original does (see
docs/README.md).

Keys:  H shows the list of all the keys over the window. Arrows or A/D steer, Up/W/N throttle, Space/B/S brake, Down/X reverse (pedals at
       rest), C hold speed, T practice from the pit, Q qualifying, R start the session
       again, O practice standing on the main straight, P pause, Ctrl+S the sound (on, low, off), G damage on/off, PageUp/PageDown
       zoom, V toggles the view from the cockpit (the scene of the game, 320x200: where the game starts with the menus) and the view from above (where --no-menu starts), K the car (red, blue or
       yellow: its dashboard and its engine), Esc the menus (the credits and the main menu, as in the game; --no-menu starts driving at once; --won pretends that the player has won, two seconds into every session, to see the ceremony: Esc).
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
import random
import sys
import time
import tkinter

from indy500.core import gamefiles, messages
from indy500.core.memory import Memory
from indy500.engine.demo import Demo
from indy500.replay import demo as replay_demo
from indy500.replay import file as replay_file
from indy500.engine.game import STEPS_PER_SECOND, TAPE_SEGMENT, starting_state
from indy500.frontends.game.cockpit import Cockpit
from indy500.frontends.game.menu_screen import KEY_LOOP_STAGES, MenuScreen
from indy500.sound import layer as sound
from indy500.menus import screens
from indy500.race import settings as s
from indy500.gameplay import recording
from indy500.frontends.platform import audio
from indy500.frontends.topview.car import Car
from indy500.frontends.topview.help import FOOTER
from indy500.frontends.topview.view import TopView
from indy500.replay import play as replay_play

# variables of the data segment used here
TAPE_POINTER = 0x2C20
VIEW = 0x2F4F

CEREMONY_FLAG = 0x986F               # bit 2: the player won (3667); the ceremony sets it to 3 (BF41)


ZOOM = 3                                    # the size of the graphic screen: the 320x200 screen times this; `--zoom` makes it as large as the window allows (up to MAX_ZOOM)
MAX_ZOOM = 8                                # the largest size that `--zoom` takes


class GameView(TopView):
    """The full game: the view from above with the view from the cockpit (the 3D scene of the game, key V) and the Instant Replay (key I)."""

    EXTRA_HELP = " · V cockpit · I replay"
    GAME = True
    VIEW_NAMES = ("IN CAR", "BEHIND", "TRACK", "TV", "SKY", "LEADER")
    REPLAY_KEYS = {"space": "space", "down": "down", "up": "up", "tab": "tab", "iso_left_tab": "tab", "backspace": "backspace", "p": "p",
                   "left": "left", "right": "right", "comma": "comma", "period": "period", "escape": "escape", "i": "escape"}

    def __init__(self, car, no_sound=False, menus=False):
        super().__init__(car, no_sound)
        self.menus = MenuScreen() if menus else None        # the credits and the menus; Esc while driving comes back to them
        self.in_menu = menus
        self.demo = None                                      # the demo of the opening, made when the credits are over
        self.pretend_win = False                              # --won
        self.menus_music = False                              # the title music is playing (the winner's, until the ceremony ends)
        self.ceremony_shown = None                            # the screen of the ceremony that is on the canvas
        self.ceremony = None                                  # the screen (0 to 2) of the victory ceremony that is shown
        if menus and self.audio.available and not no_sound:
            del car.driver.writes[:]                         # the car keeps quiet until its first session: the credits have the music
            self.menus.start_music()
            self.audio.source = self.menus
        self.cockpit, self.view_cockpit = None, bool(menus)   # the full game starts in the view of the car; V goes to the view from above (--no-menu starts there)
        self.tape = None
        self.tape_keys, self.tape_down = set(), set()
        self.wipe = None
        self.timer_last, self.timer_owed = time.monotonic(), 0.0
        self.zoom = ZOOM
        self.fit_window = False                               # --zoom: the size of the pictures follows the window
        self.silenced_layer = None
        self.canvas.bind("<Configure>", self.resized)

    def resized(self, event):
        """The window appeared or changed size: the pictures go back to its middle (the menu is drawn only when it changes, the first
        time often before the window has its size); with --zoom they are made again as large as the window allows."""
        if self.fit_window:
            zoom = max(1, min(event.width // 320, event.height // 200, MAX_ZOOM))
            if zoom != self.zoom:
                self.zoom = zoom
                self.cockpit_images, self.cockpit_state = {}, None
                if self.menus is not None:
                    self.menus.changed = True
                if self.cockpit is not None and self.canvas.find_withtag("cockpit"):
                    self.show_palette()
        for tag in ("menu", "cockpit"):
            self.canvas.coords(tag, event.width / 2, event.height / 2)

    def fitting_zoom(self):
        """`--zoom`: the graphic screen as large as the window allows (whole multiples only: the picture is made by `PhotoImage.zoom`)."""
        width, height = self.window_size()
        return max(1, min(width // 320, height // 200, MAX_ZOOM))

    def extra_key(self, name):
        """V the view from the cockpit, I the replay, and while the replay runs its own keys."""

        if self.ceremony is not None:
            self.ceremony_key()
            return True
        if self.in_menu:
            if name == "s" and self.control and self.menus.stage in KEY_LOOP_STAGES:   # B51E: Ctrl+S in the menus too
                self.car.sound_key()
                self.sound_changed()
                self.menus.sound_key(self.car.sound_option)
                self.draw()
                return True
            self.menu_key(name)
            return True
        if self.tape is not None and self.replay_key(name):
            return True
        if (self.menus is not None and name == "escape" and self.tape is None and self.car.setup.panel is None
                and not self.car.result):
            self.keys.clear()
            self.in_menu = True
            if self.car.layer is not None and self.audio.source is None:
                self.car.layer.stop_car_sounds()                  # B66B..: the engine stops at once (C5B2), it does not fade out
                self.silenced_layer = self.car.layer
            self.menus.enable_driving()
            self.menus.open_main(1, silence=not self.car.m.data[CEREMONY_FLAG] & 4)   # B265: on Instant Replay; the winner's music goes on to the ceremony
            if self.car.m.data[CEREMONY_FLAG] & 4:                # the player won the race: the ceremony comes before the menu (B22F, BECD)
                self.start_ceremony()
            self.draw()
            return True
        if name == "i":
            self.toggle_replay()
            return True
        if name == "v":
            self.view_cockpit = not self.view_cockpit
            self.canvas.itemconfigure("world", state="hidden" if self.view_cockpit else "normal")
            self.canvas.delete("cockpit")
            self.draw()
            return True
        return False

    def paused(self):
        return self.tape is not None or self.in_menu or self.ceremony is not None or self.car.driving_paused

    def start_ceremony(self):
        """BECD: the title music, then three screens of pictures with the bar of the standings, each until a key."""
        self.ceremony, self.ceremony_shown = 0, None
        self.start_winner_music()                              # (C4C2 starts it only if it is not playing)
        self.canvas.itemconfigure("world", state="hidden")
        self.canvas.delete("cockpit", "car", "panel", "menu")

    def ceremony_key(self):
        """BF52: a key shows the next screen; after the third the flag is set to 3 (BF41), the music stops (C4CD) and the main menu comes with Instant Replay selected (B239)."""
        self.ceremony += 1
        if self.ceremony < 3:
            return self.draw()
        self.ceremony = None
        self.car.m.data[CEREMONY_FLAG] = 3
        self.menus.stop_music()
        self.menus_music = False
        self.menus.open_main(1)
        self.draw()

    def draw_ceremony(self):
        """The screen is drawn once (the pictures take long to paint, and the music goes on meanwhile): a later call only moves the colours."""
        if self.cockpit is None:
            self.cockpit = Cockpit()
        if self.ceremony_shown == self.ceremony:
            return self.show_palette()
        self.cockpit.render_ceremony(self.car.m, self.ceremony)
        self.ceremony_shown = self.ceremony
        self.show_cockpit()

    def menu_key(self, name):
        """A key in the menus: what the screen asks the program to do (start a session, choose the car, leave)."""
        action = self.menus.key(name)
        if action is None:
            return self.draw()
        if action[0] == "quit":
            return self.quit()
        if action[0] == "sound":                           # C32D: the option of the sound, with the message of the last step (each C368 posts one)
            before = self.car.sound_option
            self.car.set_sound_option(action[1])
            self.sound_changed()
            if self.car.sound_option != before:
                self.menus.post(sound.SOUND_EVENTS[self.car.sound_option])
            return self.draw()
        if action[0] == "car":                             # B8A8 then B316: with `3227` set the menu loop goes back to driving,
            session = self.menus.has_session()             # unless no session has started yet (bit 0 of `3226`): then the main menu stays
            self.car.choose(action[1])
            self.keys.clear()
            if not session:
                return self.draw()
            self.menus.enable_driving()
        if action[0] in ("load", "save"):
            return self.settings_file(action[0], action[1])
        if action[0] in ("load_replay", "save_replay"):
            return self.replay_file(action[0] == "load_replay")
        if action[0] == "start":
            self.car.session, self.car.laps = action[1], action[2]
            self.keys.clear()
            self.car.reset()
            self.menus.enable_driving()
        self.leave_menu()
        if action[0] == "replay":
            self.toggle_replay()

    def settings_file(self, kind, number):
        """The File menu: SETTING.n loaded into the car (and back to driving) or saved from it, with the messages of the game.
        After a load, whether it worked or not, B804 and B316 go back to driving, or before any session to the main menu with the
        item of the number of the file selected (`3202` keeps 0 to 2: Resume Driving, Instant Replay or Practice)."""
        name = f"SETTING.{number}"
        after_load = "resume" if self.menus.has_session() else number - 1
        try:
            if kind == "load":
                data = gamefiles.read(name)
                if len(data) < 2 * s.FILE_WORDS:
                    return self.menus.say(screens.READ_ERROR, after=after_load)
                self.car.load_settings(data[:2 * s.FILE_WORDS])
                self.car.setup.changed.clear()                  # what was changed by hand is in the new settings now
                self.keys.clear()
                self.menus.say(screens.SETTINGS_LOADED, after=after_load)
            else:
                gamefiles.RUN.joinpath(name).write_bytes(s.save_settings(self.car.m))
                self.menus.say(screens.SETTINGS_SAVED)
        except (OSError, gamefiles.GameFilesMissing):
            if kind == "load":
                self.menus.say(screens.OPEN_ERROR, after=after_load)
            else:
                self.menus.say(screens.WRITE_ERROR)
        self.draw()

    def replay_file(self, load):
        """The File menu: the instant replay of the car loaded from the file REPLAY or saved in it (0BBEA, 0BD1F), with the messages of the game."""
        car = self.car
        if car.replay is None:                                  # no step has made the recording yet
            car.replay = recording.new_buffer()
            car.m[TAPE_POINTER] = TAPE_SEGMENT
            recording.start(car.m, car.replay)
        try:
            if load:
                replay_file.load(car.m, car.replay, gamefiles.read("REPLAY"))
                self.menus.enable_replay()
                self.menus.say(screens.REPLAY_LOADED, after="replay")
            else:
                gamefiles.RUN.joinpath("REPLAY").write_bytes(replay_file.save(car.m, car.replay))
                self.menus.say(screens.REPLAY_SAVED)
        except ValueError:                                       # too short: the recording starts again
            replay_file.forget(car.m, car.replay)
            self.menus.say(screens.REPLAY_READ_ERROR)
        except (OSError, gamefiles.GameFilesMissing):
            self.menus.say(screens.REPLAY_OPEN_ERROR if load else screens.REPLAY_WRITE_ERROR)
        self.draw()

    def leave_menu(self):
        layer, self.silenced_layer = self.silenced_layer, None
        if layer is not None and layer is self.car.layer:
            layer.start_car_sounds()                              # B65E: driving again (a new session has a layer of its own)
        if self.audio.source is not None:
            self.audio.use_car()
        self.in_menu = False
        self.canvas.delete("menu")
        self.canvas.itemconfigure("world", state="hidden" if self.view_cockpit else "normal")
        self.draw()

    def draw_menu(self):
        """The credits or the menu on the screen: the picture of the video model, three times larger."""
        menus, canvas = self.menus, self.canvas
        menus.step()
        if menus.stage == "demo":
            return self.draw_demo()
        if not menus.changed and canvas.find_withtag("menu"):
            return
        menus.changed = False
        canvas.itemconfigure("world", state="hidden")
        canvas.delete("cockpit", "car", "panel", "menu")
        self.menu_image = tkinter.PhotoImage(data=menus.ppm()).zoom(self.zoom)
        canvas.create_image(canvas.winfo_width() / 2, canvas.winfo_height() / 2, image=self.menu_image, tags="menu")

    def draw_demo(self):
        """The demo of the opening: a race of computer cars shown with the cameras of the replay (`engine/demo.py`), a frame for each step of the game."""
        if self.cockpit is None:
            self.cockpit = Cockpit()
        if self.demo is None:
            self.demo = Demo(random.randrange(0x10000), prepare=replay_demo.start)
            self.canvas.itemconfigure("world", state="hidden")
            self.canvas.delete("menu")
        self.demo.step()
        replay_demo.frame(self.demo.m, self.demo.buffer, self.cockpit.stack)
        self.cockpit.render_replay(self.demo.m, None, demo=True)
        self.advance_timer()
        self.show_cockpit()

    def idle(self):
        if self.ceremony is not None:
            return self.show_palette()
        if self.in_menu and self.menus.stage == "demo" and self.demo is not None:
            self.advance_timer()
            return self.show_palette()                      # only the colours moved
        if self.in_menu:
            return self.draw_menu()
        if self.view_cockpit and self.cockpit is not None:
            self.advance_timer()
            self.show_palette()                          # only the colours moved

    def start_winner_music(self):
        """C4AF at the finish of a race won by the player: the title music starts at once (it goes on through the ceremony, C4C2 does not start it again)."""
        if self.menus is not None and not self.menus_music:
            self.menus.start_music()
            self.audio.take(self.menus)
            self.menus_music = True

    def draw(self):
        if self.pretend_win and self.car.steps == 2 * STEPS_PER_SECOND and not self.in_menu and self.car.m[s.SESSION] == s.RACE:
            self.car.m.data[CEREMONY_FLAG] |= 4                    # the test shortcut: the winner's flag and effect as at a win (3667)
            self.car.won = True
        if self.car.won:
            self.car.won = False
            self.start_winner_music()
        elif self.menus_music and self.ceremony is None and not self.in_menu and not self.car.m.data[CEREMONY_FLAG] & 4:
            self.menus.stop_music()                              # a new session cleared the winner's flag: the music ends
            self.menus_music = False
            self.audio.use_car()
        if self.ceremony is not None:
            return self.draw_ceremony()
        if self.in_menu:
            return self.draw_menu()
        if self.tape is not None:
            return self.draw_replay()
        if self.view_cockpit:
            return self.draw_cockpit()
        return super().draw()

    def toggle_replay(self):
        """I: the Instant Replay of the last seconds (the tape the car records); I again or Esc leaves it."""
        if self.tape is not None:
            self.leave_replay()
            self.draw()
            return
        buffer = self.car.replay
        if buffer is None or self.car.m[recording.FRAMES] < 3:
            self.car.say("nothing recorded yet", 2)
            return self.draw()
        m = Memory(bytearray(self.car.m.data))
        stack = Memory(bytearray((getattr(self.car.m, "stack", None) or self.cockpit_stack()).data))
        self.tape = (m, Memory(bytearray(buffer.data)), stack)
        self.wipe = None
        self.driving_sound = (self.car.driver, self.car.layer)
        if self.car.driver is not None:                          # the sound of the replay: the same sound layer on the memory of the tape
            self.car.driver, self.car.layer = audio.new_driver_and_layer(m, self.car.driver, self.car.sound_option)
        if m.data[replay_file.LOADED] == 1:                      # a replay of a file: its own kind of session (0B68B)
            m.data[replay_file.SESSION] = m.data[replay_file.FILE_SESSION]
        replay_play.start(m)
        self.keys.clear()
        self.view_cockpit = True
        self.canvas.itemconfigure("world", state="hidden")
        self.canvas.delete("cockpit")
        self.draw()

    def leave_replay(self):
        self.tape = None
        if self.car.m.data[replay_file.LOADED] == 1:             # 0BAC8: the replay of a file is over, the recording starts again
            replay_file.forget(self.car.m, self.car.replay)
        if getattr(self, "driving_sound", None) is not None:
            self.car.driver, self.car.layer = self.driving_sound
            self.driving_sound = None
            if self.car.layer is not None:
                self.car.driver, self.car.layer = audio.new_driver_and_layer(self.car.m, self.car.driver, self.car.sound_option)
            else:
                audio.new_driver_and_layer(self.car.m, sound.NoDriver(), self.car.sound_option)

    def cockpit_stack(self):
        if self.cockpit is None:
            self.cockpit = Cockpit()
        return self.cockpit.stack

    def replay_key(self, name):
        """The keys of the replay are the game's (A798, `replay_play.keys`): Space, Down, Tab the next view, Shift-Tab, Backspace, Up the previous,
        Right/full stop forward fast (a step when paused), Left/comma backward, P pause, Escape (or I) leave. They reach the next frame of the tape."""
        if name in ("h", "f1"):
            self.help_open = not self.help_open
            return True
        if name == "s" and self.control:                     # Ctrl-S: the sound (C368)
            self.tape_keys.add("s")
            self.tape_down.add("ctrl")
            return True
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
            layer = self.car.layer if self.car.driver is not None else sound.SoundLayer(m, sound.NoDriver())   # the layer on the tape's memory
            ctrl_s = "s" in self.tape_keys and "ctrl" in self.tape_down
            left = replay_play.step(m, buffer, stack, self.tape_keys, self.tape_down, layer)
            if ctrl_s:
                self.car.sound_option = layer.sound_option()     # it stays when the replay is left (the game has one memory)
                self.sound_changed()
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
        self.draw_help(replay=True, centred=True)
        self.canvas.create_text(12, 12, anchor="nw", fill="yellow", font=("sans", 14, "bold"), tags="panel",
                                text=f"REPLAY · VIEW: {self.VIEW_NAMES[m.data[VIEW]]}")
        self.canvas.create_text(self.canvas.winfo_width() / 2, self.canvas.winfo_height() - 6, anchor="s", fill="white",
                                font=("sans", 9), tags="panel",
                                text="Space/Tab view · Left/Right backwards/forward fast · P pause · H all keys · I or Esc leave")

    def advance_timer(self):
        """The timer of the game ticks 60 times a second: the colours of the tyres turn with the speed of the wheel."""
        now = time.monotonic()
        owed = self.timer_owed + (now - self.timer_last) * 60
        self.timer_last, ticks = now, int(owed)
        self.timer_owed = owed - ticks
        if self.cockpit is not None:
            self.cockpit.advance(self.car.m, min(ticks, 12))
            if self.tape is not None:                          # the copy of the replay counts the ticks too (its PAUSED blinks with them)
                m = self.tape[0]
                m[messages.TICKS] = m[messages.TICKS] + min(ticks, 12)

    def sound_changed(self):
        """Off also stops the music (C5B2 with bit 3 of A886): the program is muted; the mark of the Setup menu follows (C360)."""
        self.audio.muted = self.car.sound_option == sound.OFF
        if self.menus is not None:
            self.menus.sound = self.car.sound_option

    def draw_cockpit(self):
        """The view from the car: the scene of the game at 320x200, three times larger."""
        if self.cockpit is None:
            self.cockpit = Cockpit()
        self.advance_timer()
        self.cockpit.render(self.car.m, self.car.setup.item if self.car.setup.panel else 0)
        self.show_cockpit()
        self.draw_help(centred=True)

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
        shown = self.car.steps < self.car.message_until and not self.car.message_is_event    # the events are in the status bar
        text = self.car.error or (self.car.message if shown else "")
        canvas.create_text(width / 2, 24, text=text, fill="yellow", font=("sans", 16, "bold"), tags="panel")
        canvas.create_text(width / 2, height - 6, anchor="s", fill="white", font=("sans", 9), tags="panel",
                           text=FOOTER.format(extra=self.EXTRA_HELP))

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


def main():
    arguments = [a for a in sys.argv[1:] if a not in ("--no-sound", "--no-menu", "--won", "--zoom")]
    if len(arguments) > 1:
        sys.exit(__doc__)
    view = GameView(Car(starting_state(arguments[0] if arguments else "DEFSET.1")), no_sound="--no-sound" in sys.argv,
                    menus="--no-menu" not in sys.argv)
    view.pretend_win = "--won" in sys.argv
    if "--zoom" in sys.argv:
        view.zoom, view.fit_window = view.fitting_zoom(), True
    view.run()



if __name__ == "__main__":
    main()
