"""Compare the rebuilt tyre forces with the original running in Spice86.

Usage: python3 -m indy500.live.live_tyre_forces LOG.jsonl     (Spice86 running INDYU.EXE, MCP on port 8081)

One physics step per second is captured at 26DC and at 2AC0. The rebuild is applied to
the memory read at the entry; the bytes it writes must then match those at the exit. The
breakpoints are removed between samples, so that the game stays playable.
Start it when the car is on track. Ends when the emulator is closed.
"""
from indy500.live import sampler as live
from indy500.physics import tyre_forces as t
from indy500.physics.motion import ACROSS_FORCE, ALONG_FORCE

WORDS = [t.SOUND_COPY, t.DEMAND, t.DEMAND + 2, t.SIGN_ALONG, t.SIGN_ACROSS, t.SHARE_ACROSS,
         t.SHARE_ALONG, t.TILT_A, t.TILT_B]
WORDS += [array + 2 * wheel for wheel in range(4) for array in
          (t.SLIDE_LIMIT, t.SLIDE_AMOUNT, t.GRIP_COPY, ACROSS_FORCE, ALONG_FORCE, t.WORK)]
WRITTEN = {address + i for address in WORDS for i in (0, 1)}
WRITTEN |= {t.SQUEAL, t.SQUEAL_PEAK, t.SQUEAL_STEP}

live.__doc__ = __doc__
live.ENTRY, live.EXIT = 0x26DC, 0x2AC0
live.REBUILD = t.tyre_forces
live.WRITTEN = WRITTEN

if __name__ == "__main__":
    live.main()
