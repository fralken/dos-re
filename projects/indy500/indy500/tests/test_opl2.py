"""Sanity checks of the software OPL2 (no original to compare with: the chip is a model).

Usage: python3 -m indy500.tests.test_opl2

A tone of block 4, fnum 580 must sound at 440 Hz, a key off must silence it, a higher block
must raise it by an octave, more attenuation must lower the level and the quarter-pulse
waveform must be silent half of the time; the vibrato steps are those of the chip. This test does not need Unicorn.
"""
import numpy as np

from indy500.hardware.opl2 import OPL2, SAMPLE_RATE


def tone(fnum=580, block=4, total_level=0, waveform=0, release=0x0F):
    chip = OPL2()
    chip.write(0x01, 0x20)
    for offset, level in ((0x00, 0x3F), (0x03, total_level)):
        chip.write(0x20 + offset, 0x21)
        chip.write(0x40 + offset, level)
        chip.write(0x60 + offset, 0xF0)
        chip.write(0x80 + offset, release)
    chip.write(0xE3, waveform)
    chip.write(0xC0, 0)
    chip.write(0xA0, fnum & 255)
    chip.write(0xB0, 0x20 | block << 2 | fnum >> 8)
    return chip


def frequency(samples):
    spectrum = np.abs(np.fft.rfft(samples * np.hanning(len(samples))))
    return np.fft.rfftfreq(len(samples), 1 / SAMPLE_RATE)[spectrum.argmax()]


def main():
    chip = tone()
    samples = chip.render(SAMPLE_RATE)[5000:5000 + 32768]
    assert abs(frequency(samples) - 440) < 1.5, frequency(samples)
    octave = tone(block=5).render(SAMPLE_RATE)[5000:5000 + 32768]
    assert abs(frequency(octave) - 880) < 3, frequency(octave)
    quiet = tone(total_level=20).render(SAMPLE_RATE)
    assert np.abs(quiet).max() < np.abs(samples).max() / 3
    chip.write(0xB0, 4 << 2 | 580 >> 8)
    chip.render(SAMPLE_RATE // 10)
    assert np.abs(chip.render(2000)).max() < 1e-3, "key off must silence the tone"
    pulse = tone(waveform=3).render(SAMPLE_RATE)[5000:5000 + 4000]
    silent = (np.abs(pulse) < 1e-6).mean()
    assert 0.4 < silent < 0.8, silent
    cycle = [OPL2.vibrato_offset(1010, step, 1) for step in range(8)]
    assert cycle == [0, 1, 3, 1, 0, -1, -3, -1], cycle
    assert [OPL2.vibrato_offset(1010, step, 0) for step in range(8)] == [0, 3, 7, 3, 0, -3, -7, -3]
    assert OPL2.vibrato_offset(100, 2, 1) == 0                  # small numbers do not vibrate
    print("opl2: pitch, octave, level, key off and the quarter pulse behave")


if __name__ == "__main__":
    main()
