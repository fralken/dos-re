"""Compare the rebuilt tyres with the original running in Spice86.

Usage: python3 -m indy500.live.live_tyres LOG.jsonl     (Spice86 running INDYU.EXE, MCP on port 8081)

Samples about two physics steps per second between 1646 and 1D1E, like
sampler.py, which provides the sampling loop. The slow parts run only every 10 and
40 steps, so it samples more often than the other checkers. Start it when the car is on
track. Ends when the emulator is closed.
"""
from indy500.core import car_state
from indy500.live import sampler as live
from indy500.physics import tyre_forces as t
from indy500.physics import tyres as y

WORDS = [y.HEAT, y.CAMBER_HEAT, y.PRESSURE_HEAT]
WORDS += [array + 2 * wheel for wheel in range(4)
          for array in (t.SLIDE_LIMIT, t.ROLLING_RESISTANCE)]
WORDS += [car_state.tyre_field(wheel, field) for wheel in range(4) for field in
          (y.WEAR, y.WEAR + 2, y.HEAT_COUNTER, y.PRESSURE_COUNTER, y.TEMPERATURE_GRIP,
           y.RESISTANCE, y.PRESSURE, y.PRESSURE_ERROR, *y.TEMPERATURES)]

live.__doc__ = __doc__
live.ENTRY, live.EXIT = 0x1646, 0x1D1E
live.BLOCKS = ((0x9580, 0x300), (0xA870, 0x20))
live.MAX_CYCLES = 8000
live.INTERVAL = 0.5
live.REBUILD = y.tyres
WRITTEN = live.WRITTEN = {address + i for address in WORDS for i in (0, 1)}
live.WRITTEN |= {car_state.DAMAGE_FLAGS, y.BLOWOUT_MARK}

if __name__ == "__main__":
    live.main()
