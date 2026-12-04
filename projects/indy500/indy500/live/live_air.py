"""Compare the rebuilt weight, slope and air forces with the original running in Spice86.

Usage: python3 -m indy500.live.live_air LOG.jsonl     (Spice86 running INDYU.EXE, MCP on port 8081)

Samples one physics step every two seconds between 14C9 and 1646, like
sampler.py, which provides the sampling loop. Sampling is sparse because key
releases may be lost while the emulator is paused. Start it when the car is on track. Ends
when the emulator is closed.
"""
from indy500.core import car_state
from indy500.physics import air as a
from indy500.live import sampler as live
from indy500.physics import suspension as q
from indy500.physics import tyre_forces as t

WORDS = [a.PULL_ACROSS, a.PULL_ALONG, a.WEIGHT, a.AIR_SPEED, a.AIR_ANGLE, a.DRAG,
         car_state.VELOCITY_X, car_state.VELOCITY_Y, car_state.YAW_RATE]
WORDS += [array + 2 * wheel for wheel in range(4) for array in (q.BASE_LOAD, t.SLIDE_LIMIT)]

live.__doc__ = __doc__
live.ENTRY, live.EXIT = 0x14C9, 0x1646
live.BLOCKS = ((0x9580, 0x300), (0xA870, 0x20))
live.MAX_CYCLES = 8000
live.INTERVAL = 2.0
live.REBUILD = a.air_and_slope
WRITTEN = live.WRITTEN = {address + i for address in WORDS for i in (0, 1)}

if __name__ == "__main__":
    live.main()
