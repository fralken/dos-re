"""A software OPL2 (YM3812): the sound chip of the AdLib, driven by register writes.

Written from the published description of the chip (operators with envelope, key scaling,
tremolo and vibrato, four waveforms, feedback, FM or additive connection); it is a model that
sounds like the chip, not a bit-exact copy: the envelope is computed in decibels in blocks of
64 samples and the rhythm mode (register BDh bit 5) is not implemented. The game does not use
that mode: the percussion of its music is played by ordinary channels.

    chip = OPL2()
    chip.write(0x20, 0x01)       # register, value
    samples = chip.render(800)   # float32 mono, SAMPLE_RATE per second, -1..1
"""
import math

import numpy as np

SAMPLE_RATE = 49716
BLOCK = 64
MULTIPLIER = np.array([0.5, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 10, 12, 12, 15, 15])
KSL_ROM = (0, 32, 40, 45, 48, 51, 53, 55, 56, 58, 59, 60, 61, 62, 63, 64)
KSL_SHIFT = (8, 1, 2, 0)                      # no scaling, 3 dB, 1.5 dB, 6 dB per octave
OPERATOR_OFFSETS = (0, 1, 2, 3, 4, 5, 8, 9, 10, 11, 12, 13, 16, 17, 18, 19, 20, 21)
STEP_DB = 96 / 512                             # one unit of the chip's 9-bit attenuation
ATTACK, DECAY, SUSTAIN, RELEASE = range(4)
FULL_DECAY_MS, FULL_ATTACK_MS = 39280.0, 2826.0   # at the slowest rate that moves (rate 1)
SILENT = 96.0


def slot_of(offset):
    return OPERATOR_OFFSETS.index(offset) if offset in OPERATOR_OFFSETS else None


def waveform(x, kind):
    """Sine variants: x in cycles, kind (n,) in 0..3 (2D x). 3 is the quarter pulse."""
    s = np.sin(2 * np.pi * x)
    kind = kind[:, None]
    quarter = np.where((x % 0.5) < 0.25, np.abs(s), 0.0)
    return np.where(kind == 0, s, np.where(kind == 1, np.maximum(s, 0),
                                           np.where(kind == 2, np.abs(s), quarter)))


class OPL2:
    def __init__(self):
        self.registers = np.zeros(256, dtype=np.int32)
        self.phase = np.zeros(18)
        self.attenuation = np.full(18, SILENT)
        self.state = np.full(18, RELEASE)
        self.key = np.zeros(9, dtype=bool)
        self.feedback_memory = np.zeros((9, 2))
        self.clock = 0
        self.master = 0.2

    # --- registers -------------------------------------------------------------------------
    def write(self, register, value):
        register &= 0xFF
        value &= 0xFF
        self.registers[register] = value
        if 0xB0 <= register <= 0xB8:
            channel = register - 0xB0
            key = bool(value & 0x20)
            if key and not self.key[channel]:
                for slot in self.slots(channel):
                    self.state[slot] = ATTACK
                    self.phase[slot] = 0.0
            elif not key and self.key[channel]:
                for slot in self.slots(channel):
                    self.state[slot] = RELEASE
            self.key[channel] = key

    @staticmethod
    def slots(channel):
        first = channel // 3 * 6 + channel % 3
        return first, first + 3

    def operator_register(self, base, slot):
        return int(self.registers[base + OPERATOR_OFFSETS[slot]])

    # --- per block parameters ------------------------------------------------------------
    def channel_pitch(self, channel):
        low, high = int(self.registers[0xA0 + channel]), int(self.registers[0xB0 + channel])
        return (high & 3) << 8 | low, high >> 2 & 7

    def rate(self, slot, channel, nominal):
        """The effective rate 0..63 of an envelope rate 0..15, with key scale rate."""
        if nominal == 0:
            return 0
        fnum, block = self.channel_pitch(channel)
        note_select = self.registers[0x08] >> 6 & 1
        code = block << 1 | (fnum >> (9 - note_select) & 1)
        ksr = code >> (0 if self.operator_register(0x20, slot) & 0x10 else 2)
        return min(63, 4 * nominal + ksr)

    def envelope(self, slot, channel, seconds):
        state = self.state[slot]
        ar = self.operator_register(0x60, slot) >> 4
        dr = self.operator_register(0x60, slot) & 15
        sl = self.operator_register(0x80, slot) >> 4
        rr = self.operator_register(0x80, slot) & 15
        sustained = self.operator_register(0x20, slot) & 0x20
        level = self.attenuation[slot]
        sustain_level = SILENT if sl == 15 else sl * 3.0
        milliseconds = seconds * 1000
        if state == ATTACK:
            rate = self.rate(slot, channel, ar)
            if ar == 15 or rate >= 60:
                level = 0.0
            elif rate:
                total = FULL_ATTACK_MS / 2 ** (rate / 4 - 1)
                level *= np.exp(-6.24 * milliseconds / total)
            if level < 0.2 and rate:
                level = 0.0
            if level == 0.0:
                state = DECAY
        if state == DECAY or state == SUSTAIN:
            rate = self.rate(slot, channel, dr)
            if state == DECAY and rate:
                level += SILENT * milliseconds / (FULL_DECAY_MS / 2 ** (rate / 4 - 1))
            if level >= sustain_level:
                level = min(level, sustain_level)
                state = SUSTAIN
            if state == SUSTAIN and not sustained:
                state = RELEASE
        if state == RELEASE:
            rate = self.rate(slot, channel, rr)
            if rate:
                level += SILENT * milliseconds / (FULL_DECAY_MS / 2 ** (rate / 4 - 1))
        self.state[slot] = state
        self.attenuation[slot] = min(level, SILENT)

    def static_attenuation(self, slot, channel):
        fnum, block = self.channel_pitch(channel)
        total = self.operator_register(0x40, slot) & 63
        total *= 0.75
        ksl = self.operator_register(0x40, slot) >> 6
        raw = (KSL_ROM[fnum >> 6] << 2) - ((8 - block) << 5)
        if raw > 0 and KSL_SHIFT[ksl] < 8:
            total += (raw >> KSL_SHIFT[ksl]) * STEP_DB
        return total

    # --- sound ------------------------------------------------------------------------------
    def render(self, count):
        out = np.zeros(count, dtype=np.float64)
        done = 0
        while done < count:
            size = min(BLOCK, count - done)
            out[done:done + size] = self.block(size)
            done += size
        return np.tanh(out * self.master).astype(np.float32)

    @staticmethod
    def vibrato_offset(fnum, step, shift):
        """The change of the frequency number made by the vibrato at this step of its cycle."""
        offset = fnum >> 7 & 7
        if step & 3 == 0:
            offset = 0
        elif step & 1:
            offset >>= 1
        offset >>= shift
        return -offset if step & 4 else offset

    def idle(self, channel):
        """True while both operators of a channel are released and silent: it adds nothing."""
        return all(self.state[slot] == RELEASE and self.attenuation[slot] >= SILENT
                   for slot in self.slots(channel))

    def block(self, size):
        active = [channel for channel in range(9) if not self.idle(channel)]
        for channel in range(9):
            if channel not in active:
                self.feedback_memory[channel] = 0.0
        self.clock += size
        if not active:
            return np.zeros(size)
        seconds = size / SAMPLE_RATE
        clock = self.clock - size
        # the two low-frequency oscillators as the chip counts them: the tremolo is a triangle of
        # 210 steps of 64 samples, the vibrato 8 steps of 1024 samples
        position = clock // 64 % 210
        tremolo = (position if position < 105 else 210 - position) >> (
            2 if self.registers[0xBD] & 0x80 else 4)
        tremolo *= STEP_DB
        vibrato_step = clock // 1024 % 8
        vibrato_shift = 0 if self.registers[0xBD] & 0x40 else 1
        count = len(active)
        increments, amplitudes = np.zeros((2, count)), np.zeros((2, count))
        kinds = np.zeros((2, count), dtype=int)
        waveforms = self.registers[0x01] & 0x20
        for index, channel in enumerate(active):
            fnum, block = self.channel_pitch(channel)
            for part, slot in enumerate(self.slots(channel)):
                self.envelope(slot, channel, seconds)
                flags = self.operator_register(0x20, slot)
                shifted = fnum + (self.vibrato_offset(fnum, vibrato_step, vibrato_shift)
                                  if flags & 0x40 else 0)
                increments[part, index] = shifted * 2 ** block * MULTIPLIER[flags & 15] / 2 ** 20
                attenuation = (self.attenuation[slot] + self.static_attenuation(slot, channel)
                               + (tremolo if flags & 0x80 else 0.0))
                amplitudes[part, index] = (0.0 if attenuation >= SILENT
                                           else 10 ** (-attenuation / 20))
                kinds[part, index] = self.operator_register(0xE0, slot) & 3 if waveforms else 0
        slots = np.array([self.slots(channel) for channel in active]).T       # (2, count)
        steps = np.arange(1, size + 1)
        cycles = self.phase[slots][:, :, None] + increments[:, :, None] * steps
        self.phase[slots] = cycles[:, :, -1] % 1.0
        feedback = np.array([self.registers[0xC0 + c] >> 1 & 7 for c in active])
        connection = np.array([self.registers[0xC0 + c] & 1 for c in active])
        modulator = np.zeros((count, size))
        plain = feedback == 0
        if plain.any():
            modulator[plain] = amplitudes[0][plain, None] * waveform(
                cycles[0][plain], kinds[0][plain])
        for index in np.nonzero(~plain)[0]:
            scale = 2.0 ** (feedback[index] - 7)
            amplitude, kind = float(amplitudes[0, index]), int(kinds[0, index])
            previous = self.feedback_memory[active[index]]
            older, newer = float(previous[1]), float(previous[0])
            for step, base in enumerate(cycles[0, index].tolist()):
                x = base + (newer + older) * scale
                s = math.sin(2 * math.pi * x)
                if kind == 1:
                    s = max(s, 0.0)
                elif kind == 2:
                    s = abs(s)
                elif kind == 3:
                    s = abs(s) if x % 0.5 < 0.25 else 0.0
                older, newer = newer, amplitude * s
                modulator[index, step] = newer
            previous[0], previous[1] = newer, older
        fm = connection == 0
        argument = cycles[1] + np.where(fm[:, None], 2.0 * modulator, 0.0)
        carrier = amplitudes[1][:, None] * waveform(argument, kinds[1])
        mixed = carrier + np.where(fm[:, None], 0.0, modulator)
        return mixed.sum(axis=0)
