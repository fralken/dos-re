"""Compare the rebuilt wheel slip and brakes with the original running in Spice86.

Usage: python3 -m indy500.live.live_wheel_slip LOG.jsonl     (Spice86 running INDYU.EXE, MCP on port 8081)

Samples one physics step per second between 2142 and 2452, like live_tyre_forces.py, which
provides the sampling loop. Start it when the car is on track. Ends when the emulator is
closed.
"""
import sys

from indy500.live import live_tyre_forces as live
from indy500.sim import tyre_forces as t
from indy500.sim import wheel_slip as s

WORDS = [t.SOUND_SOURCE, s.STOP_FACTOR, s.WHEEL_LIMIT, s.ALONG, s.ACROSS, s.REAR_AVERAGE,
         s.FRONT_SPEED, s.STEERING_CENTRING, s.STEERING_STEP, t.REAR_BRAKE, t.DEMAND + 4, t.DEMAND + 6]
WORDS += [array + 2 * wheel for wheel in range(4) for array in
          (t.VELOCITY_ANGLE, t.WHEEL_SPEED, t.GRIP, t.BRAKE_FORCE, t.WHEEL_ALONG,
           t.WHEEL_ACROSS, t.ROLLING_RESISTANCE)]

live.__doc__ = __doc__
live.ENTRY, live.EXIT = 0x2142, 0x2452
live.BLOCKS = ((0x9580, 0x300), (0xA870, 0x20), (s.GRIP_CURVE, 0x90))
live.MAX_CYCLES = 8000
live.REBUILD = s.wheel_slip
live.WRITTEN = {address + i for address in WORDS for i in (0, 1)}
live.WRITTEN |= {t.SQUEAL, t.SQUEAL_PEAK, s.SLIP_SOUND}

if __name__ == "__main__":
    live.main()
