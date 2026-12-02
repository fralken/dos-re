"""Compare the rebuilt suspension with the original running in Spice86.

Usage: python3 -m indy500.live.live_suspension LOG.jsonl     (Spice86 running INDYU.EXE, MCP on port 8081)

Samples one physics step per second between 1D1E and 2142, like live_tyre_forces.py, which
provides the sampling loop. Start it when the car is on track. Ends when the emulator is
closed.
"""
from indy500.live import live_tyre_forces as live
from indy500.sim import suspension as q
from indy500.sim import tyre_forces as t
from indy500.sim import wall_response as w

WORDS = [q.BUMP_PHASE, q.ROLL, q.PITCH, q.FRONT_ROLL, q.REAR_ROLL, q.LEFT_PITCH,
         q.RIGHT_PITCH, q.TILT_ROLL, q.TILT_PITCH]
WORDS += [total for total, _ in q.CHANGE_SUMS]
WORDS += [array + 2 * wheel for wheel in range(4) for array in
          (q.WHEEL_ALONG_LAP, q.WHEEL_LATERAL, t.SLIDE_LIMIT, t.ROLLING_RESISTANCE,
           q.HEIGHT, q.HEIGHT_CHANGE, q.BASE_LOAD, q.WHEEL_ANGLE)]
WORDS += list(t.LOAD)

live.__doc__ = __doc__
live.ENTRY, live.EXIT = 0x1D1E, 0x2142
live.BLOCKS = ((0x9580, 0x300), (0xA870, 0x20), (q.BUMP_TABLE, 0x200))
live.MAX_CYCLES = 8000
live.REBUILD = q.suspension
live.WRITTEN = {address + i for address in WORDS for i in (0, 1)}
live.WRITTEN |= {t.SURFACE_FLAGS, q.GAUGE, q.GAUGE + 1}

if __name__ == "__main__":
    live.main()
