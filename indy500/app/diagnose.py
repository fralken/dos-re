"""A log of the pauses of the driving program, with the frequency and the temperature of the CPU.

`python3 -m indy500.app.drive --diagnose` writes work/indy500/diagnose-DATE.log: a line each time the loop of the program was
late (the gap between two turns of the loop or the work of one turn longer than a limit), and every few seconds a summary line.
Each line has the time, the gap and the work (ms), the steps of the simulation, and the CPU: frequency (lowest and highest of
the cores, MHz), temperature (highest, degrees) and, in the summary, the share of one core that the program used.
"""
import glob
import threading
import time
from pathlib import Path

GAP_LIMIT, WORK_LIMIT, SUMMARY_EVERY = 0.100, 0.100, 5.0
FREQUENCIES = "/sys/devices/system/cpu/cpu[0-9]*/cpufreq/scaling_cur_freq"
TEMPERATURES = "/sys/class/thermal/thermal_zone*/temp"


def _numbers(pattern):
    values = []
    for path in glob.glob(pattern):
        try:
            values.append(int(Path(path).read_text()))
        except (OSError, ValueError):
            pass
    return values


def cpu_state():
    """(lowest MHz, highest MHz, highest temperature in degrees) of the cores; None where the system does not say."""
    frequencies = _numbers(FREQUENCIES)
    temperatures = _numbers(TEMPERATURES)
    low = min(frequencies) // 1000 if frequencies else None
    high = max(frequencies) // 1000 if frequencies else None
    hot = max(temperatures) / 1000 if temperatures else None
    return low, high, hot


class Diagnostics:
    def __init__(self, folder="work/indy500"):
        Path(folder).mkdir(parents=True, exist_ok=True)
        self.path = Path(folder) / time.strftime("diagnose-%Y%m%d-%H%M%S.log")
        self.file = open(self.path, "w", buffering=1)
        self.started = time.monotonic()
        self.last_start = None
        self.summary_at = self.started + SUMMARY_EVERY
        self.cpu_time, self.wall = time.process_time(), self.started
        self.turns = self.late = 0
        self.worst_gap = self.worst_work = 0.0
        self.steps_before = 0
        self.cpu, self.stop = (None, None, None), threading.Event()
        threading.Thread(target=self._sample, daemon=True).start()
        self.write("# time(s) kind gap(ms) work(ms) steps cpu_MHz(min-max) temperature(C) [load of one core]")

    def write(self, text):
        self.file.write(text + "\n")

    def _sample(self):
        """Read the sensors in a thread: reading them can take a hundred milliseconds, and the log must not cause the pauses it records."""
        while not self.stop.is_set():
            self.cpu = cpu_state()
            self.stop.wait(1.0)

    def _cpu(self):
        low, high, hot = self.cpu
        return f"{low}-{high}MHz {hot}C"

    def turn(self, start, end, steps):
        """Called after each turn of the loop (`start` and `end` of its work, `steps` of the simulation so far)."""
        gap = 0.0 if self.last_start is None else start - self.last_start
        self.last_start = start
        work = end - start
        self.turns += 1
        self.worst_gap, self.worst_work = max(self.worst_gap, gap), max(self.worst_work, work)
        if gap > GAP_LIMIT or work > WORK_LIMIT:
            self.late += 1
            self.write(f"{start - self.started:8.2f} LATE gap {gap * 1000:6.0f} work {work * 1000:6.0f} steps {steps} {self._cpu()}")
        if end >= self.summary_at:
            wall = end - self.wall
            cpu = time.process_time() - self.cpu_time
            self.write(f"{end - self.started:8.2f} SUMMARY turns {self.turns} late {self.late} worst gap {self.worst_gap * 1000:.0f} "
                       f"worst work {self.worst_work * 1000:.0f} steps/s {(steps - self.steps_before) / wall:.1f} "
                       f"{self._cpu()} load {cpu / wall * 100:.0f}%")
            self.summary_at = end + SUMMARY_EVERY
            self.cpu_time, self.wall = time.process_time(), end
            self.turns = self.late = 0
            self.worst_gap = self.worst_work = 0.0
            self.steps_before = steps

    def close(self):
        self.stop.set()
        self.file.close()
