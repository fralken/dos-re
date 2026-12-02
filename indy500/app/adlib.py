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

from indy500.sim import archive, gamefiles

ADDRESS, DATA = 0x388, 0x389
OPERATOR_1, OPERATOR_2 = 0x1F8, 0x201       # offsets of the two operators of each of 9 channels
TYPE_OF_CHANNEL = 0x20A
VOLUME_BITS = 0x2F8                         # high bits of the level register, kept per channel
CHANNEL_ON = 0x2CB                          # 1 while the effect script of a channel runs
COUNTDOWN, REPEAT, REPEAT_START, REPEAT_KEEP = 0x2D4, 0x2E6, 0x2DD, 0x2EF
SCRIPT_START, SCRIPT_POINTER = 0x364, 0x376
FREQUENCY_START, FREQUENCY, FREQUENCY_SHOWN, FREQUENCY_STEP = 0x30A, 0x31C, 0x32E, 0x352
SCALES = 0x340                              # a word per channel: frequency of the engine sounds
KEY_ON = 0x280                              # bit 5 of register B0+: the note sounds
LAST_AX, LAST_BL, LAST_DL = 0x4D3, 0x4D7, 0x4D9   # arguments of the last update (bl, bh, dl, dh in a row)
LAST_FREQUENCIES = (0x4DB, 0x4DD, 0x4DF, 0x4E1)   # di, si, bp, ax
LAST_LEVELS = (0x4E3, 0x4E4, 0x4E5, 0x4E6)
INSTRUMENTS = ((0, 0x28F), (1, 0x29B), (2, 0x29B), (4, 0x2A7), (5, 0x2BF), (3, 0x2B3))
EFFECT_SCRIPTS = {"crash": (4, 0x388), "effect 7": (5, 0x393), "effect 8": (5, 0x39E),
                  "effect 9": (5, 0x3A9)}
CHANNELS = 9


class AdlibDriver:
    def __init__(self, image=None):
        self.m = bytearray(image if image is not None
                           else archive.item(gamefiles.read("INDY.1"), 2))
        self.writes = []

    # --- the data of the driver --------------------------------------------------------
    def word(self, address):
        return struct.unpack_from("<H", self.m, address)[0]

    def set_word(self, address, value):
        struct.pack_into("<H", self.m, address, value & 0xFFFF)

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
        ax = (product >> 13) & 0xFFFF
        high = 0
        while ax > 0x3FF:
            high += 0x400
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
        self.register(0x01, 0x20)
        self.register(0x04, 0xE0)
        for index in range(0x64, -1, -1):
            self.register(self.m[0xE8 + index], 0)
        for index in range(0x11, -1, -1):
            self.register(self.m[0x14D + index], 0x3F)

    # --- entries ---------------------------------------------------------------------------
    def reset(self):                             # entry 21h (711)
        self.initialise_chip()
        for channel, address in INSTRUMENTS:
            self.instrument(channel, address)

    def stop(self):                              # entry 06h (841): silence the carriers
        self.m[0x27F] = 0
        for channel in range(10):
            self.level(channel, 0)

    def start_engine(self):                      # entry 09h (3B4)
        m = self.m
        m[0x4E3:0x4E7] = b"\xff" * 4
        for address in LAST_FREQUENCIES:
            self.set_word(address, 0xFFFF)
        m[CHANNEL_ON:CHANNEL_ON + CHANNELS] = bytes(CHANNELS)
        for channel in range(4):
            self.level(channel, 0)
            self.set_word(SCALES + 2 * channel, 0x243 if channel == 3 else 0x1590)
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
        for index, (value, address) in enumerate(zip((di, si, bp), LAST_FREQUENCIES)):
            if value != self.word(address):
                self.set_word(address, value)
                m[KEY_ON] = 0x20
                self.scaled_frequency(value, index)
        if ax != self.word(LAST_FREQUENCIES[3]):
            self.set_word(LAST_FREQUENCIES[3], ax)
            m[KEY_ON] = 0x20
            self.scaled_frequency(ax, 3)
        for index, address in enumerate(LAST_LEVELS):
            value = m[LAST_BL + index]
            if value != m[address]:
                m[address] = value
                self.level(index, value)
        for channel in range(CHANNELS):
            self.effect_channel(channel)

    def effect_channel(self, channel):           # 5AC-6AA: one step of an effect script
        m, di = self.m, 2 * channel
        if m[CHANNEL_ON + channel] != 1:
            return
        if m[COUNTDOWN + channel]:
            self.set_word(FREQUENCY + di, self.word(FREQUENCY + di) + self.word(FREQUENCY_STEP + di))
            m[COUNTDOWN + channel] -= 1
        elif m[REPEAT + channel]:
            m[REPEAT + channel] -= 1
            self.set_word(FREQUENCY + di, self.word(FREQUENCY_START + di))
            m[COUNTDOWN + channel] = m[REPEAT_START + channel]
            if m[REPEAT_KEEP + channel]:
                for key_on in (0, 0x20):
                    m[KEY_ON] = key_on
                    self.frequency(channel, self.word(FREQUENCY_SHOWN + di))
        else:
            pointer = self.word(SCRIPT_POINTER + di)
            m[REPEAT_KEEP + channel] = 0
            while True:
                code = m[pointer]
                pointer = (pointer + 1) & 0xFFFF
                if code == 0x80:
                    pointer += 1
                elif code == 0x84:               # end of the script
                    m[CHANNEL_ON + channel] = 0
                    m[KEY_ON] = 0
                    self.frequency(channel, self.word(FREQUENCY_SHOWN + di))
                    return
                elif code == 0x83:               # a note: length, start and step of frequency
                    m[COUNTDOWN + channel] = m[REPEAT_START + channel] = m[pointer]
                    self.set_word(FREQUENCY_START + di, self.word(pointer + 1))
                    self.set_word(FREQUENCY + di, self.word(pointer + 1))
                    self.set_word(FREQUENCY_STEP + di, self.word(pointer + 3))
                    self.set_word(SCRIPT_POINTER + di, pointer + 5)
                    break
                elif code in (0x81, 0x82):       # repeat the last note this many times
                    m[REPEAT + channel] = m[pointer]
                    m[REPEAT_KEEP + channel] = code - 0x81
                    pointer += 1
                elif code == 0x85:               # back to the start of the script
                    pointer = self.word(SCRIPT_START + di)
        value = self.word(FREQUENCY + di)
        high = 0
        while value > 0x3FF:
            high += 0x400
            value >>= 1
        self.set_word(FREQUENCY_SHOWN + di, value)
        m[KEY_ON] = 0x20
        self.frequency(channel, high | value)
