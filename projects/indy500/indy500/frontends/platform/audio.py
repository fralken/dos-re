"""Real-time sound for the driving program: the game's sound layer, the rebuilt AdLib driver and
the software OPL2, played through aplay or pw-play.

The main thread (the one that runs the car) calls `pump` often; it runs the timer interrupt of
the game 60 times a second, which is cheap, and hands the writes to the chip to a second process
(not a thread: the window would hold the interpreter's lock for tens of milliseconds and the
sound would break up) that renders them and pipes the samples to the player. If the renderer falls behind it skips the
rendering (never the register writes) until it has caught up, so notes do not get stuck.
"""
import multiprocessing
import shutil
import subprocess
import time

from indy500.drivers.adlib import ADDRESS, DATA, AdlibDriver
from indy500.hardware.opl2 import OPL2, SAMPLE_RATE
from indy500.sound import layer as sound

TICKS_PER_SECOND = 60
BACKLOG = 6                                    # ticks the renderer may be behind before it skips


def find_player():
    """The command that plays raw 16-bit mono samples from its standard input, or None."""
    if shutil.which("aplay"):
        return ["aplay", "-q", "-t", "raw", "-f", "S16_LE", "-c", "1", "-r", str(SAMPLE_RATE),
                "--buffer-time=150000", "-"]
    if shutil.which("pw-play"):
        return ["pw-play", "--format", "s16", "--rate", str(SAMPLE_RATE), "--channels", "1",
                "--latency", "100ms", "-"]
    return None


def render_process(batches, muted, command):
    """The other process: apply the writes of each tick to the chip, render, pipe to the player."""
    chip, address, owed = OPL2(), 0, 0.0
    player = subprocess.Popen(command, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        while True:
            batch = batches.get()
            if batch is None:
                return
            for port, value in batch:
                if port == ADDRESS:
                    address = value
                elif port == DATA:
                    chip.write(address, value)
            owed += SAMPLE_RATE / TICKS_PER_SECOND
            count = int(owed)
            owed -= count
            if muted.value or batches.qsize() > BACKLOG:
                continue
            samples = chip.render(count)
            player.stdin.write((samples * 32767).astype("<i2").tobytes())
            player.stdin.flush()
    except (OSError, ValueError, KeyboardInterrupt):
        pass
    finally:
        try:
            player.stdin.close()
            player.terminate()
        except OSError:
            pass


class AudioOutput:
    def __init__(self, car):
        self.car = car
        self.command = find_player()
        self.available = self.command is not None
        self.process = None
        self.context = multiprocessing.get_context("spawn")
        self.muted_flag = self.context.Value("b", 0)
        self.batches = self.context.Queue()
        self.next_tick = time.monotonic()
        self.sent = 0
        self.source = None                       # what has the sound now if not the car (the music of the credits): an object with `layer` and `driver`

    @property
    def muted(self):
        return bool(self.muted_flag.value)

    @muted.setter
    def muted(self, value):
        self.muted_flag.value = int(value)

    def start(self):
        if not self.available or self.process:
            return
        self.process = self.context.Process(
            target=render_process, args=(self.batches, self.muted_flag, self.command), daemon=True)
        self.process.start()

    def stop(self):
        if self.process:
            self.batches.put(None)
            self.process.join(1)
            if self.process.is_alive():
                self.process.terminate()
            self.process = None

    def pump(self, now):
        """Run the timer ticks that are due; the driver of the car is `car.driver`."""
        source = self.source or self.car
        layer = source.layer
        if not self.process or layer is None:
            self.next_tick = now
            return
        if now - self.next_tick > 0.5:           # was away: do not catch up
            self.next_tick = now
        driver = source.driver
        while now >= self.next_tick:
            layer.timer()
            self.batches.put(driver.writes[self.sent:])
            self.sent = len(driver.writes)
            self.next_tick += 1 / TICKS_PER_SECOND
        if self.sent > 100000:                   # the driver keeps a log: forget the old part
            del driver.writes[:self.sent]
            self.sent = 0


    def take(self, source):
        """The music (or another source) takes the sound from the car: the notes of the car's driver are keyed off, and the counter of the writes starts from the source's own
        driver (it was the car's, whose log is far longer: the first part of the music was lost)."""
        self.source, self.sent = source, 0
        self.keys_off()

    def keys_off(self):
        if self.process:
            writes = [(ADDRESS, 0xB0 + channel) if port == ADDRESS else (DATA, 0) for channel in range(9) for port in (ADDRESS, DATA)]
            self.batches.put(writes + [(ADDRESS, 0xBD), (DATA, 0)])

    def use_car(self):
        """The car takes the sound from the music: everything its driver has written since the program started goes to the chip."""
        self.source, self.sent = None, 0
        self.keys_off()


def new_driver_and_layer(m, driver=None, option=sound.ON):
    """A sound layer on the memory of a car that has just started, with the option of the sound in force (Ctrl+S: on, low, off);
    the car sounds start unless it is off (C368 left one more stop for it)."""
    driver = driver or AdlibDriver()
    m.data[sound.FLAGS] = 4 | (sound.SOUND_OFF if option == sound.OFF else sound.ENGINE_MUTED if option == sound.LOW else 0)
    m.data[sound.WAITING] = 2 if option == sound.OFF else 1
    layer = sound.SoundLayer(m, driver)
    layer.start_car_sounds()
    return driver, layer
