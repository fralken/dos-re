"""The car of the programs that show the game: a `Game` with the settings panel, the messages and results, and the sound."""


from indy500.core import car_state, messages
from indy500.core.car_state import ALONG_LAP, LATERAL
from indy500.core.fixed_math import signed
from indy500.engine.game import Game, STEPS_PER_SECOND
from indy500.field.cars import LAPS_LEFT, RACE_PLACE
from indy500.frontends.platform import audio
from indy500.gameplay import rules
from indy500.frontends.topview.setup import Setup, bar_position, boost_level
from indy500.physics import controls as c, engine as e
from indy500.race import laps as g, settings as s
from indy500.sound import layer as sound
from indy500.track.track_limits import LAP_LENGTH


MPH = 15 * 3600 / (128 * 6 * 5280)          # speed units to miles per hour
DAMAGE = ("rear left", "rear right", "front left", "front right", "engine", "no drive")
SESSION_NAMES = ("practice", "qualifying", "race")


SOUND_EVENTS = {sound.ON: sound.SOUND_ON_EVENT, sound.LOW: sound.SOUND_LOW_EVENT, sound.OFF: sound.SOUND_OFF_EVENT}


class NoDriver:
    """The driver of a program without sound: the layer keeps its variables, nothing is played."""
    def __getattr__(self, name):
        return lambda *arguments: None


def lap_time(m, text):
    """One of the game's time texts as m:ss.hh."""
    digits = m.data[text:text + 5].decode("ascii", "replace")
    return f"{digits[0]}:{digits[1:3]}.{digits[3:]}"


class Car(Game):
    """The game and what the program shows of it: the setup panel, the messages and results, the sound."""

    def __init__(self, image):
        self.setup = Setup()
        self.driver = self.layer = None            # the sound, once the program wants it
        self.message, self.message_until, self.result, self.flags = "", 0, None, 0
        self.message_is_event = False
        self.sound_option = sound.ON                 # Ctrl+S and the Setup menu: on, low (the engine muted), off; it stays from a session to the next
        self.driving_paused = False                  # P (3811): the steps wait
        self.won = False                           # the player's car won the race (the winner effect C4AF): the program starts the music
        super().__init__(image, s.PRACTICE, 10)

    def carry_settings(self, old, new):
        self.setup.carry(old, new)

    def session_started(self):
        self.setup.close_pit()
        if self.driver is not None:
            self.driver, self.layer = audio.new_driver_and_layer(self.m, self.driver, self.sound_option)
        else:
            audio.new_driver_and_layer(self.m, NoDriver(), self.sound_option)
        self.driving_paused = False
        self.flags = 0
        self.result = None
        self.message, self.message_until, self.message_is_event = "", 0, False

    def sound_layer(self):
        return self.layer or sound.SoundLayer(self.m, NoDriver())

    def sound_key(self):
        """Ctrl+S (C368): the next option of the sound, with its message."""
        layer = self.sound_layer()
        layer.sound_key()
        self.sound_option = layer.sound_option()
        self.say(messages.text(self.m, SOUND_EVENTS[self.sound_option]), event=True)

    def set_sound_option(self, option):
        """The item of the Setup menu (C32D): Ctrl+S until the option is the one asked."""
        layer = self.sound_layer()
        layer.set_sound_option(option)
        self.sound_option = layer.sound_option()

    def pause(self):
        """P (3811): the message PAUSED, the steps wait and the cars' sounds stop (C5B2); P again starts them (C540)."""
        self.driving_paused = messages.pause(self.m)
        layer = self.sound_layer()
        (layer.stop_car_sounds if self.driving_paused else layer.start_car_sounds)()

    def say(self, text, seconds=2, event=False):
        self.message, self.message_is_event = text, event
        self.message_until = self.steps + seconds * STEPS_PER_SECOND

    def step(self, keys):
        calls = super().step(keys)
        m = self.m
        if calls is None:
            if self.error and not self.error.endswith("press R"):
                self.error += ": press R"
            return
        for kind, number in calls:
            if (kind, number) in (g.LAP_INFO, g.STANDINGS):
                self.setup.function_key(m, number)            # 3B89: the game presses F1 or F2 itself
            if kind == "event":                                # 4F52: the message of the event (the cockpit shows it in the status bar)
                messages.post(m, number)
                self.say(messages.text(m, number), event=True)
            elif (kind, number) == rules.EFFECT_WINNER:
                self.won = True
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
            timing.append(f"laps left {m.data[g.PLAYER + LAPS_LEFT]:8d}")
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
