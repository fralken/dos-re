"""The game's own layer over the sound driver (code C2E7-C640 of the executable).

The timer interrupt calls `timer` (C3A3), which runs whatever the dispatch word A822 names: nothing
(C2E6), the sequencer of the music (C3B4) or the sound of the cars (C3B9). The game changes that
with the routines below as it moves between the menus (music) and the track (car sounds). The
sound variables are in the data segment of the game, so this works on the same `Memory` as
the rest of the rebuild (sim/Memory); the calls to the driver go to `driver`, an
object with the methods of indy500.drivers.adlib.AdlibDriver (start_music needs the music data:
`music`).

The options of the sound (C32D-C3A2: Ctrl+S and the Setup menu) post the messages of the events (4F52, core/messages.py).
Not rebuilt: the loader of the drivers (C1ED) and the release of the memory (C310).
"""
from indy500.core import messages
from indy500.core.memory import Memory
from indy500.field import behaviour
from indy500.core.fixed_math import MAX_SIGNED, SIGN, WORD, signed

MUSIC_SEGMENT, DISPATCH = 0xA820, 0xA822
POSITION = (0xA864, 0xA866, 0xA868)           # three word values the frequencies come from
SPEED = (0xA86A, 0xA86C, 0xA86E, 0xA870, 0xA872, 0xA874)   # their steps, and others the game sets
WANDER_COUNT, WANDER, WANDER_BASE = 0xA881, 0xA878, 0xA876
ENGINE_LEVEL, CAR_LEVELS = 0xA87D, (0xA87C, 0xA87E)   # bytes: the engine (the bass) and the two cars near (car_sound: SLOT_LEVEL + slot)
SQUEAL_LEVEL, SQUEAL_STEP = 0xA87F, 0xA880          # bytes: the fourth voice (the tyres; the far car in the replay) and the step added at each tick
CRASH, EFFECT_7, EFFECT_8, EFFECT_9 = 0xA882, 0xA885, 0xA883, 0xA884
FLAGS, WAITING, COUNTDOWN = 0xA886, 0xA887, 0xA888   # bit 0 the engine muted (SOUND LOW), 1 the sound off, 2 music running, 3 music wanted
ENGINE_MUTED, SOUND_OFF = 0x01, 0x02
SOUND_ON_EVENT, SOUND_OFF_EVENT, SOUND_LOW_EVENT = 0x0C, 0x10, 0x14
ON, LOW, OFF = 0, 1, 2                              # the options of the sound, as the Setup menu numbers them (C360)
SOUND_EVENTS = {ON: SOUND_ON_EVENT, LOW: SOUND_LOW_EVENT, OFF: SOUND_OFF_EVENT}   # the message that C368 posts when it reaches each
IDLE, MUSIC_TICK, CAR_SOUND = 0xC2E6, 0xC3B4, 0xC3B9
DEFAULT_POSITION, DEFAULT_WANDER_BASE = 0x800, 0x2000
SLOT = 0xA87A                                       # the slot of the car being worked out (car_sound.ACTIVE, replay_sound.SLOT)
CLEARED_WORDS = (SLOT, *SPEED, WANDER)
CLEARED_BYTES = (ENGINE_LEVEL, SQUEAL_LEVEL, SQUEAL_STEP, *CAR_LEVELS, CRASH, EFFECT_9, EFFECT_8, EFFECT_7)
STOP_ENGINE_LIMITS = (7168, 9216)


class NoDriver:
    """The driver of a program without sound: the layer keeps its variables, nothing is played."""
    def __getattr__(self, name):
        return lambda *arguments: None


class SoundLayer:
    def __init__(self, m, driver, music=b""):
        self.m, self.driver, self.music = m, driver, music

    def byte(self, address):
        return self.m.data[address]

    def set_byte(self, address, value):
        self.m.data[address] = value & 0xFF

    # --- the timer interrupt ---------------------------------------------------------------
    def timer(self):                             # C3A3
        target = self.m[DISPATCH]
        if target == MUSIC_TICK:
            self.driver.tick()
        elif target == CAR_SOUND:
            self.car_sound()

    def car_sound(self):                         # C3B9: smooth the variables, tell the driver
        m = self.m
        for position, step in zip(POSITION, SPEED):
            m[position] = m[position] + m[step]
        total = self.byte(SQUEAL_STEP) + self.byte(SQUEAL_LEVEL)
        result = total & 0xFF
        if result & 0x80:                        # negative: saturate by the overflow
            overflow = signed(self.byte(SQUEAL_STEP), 8) + signed(self.byte(SQUEAL_LEVEL), 8) > 127
            result = 127 if overflow else 0
        self.set_byte(SQUEAL_LEVEL, result)
        self.set_byte(WANDER_COUNT, self.byte(WANDER_COUNT) - 1)
        if self.byte(WANDER_COUNT) == 0:
            self.set_byte(WANDER_COUNT, 30)
            wander = signed(behaviour.random(m) & 0xFF, 8) + signed(m[WANDER])
            m[WANDER] = min(max(wander, -1024), 1024)
        values = []
        for address in POSITION:
            value = m[address]
            if value & SIGN:
                value = MAX_SIGNED
            values.append(max(value, 2048))
        bass = 0 if self.byte(FLAGS) & 1 else self.byte(ENGINE_LEVEL)
        top = min(max(signed(m[WANDER] + m[WANDER_BASE]), 7168), 9216)
        self.driver.update(values[0], values[1], values[2], top & WORD, bass,
                           self.byte(CAR_LEVELS[0]), self.byte(CAR_LEVELS[1]), self.byte(SQUEAL_LEVEL))
        for address, effect in ((CRASH, "crash"), (EFFECT_9, "effect 9"),
                                (EFFECT_8, "effect 8"), (EFFECT_7, "effect 7")):
            strength, self.m.data[address] = self.byte(address), 0
            if strength:
                self.driver.start_effect(effect, strength)

    # --- changing what the timer runs ----------------------------------------------------------
    def silence_variables(self):                 # C560-C5A4 and C5BC-C600
        m = self.m
        for address in POSITION:
            m[address] = DEFAULT_POSITION
        m[WANDER_BASE] = DEFAULT_WANDER_BASE
        for address in CLEARED_WORDS:
            m[address] = 0
        for address in CLEARED_BYTES:
            self.set_byte(address, 0)

    def start_music(self):                       # C4DD
        m = self.m
        self.set_byte(COUNTDOWN, 1)
        self.set_byte(WAITING, self.byte(WAITING) - 1)
        if self.byte(WAITING) == 0:
            self.driver.start_music(self.music, m[MUSIC_SEGMENT])
            m[DISPATCH] = MUSIC_TICK
            self.set_byte(FLAGS, self.byte(FLAGS) | 4)

    def count_down_music(self):                  # C4FD
        m = self.m
        if m[DISPATCH] != IDLE and self.byte(WAITING) == 0:
            m[DISPATCH] = IDLE
            self.driver.stop()
        carry = self.byte(COUNTDOWN) & 1
        self.set_byte(COUNTDOWN, self.byte(COUNTDOWN) >> 1)
        self.set_byte(WAITING, self.byte(WAITING) + carry)

    def stop_music(self):                        # C52A
        m = self.m
        if self.byte(WAITING) == 0:
            m[DISPATCH] = IDLE
            self.driver.stop()
        self.set_byte(WAITING, self.byte(WAITING) + 1)

    def start_car_sounds(self):                  # C540
        m = self.m
        if self.byte(FLAGS) & 8:
            return self.start_music()
        self.set_byte(WAITING, self.byte(WAITING) - 1)
        if self.byte(WAITING):
            return
        if self.byte(FLAGS) & 4:
            self.driver.reset()
            self.set_byte(FLAGS, self.byte(FLAGS) & 0xFB)
        self.silence_variables()
        self.driver.start_engine()
        m[DISPATCH] = CAR_SOUND

    def stop_car_sounds(self):                   # C5B2
        m = self.m
        if self.byte(FLAGS) & 8:
            return self.stop_music()
        self.silence_variables()
        if self.byte(WAITING) == 0:
            m[DISPATCH] = IDLE
            self.driver.stop()
        self.set_byte(WAITING, self.byte(WAITING) + 1)

    def sound_option(self):                      # C360
        """The option in force: ON, LOW (the engine muted) or OFF."""
        return self.byte(FLAGS) & (ENGINE_MUTED | SOUND_OFF)

    def sound_key(self):                         # C368-C3A2: Ctrl+S
        """The next option: on, low, off, on again, with the message of each; off stops the cars' sounds, on starts them again."""
        flags = self.byte(FLAGS)
        if flags & ENGINE_MUTED:
            self.set_byte(FLAGS, flags & ~ENGINE_MUTED | SOUND_OFF)
            messages.post(self.m, SOUND_OFF_EVENT)
            return self.stop_car_sounds()
        if flags & SOUND_OFF:
            self.set_byte(FLAGS, flags & ~SOUND_OFF)
            messages.post(self.m, SOUND_ON_EVENT)
            return self.start_car_sounds()
        self.set_byte(FLAGS, flags | ENGINE_MUTED)
        messages.post(self.m, SOUND_LOW_EVENT)

    def set_sound_option(self, option):          # C32D-C35F: the item of the Setup menu
        """Press Ctrl+S until the option is the one asked: ON (0), LOW (1) or OFF (anything else)."""
        if option == ON:
            if self.byte(FLAGS) & ENGINE_MUTED:
                self.sound_key()
            if self.byte(FLAGS) & SOUND_OFF:
                self.sound_key()
        elif option == LOW:
            while not self.byte(FLAGS) & ENGINE_MUTED:
                self.sound_key()
        else:
            while not self.byte(FLAGS) & SOUND_OFF:
                self.sound_key()

    def switch_to_music(self):                   # C4AF
        if self.m[MUSIC_SEGMENT]:
            self.stop_car_sounds()
            self.set_byte(FLAGS, self.byte(FLAGS) | 8)
            self.start_music()

    def stop_car_sounds_if_no_music(self):       # C4C2
        if not self.m[MUSIC_SEGMENT]:
            self.stop_car_sounds()

    def leave_music(self):                       # C4CD
        if self.m[MUSIC_SEGMENT]:
            self.stop_music()
            self.set_byte(FLAGS, self.byte(FLAGS) & 0xF7)
