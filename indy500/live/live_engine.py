"""Compare the rebuilt engine code with the original running in Spice86.

Usage: python3 -m indy500.live.live_engine LOG.jsonl     (Spice86 running INDYU.EXE, MCP on port 8081)

Samples one physics step per second between 2452 and 26DC, like live_tyre_forces.py, which
provides the sampling loop. Start it when the car is on track. Ends when the emulator is
closed. The part that runs once every 15 steps is captured in about one sample in 15.
"""
from indy500.physics import engine as e
from indy500.live import sampler as live
from indy500.physics import tyre_forces as t
from indy500.physics.motion import MASS
from indy500.physics.wall_response import DAMAGE_FLAGS

WORDS = [e.RPM, e.GEAR, e.RATIO, e.BOOST_SMOOTHED, e.MIXTURE_TARGET, e.MIXTURE,
         t.DRIVE_PEDAL, e.SHARE_LEFT, e.SHARE_RIGHT, t.DEMAND, t.DEMAND + 2, e.SLOW_COUNTER,
         e.FLOW, e.FUEL, e.FUEL + 2, MASS, e.TEMPERATURE, e.HEALTH, e.HEALTH + 2]

live.__doc__ = __doc__
live.ENTRY, live.EXIT = 0x2452, 0x26DC
live.REBUILD = e.engine
WRITTEN = live.WRITTEN = {address + i for address in WORDS for i in (0, 1)}
live.WRITTEN |= {e.WARNING, DAMAGE_FLAGS, e.FAILURE_MARK}

if __name__ == "__main__":
    live.main()
