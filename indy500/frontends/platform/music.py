"""Play the music of the game: the rebuilt AdLib driver feeding the software OPL2.

Usage: python3 -m indy500.frontends.platform.music [SECONDS] [--no-play]

Renders SECONDS (default 60) of the music in item 0 of INDY.1 to work/indy500/music.wav and plays
it with aplay or pw-play if one is installed. The game calls the sequencer 60 times a second
(the timer interrupt, see docs/indy500/notes.md).
"""
import shutil
import subprocess
import sys
import wave

import numpy as np

from indy500.drivers.adlib import ADDRESS, DATA, AdlibDriver
from indy500.hardware.opl2 import OPL2, SAMPLE_RATE
from indy500.core import archive, gamefiles

TICKS_PER_SECOND = 60
OUTPUT = gamefiles.REPOSITORY / "work/indy500/music.wav"


class Synthesiser:
    """Sends the writes of a driver to a chip and renders the time between them."""

    def __init__(self, driver, chip=None):
        self.driver, self.chip = driver, chip or OPL2()
        self.address, self.sent, self.owed = 0, 0, 0.0

    def flush(self):
        for port, value in self.driver.writes[self.sent:]:
            if port == ADDRESS:
                self.address = value
            elif port == DATA:
                self.chip.write(self.address, value)
        self.sent = len(self.driver.writes)

    def advance(self, seconds):
        self.owed += seconds * SAMPLE_RATE
        count = int(self.owed)
        self.owed -= count
        return self.chip.render(count)


def render_music(seconds, music=None):
    music = music if music is not None else archive.item(gamefiles.read("INDY.1"), 0)
    driver = AdlibDriver()
    synth = Synthesiser(driver)
    driver.start_music(music, 0x4000)
    synth.flush()
    pieces = []
    for _ in range(int(seconds * TICKS_PER_SECOND)):
        driver.tick()
        synth.flush()
        pieces.append(synth.advance(1 / TICKS_PER_SECOND))
    return np.concatenate(pieces)


def save(samples, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(SAMPLE_RATE)
        out.writeframes((samples * 32767).astype("<i2").tobytes())


def main():
    arguments = [a for a in sys.argv[1:] if not a.startswith("--")]
    seconds = float(arguments[0]) if arguments else 60.0
    samples = render_music(seconds)
    save(samples, OUTPUT)
    print(f"{seconds:.0f} s rendered to {OUTPUT} (peak {abs(samples).max():.2f})")
    player = shutil.which("aplay") or shutil.which("pw-play")
    if player and "--no-play" not in sys.argv:
        subprocess.run([player, str(OUTPUT)])


if __name__ == "__main__":
    main()
