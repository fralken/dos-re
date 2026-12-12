"""The AdLib driver of the game, rebuilt: what it writes to the OPL2 chip.

The original driver (item 2 of INDY.1) keeps its tables and its variables inside its own code
segment, so the rebuild works on a copy of the same 3648 bytes, with the same addresses; the
rebuild is correct when after every call the writes to the ports 388h/389h and the whole block
match the original (indy500/tests/test_adlib.py). Entries rebuilt so far: reset, stop, start and stop of the engine sounds, update of
the engine sounds and the four one-shot effects. The sequencer of the music (tick, start) and
the entries 09h and 0Ch are not rebuilt yet.

`writes` collects (port, value) in order; the delay loops of the original are not needed.
"""
import struct

from indy500.core import archive, gamefiles
from indy500.core.fixed_math import WORD

ADDRESS, DATA = 0x388, 0x389
OPERATOR_1, OPERATOR_2 = 0x1F8, 0x201       # offsets of the two operators of each of 9 channels
TYPE_OF_CHANNEL = 0x20A
VOLUME_BITS = 0x2F8                         # high bits of the level register, kept per channel
CHANNEL_ON = 0x2CB                          # 1 while the effect script of a channel runs
COUNTDOWN, REPEAT, REPEAT_START, REPEAT_KEEP = 0x2D4, 0x2E6, 0x2DD, 0x2EF
SCRIPT_START, SCRIPT_POINTER = 0x364, 0x376
FREQUENCY_START, FREQUENCY, FREQUENCY_SHOWN, FREQUENCY_STEP = 0x30A, 0x31C, 0x32E, 0x352
SCALES = 0x340                              # a word per channel: frequency of the engine sounds
KEY_ON = 0x280
OPERATOR_REGISTERS, LEVEL_REGISTERS = 0xE8, 0x14D           # tables of chip registers: all cleared at the start, the levels set to 63                              # bit 5 of register B0+: the note sounds
LAST_AX, LAST_BL, LAST_DL = 0x4D3, 0x4D7, 0x4D9   # arguments of the last update (bl, bh, dl, dh in a row)
LAST_FREQUENCIES = (0x4DB, 0x4DD, 0x4DF, 0x4E1)   # di, si, bp, ax
LAST_LEVELS = (0x4E3, 0x4E4, 0x4E5, 0x4E6)
SKIP, REPEAT_NOTE, REPEAT_NOTE_KEYED, NOTE, END, AGAIN = 0x80, 0x81, 0x82, 0x83, 0x84, 0x85   # the codes of an effect script
INSTRUMENTS = ((0, 0x28F), (1, 0x29B), (2, 0x29B), (4, 0x2A7), (5, 0x2BF), (3, 0x2B3))
EFFECT_SCRIPTS = {"crash": (4, 0x388), "effect 7": (5, 0x393), "effect 8": (5, 0x39E),
                  "effect 9": (5, 937)}
CHANNELS = 9
MUSIC_SEGMENT, MUSIC_POSITION, MUSIC_LOOP = 0x24, 0x276, 0x278
STATUS, VOICE_CHANNEL, WAIT, SKIPPING, DATA_BYTES, PLAYING = 0x27A, 0x27B, 0x27C, 0x27D, 0x27E, 0x27F
FOUND, BEND, BEND_KEEP = 0x281, 0x283, 0x285
CHANNEL_OF_VOICE = 0x20A                    # the channel of the music each voice plays (from the header)
VOICE_BUSY, VOICE_NOTE, TRANSPOSE = 0x213, 0x21C, 0x225
DRUM_OF_VOICE, DRUM_PITCH, VOICE_PROGRAM = 0x22E, 0x237, 0x240
VOICE_LEVEL, SHOWN_LOW, SHOWN_HIGH, VOICE_AGE = 0x249, 0x252, 0x25B, 0x264
PITCHES, PROGRAM_TO_INSTRUMENT, INSTRUMENT_TABLE = 0x26, 0x161, 0x170
DRUMS = 9


class AdlibDriver:
    def __init__(self, image=None, music=b""):
        self.music = music                       # the music data, in a segment of its own
        self.m = bytearray(image if image is not None
                           else archive.item(gamefiles.read("INDY.1"), 2))
        self.writes = []

    # --- the data of the driver --------------------------------------------------------
    def word(self, address):
        return struct.unpack_from("<H", self.m, address)[0]

    def set_word(self, address, value):
        struct.pack_into("<H", self.m, address, value & WORD)

    # --- the chip ------------------------------------------------------------------------
    def register(self, number, value):
        self.writes += [(ADDRESS, number & 0xFF), (DATA, value & 0xFF)]

    def frequency(self, channel, value):        # B9D
        self.register(0xA0 + channel, value)
        self.register(0xB0 + channel, (value >> 8) | self.m[KEY_ON])

    def level(self, operator, value):            # 781: level of the carrier of a channel
        data = ((value >> 1) ^ 0x3F) & 0xFF
        self.register(self.m[OPERATOR_2 + operator] + 0x40, data | self.m[VOLUME_BITS + operator])

    def scaled_frequency(self, value, channel):  # 7A3: value times the scale of the channel
        product = value * self.word(SCALES + 2 * channel)
        ax = (product >> 13) & WORD
        high = 0
        while ax > 1023:
            high += 1024
            ax >>= 1
        self.frequency(channel, high | ax)

    def instrument(self, channel, address):      # CCE
        m, op1, op2 = self.m, self.m[OPERATOR_1 + channel], self.m[OPERATOR_2 + channel]
        for offset, base in ((0, 0x20), (1, 0x40), (2, 0x60), (3, 0x80)):
            self.register(op1 + base, m[address + offset])
        self.register(op2 + 0x20, m[address + 4])
        self.writes.append((ADDRESS, op2 + 0x40))   # the original sends the address only
        m[VOLUME_BITS + channel] = m[address + 5] & 0xC0
        self.register(op2 + 0x60, m[address + 6])
        self.register(op2 + 0x80, m[address + 7])
        self.register(0xC0 + channel, m[address + 8])
        self.register(op1 + 0xE0, m[address + 10])
        self.register(op2 + 0xE0, m[address + 11])

    def initialise_chip(self):                   # DEF
        self.register(1, 0x20)
        self.register(4, 0xE0)
        for index in range(100, -1, -1):
            self.register(self.m[OPERATOR_REGISTERS + index], 0)
        for index in range(17, -1, -1):
            self.register(self.m[LEVEL_REGISTERS + index], 0x3F)

    # --- entries ---------------------------------------------------------------------------
    def reset(self):                             # entry 21h (711)
        self.initialise_chip()
        for channel, address in INSTRUMENTS:
            self.instrument(channel, address)

    def stop(self):                              # entry 06h (841): silence the carriers
        self.m[PLAYING] = 0
        for channel in range(10):
            self.level(channel, 0)

    def start_engine(self):                      # entry 09h (3B4)
        m = self.m
        m[LAST_LEVELS[0]:LAST_LEVELS[0] + 4] = b"\xff" * 4
        for address in LAST_FREQUENCIES:
            self.set_word(address, WORD)
        m[CHANNEL_ON:CHANNEL_ON + CHANNELS] = bytes(CHANNELS)
        for channel in range(4):
            self.level(channel, 0)
            self.set_word(SCALES + 2 * channel, 579 if channel == 3 else 5520)
        for key_on in (0, 0x20):
            m[KEY_ON] = key_on
            for channel in range(4):
                self.frequency(channel, 0)

    def stop_engine(self):                       # entry 0Ch (47D)
        for channel in range(4):
            self.level(channel, 0)
        self.m[KEY_ON] = 0
        for channel in range(4):
            self.frequency(channel, 0)

    def start_effect(self, name, strength):      # entries 12h-1Bh: 6B5, 6CC, 6E3, 6FA
        channel, script = EFFECT_SCRIPTS[name]
        self.level(channel, strength)
        m = self.m
        self.set_word(SCRIPT_START + 2 * channel, script)
        self.set_word(SCRIPT_POINTER + 2 * channel, script)
        m[COUNTDOWN + channel] = m[REPEAT + channel] = 0
        m[CHANNEL_ON + channel] = 1
        m[KEY_ON] = 0
        self.frequency(channel, self.word(FREQUENCY_SHOWN + 2 * channel))

    def update(self, di, si, bp, ax, bl, bh, dl, dh):   # entry 0Fh (4E7)
        m = self.m
        self.set_word(LAST_AX, ax)
        m[LAST_BL:LAST_BL + 4] = bytes((bl, bh, dl, dh))
        for index, (value, address) in enumerate(zip((di, si, bp, ax), LAST_FREQUENCIES)):   # the four frequencies, sent when they change
            if value != self.word(address):
                self.set_word(address, value)
                m[KEY_ON] = 0x20
                self.scaled_frequency(value, index)
        for index, address in enumerate(LAST_LEVELS):
            value = m[LAST_BL + index]
            if value != m[address]:
                m[address] = value
                self.level(index, value)
        for channel in range(CHANNELS):
            self.effect_channel(channel)

    def effect_channel(self, channel):           # 5AC-6AA: one step of an effect script
        m, at = self.m, 2 * channel              # the bytes of the channel are at `channel`, its words at `at`
        if m[CHANNEL_ON + channel] != 1:
            return
        if m[COUNTDOWN + channel]:               # a note goes on: its frequency moves by its step
            self.set_word(FREQUENCY + at, self.word(FREQUENCY + at) + self.word(FREQUENCY_STEP + at))
            m[COUNTDOWN + channel] -= 1
        elif m[REPEAT + channel]:                # the note again from its start (with a new key on, if asked)
            m[REPEAT + channel] -= 1
            self.set_word(FREQUENCY + at, self.word(FREQUENCY_START + at))
            m[COUNTDOWN + channel] = m[REPEAT_START + channel]
            if m[REPEAT_KEEP + channel]:
                for key_on in (0, 0x20):
                    m[KEY_ON] = key_on
                    self.frequency(channel, self.word(FREQUENCY_SHOWN + at))
        elif not self.next_note(channel):
            return
        value, block = self.word(FREQUENCY + at), 0
        while value > 1023:                      # the frequency as the chip takes it: 10 bits and the block (octave) above them
            block += 1024
            value >>= 1
        self.set_word(FREQUENCY_SHOWN + at, value)
        m[KEY_ON] = 0x20
        self.frequency(channel, block | value)

    def next_note(self, channel):
        """The script of the channel read on to its next note; False at its end (the channel stops)."""
        m, at = self.m, 2 * channel
        pointer = self.word(SCRIPT_POINTER + at)
        m[REPEAT_KEEP + channel] = 0
        while True:
            code = m[pointer]
            pointer = (pointer + 1) & WORD
            if code == SKIP:
                pointer += 1
            elif code == END:
                m[CHANNEL_ON + channel] = 0
                m[KEY_ON] = 0
                self.frequency(channel, self.word(FREQUENCY_SHOWN + at))
                return False
            elif code == NOTE:                   # length, start and step of the frequency
                m[COUNTDOWN + channel] = m[REPEAT_START + channel] = m[pointer]
                self.set_word(FREQUENCY_START + at, self.word(pointer + 1))
                self.set_word(FREQUENCY + at, self.word(pointer + 1))
                self.set_word(FREQUENCY_STEP + at, self.word(pointer + 3))
                self.set_word(SCRIPT_POINTER + at, pointer + 5)
                return True
            elif code in (REPEAT_NOTE, REPEAT_NOTE_KEYED):   # repeat the last note this many times (keyed: with a new key on each time)
                m[REPEAT + channel] = m[pointer]
                m[REPEAT_KEEP + channel] = code - REPEAT_NOTE
                pointer += 1
            elif code == AGAIN:
                pointer = self.word(SCRIPT_START + at)

    # --- the sequencer of the music ---------------------------------------------------------
    def music_byte(self, position):
        position &= WORD
        return self.music[position] if position < len(self.music) else 0

    def music_word(self, position):
        return self.music_byte(position) | self.music_byte(position + 1) << 8

    def start_music(self, music, segment):       # entry 03h (7D5)
        m = self.m
        self.music = music
        self.set_word(MUSIC_SEGMENT, segment)
        self.set_word(MUSIC_POSITION, self.music_word(0))
        self.set_word(MUSIC_LOOP, self.music_word(0))
        for voice in range(CHANNELS):
            m[CHANNEL_OF_VOICE + voice] = self.music_byte(34 + voice)
        self.initialise_chip()
        for voice in range(CHANNELS):
            m[VOICE_BUSY + voice] = m[VOICE_NOTE + voice] = 0
            self.set_word(VOICE_AGE + 2 * voice, 0)
        for voice in range(CHANNELS):
            if m[CHANNEL_OF_VOICE + voice] == DRUMS:
                self.music_instrument(voice, m[VOICE_PROGRAM + voice])
        m[WAIT] = 0
        m[PLAYING] = 1

    def music_instrument(self, voice, program):  # BC6
        m, op1, op2 = self.m, self.m[OPERATOR_1 + voice], self.m[OPERATOR_2 + voice]
        pointer = self.word(INSTRUMENT_TABLE + ((m[PROGRAM_TO_INSTRUMENT + program] << 1) & 0xFF))
        for offset, base in ((0, 0x20), (1, 0x40), (2, 0x60), (3, 0x80)):
            self.register(op1 + base, m[pointer + offset])
        self.register(op2 + 0x20, m[pointer + 4])
        m[VOICE_LEVEL + voice] = m[pointer + 5]
        self.register(op2 + 0x40, m[pointer + 5])
        self.register(op2 + 0x60, m[pointer + 6])
        self.register(op2 + 0x80, m[pointer + 7])
        self.register(0xC0 + voice, m[pointer + 8])
        m[TRANSPOSE + voice] = m[pointer + 9]
        self.register(op1 + 0xE0, m[pointer + 10])
        self.register(op2 + 0xE0, m[pointer + 11])

    def start_note(self, voice, low, high, velocity):   # AED
        m = self.m
        if m[KEY_ON]:
            self.register(m[OPERATOR_2 + voice] + 0x40,
                          (m[VOICE_LEVEL + voice] - (velocity >> 2)) & 0xFF)
        self.register(0xA0 + voice, low)
        m[SHOWN_LOW + voice] = low
        value = high | m[KEY_ON]
        self.register(0xB0 + voice, value)
        m[SHOWN_HIGH + voice] = value

    def pitch_of(self, note):
        return self.word(PITCHES + ((note << 1) & 0xFF))

    def bend_voice(self, voice):                 # B45: the note of a voice, times the bend
        m = self.m
        high = m[SHOWN_HIGH + voice]
        m[BEND_KEEP] = high & 0xFC
        value = (((high & 3) << 8 | m[SHOWN_LOW + voice]) * self.word(BEND) >> 13) & WORD
        self.register(0xA0 + voice, value & 0xFF)
        self.register(0xB0 + voice, (value >> 8) | m[BEND_KEEP])

    def play_voice(self, voice, note, velocity, transposed=True):
        m = self.m
        m[KEY_ON] = 0x20
        m[VOICE_BUSY + voice] = 1
        m[VOICE_NOTE + voice] = note
        index = (note + m[TRANSPOSE + voice]) & 0xFF if transposed else m[DRUM_PITCH + voice]
        pitch = self.pitch_of(index)
        self.start_note(voice, pitch & 0xFF, pitch >> 8, velocity)

    def note_on(self, position):                 # 990-AEA
        m = self.m
        note, velocity = self.music_byte(position), self.music_byte(position + 1)
        if velocity == 0:
            return self.note_off(position)
        position += 2
        channel = m[VOICE_CHANNEL]
        if channel == DRUMS:
            for voice in range(CHANNELS):
                if m[CHANNEL_OF_VOICE + voice] == DRUMS and note == m[DRUM_OF_VOICE + voice]:
                    m[KEY_ON] = 0x20
                    m[VOICE_BUSY + voice] = 1
                    m[VOICE_NOTE + voice] = note
                    pitch = self.pitch_of(m[DRUM_PITCH + voice])
                    self.start_note(voice, pitch & 0xFF, pitch >> 8, velocity)
                    break
            return position
        for voice in range(CHANNELS):
            if m[CHANNEL_OF_VOICE + voice] == channel and m[VOICE_BUSY + voice] != 1:
                self.play_voice(voice, note, velocity)
                return position
        oldest, age = None, 0                    # all busy: take the voice that has sounded longest
        self.set_word(FOUND, WORD)
        for voice in range(CHANNELS):
            if m[CHANNEL_OF_VOICE + voice] == channel and age < self.word(VOICE_AGE + 2 * voice):
                oldest, age = voice, self.word(VOICE_AGE + 2 * voice)
                self.set_word(FOUND, voice)
        if oldest is None:
            return position
        m[KEY_ON] = 0
        self.start_note(oldest, 0, 0, velocity)  # silence it first
        self.set_word(VOICE_AGE + 2 * oldest, 0)
        self.play_voice(oldest, note, velocity)
        return position

    def note_off(self, position):                # A59-AAD
        m = self.m
        note = self.music_byte(position)
        position += 2
        channel = m[VOICE_CHANNEL]
        for voice in range(CHANNELS):
            if m[CHANNEL_OF_VOICE + voice] == channel and m[VOICE_NOTE + voice] == note:
                m[KEY_ON] = 0
                m[VOICE_BUSY + voice] = 0
                if channel == DRUMS:
                    index = m[DRUM_PITCH + voice]
                else:
                    index = m[VOICE_NOTE + voice]
                m[VOICE_NOTE + voice] = 0
                index = (index + m[TRANSPOSE + voice]) & 0xFF
                self.set_word(VOICE_AGE + 2 * voice, 0)
                pitch = self.pitch_of(index)
                self.start_note(voice, pitch & 0xFF, pitch >> 8, 0)
                break
        return position

    def event(self, status, position):           # 8C5-93A: what a message does
        m = self.m
        if status == 0xE0:                       # pitch bend: two bytes of 7 bits
            m[DATA_BYTES] = 1
            low, high = self.music_byte(position), self.music_byte(position + 1)
            position += 2
            if high & 1:
                low |= 0x80
            self.set_word(BEND, low | (high >> 1) << 8)
            for voice in range(CHANNELS):
                if m[VOICE_CHANNEL] == m[CHANNEL_OF_VOICE + voice] and m[VOICE_BUSY + voice] == 1:
                    self.bend_voice(voice)
            return position
        m[SKIPPING] = 0
        m[DATA_BYTES] = 1
        if status == 0xC0:                       # a new instrument
            m[DATA_BYTES] = 0
            program = self.music_byte(position)
            position += 1
            for voice in range(CHANNELS):
                if m[VOICE_CHANNEL] != DRUMS and m[VOICE_CHANNEL] == m[CHANNEL_OF_VOICE + voice]:
                    self.music_instrument(voice, program)
            return position
        if status == 0x90:
            return self.note_on(position)
        if status == 0x80:
            return self.note_off(position)
        m[SKIPPING] = 1                          # messages the driver ignores: two data bytes
        return position + 2

    def tick(self):                              # entry 00h (850)
        m = self.m
        if m[PLAYING] != 1:
            return
        position = self.word(MUSIC_POSITION)
        for voice in range(CHANNELS):
            if m[VOICE_BUSY + voice] == 1:
                self.set_word(VOICE_AGE + 2 * voice, self.word(VOICE_AGE + 2 * voice) + 1)
        if m[WAIT]:
            m[WAIT] -= 1
            return
        while True:
            code = self.music_byte(position)
            position += 1
            if code & 0x80:
                if code == 0xFC:                 # end of the music, or back to the start
                    follow = self.music_byte(position)
                    position += 1
                    if follow == 0x80:
                        position = self.word(MUSIC_LOOP)
                        continue
                    m[PLAYING] = 0
                    return
                m[VOICE_CHANNEL] = code & 0xF
                m[STATUS] = code & 0xF0
                position = self.event(m[STATUS], position)
            else:
                position -= 1
                if m[SKIPPING]:
                    position += 1 + (1 if m[DATA_BYTES] else 0)
                else:
                    position = self.event(m[STATUS], position)
            wait = self.music_byte(position)
            position += 1
            if wait:
                m[WAIT] = wait - 1
                self.set_word(MUSIC_POSITION, position)
                return
