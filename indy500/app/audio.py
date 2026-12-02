"""Real-time sound for the driving program: the game's sound layer, the rebuilt AdLib driver and
the software OPL2, played through aplay or pw-play.

The main thread (the one that runs the car) calls `pump` often; it runs the timer interrupt of
the game 60 times a second, which is cheap, and hands the writes to the chip to a second thread
that renders them and pipes the samples to the player. If the renderer falls behind it skips the
rendering (never the register writes) until it has caught up, so notes do not get stuck.
"""
import queue
import shutil
import subprocess
import threading
import time

from indy500.app.adlib import AdlibDriver
from indy500.app.opl2 import OPL2, SAMPLE_RATE
from indy500.app import sound

TICKS_PER_SECOND = 60
BACKLOG = 6                                    # ticks the renderer may be behind before it skips


def find_player():
    """The command that plays raw 16-bit mono samples from its standard input, or None."""
    if shutil.which("aplay"):
        return ["aplay", "-q", "-t", "raw", "-f", "S16_LE", "-c", "1", "-r", str(SAMPLE_RATE),
                "--buffer-time=120000", "-"]
    if shutil.which("pw-play"):
        return ["pw-play", "--format", "s16", "--rate", str(SAMPLE_RATE), "--channels", "1",
                "--latency", "100ms", "-"]
    return None


class AudioOutput:
    def __init__(self, car):
        self.car, self.muted = car, False
        self.command = find_player()
        self.available = self.command is not None
        self.process, self.thread = None, None
        self.batches = queue.Queue()
        self.next_tick = time.monotonic()
        self.sent = 0

    def start(self):
        if not self.available or self.process:
            return
        self.process = subprocess.Popen(self.command, stdin=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL)
        self.thread = threading.Thread(target=self.render_loop, daemon=True)
        self.thread.start()

    def stop(self):
        if self.process:
            self.batches.put(None)
            try:
                self.process.stdin.close()
                self.process.terminate()
            except OSError:
                pass
            self.process = None

    def pump(self, now):
        """Run the timer ticks that are due; the driver of the car is `car.driver`."""
        layer = self.car.layer
        if not self.process or layer is None:
            self.next_tick = now
            return
        if now - self.next_tick > 0.5:           # was away: do not catch up
            self.next_tick = now
        driver = self.car.driver
        while now >= self.next_tick:
            layer.timer()
            self.batches.put(driver.writes[self.sent:])
            self.sent = len(driver.writes)
            self.next_tick += 1 / TICKS_PER_SECOND
        if self.sent > 100000:                   # the driver keeps a log: forget the old part
            del driver.writes[:self.sent]
            self.sent = 0

    def render_loop(self):
        chip, address, owed = OPL2(), 0, 0.0
        while True:
            batch = self.batches.get()
            if batch is None:
                return
            for port, value in batch:
                if port == 0x388:
                    address = value
                elif port == 0x389:
                    chip.write(address, value)
            owed += SAMPLE_RATE / TICKS_PER_SECOND
            count = int(owed)
            owed -= count
            if self.muted or self.batches.qsize() > BACKLOG:
                continue
            samples = chip.render(count)
            try:
                self.process.stdin.write((samples * 32767).astype("<i2").tobytes())
                self.process.stdin.flush()
            except (OSError, ValueError, AttributeError):
                return


def new_driver_and_layer(m, driver=None):
    """A sound layer on the memory of a car that has just started; car sounds on."""
    driver = driver or AdlibDriver()
    m.data[sound.FLAGS] = 4
    m.data[sound.WAITING] = 1
    layer = sound.SoundLayer(m, driver)
    layer.start_car_sounds()
    return driver, layer
