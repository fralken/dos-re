"""Compare the rebuilt sound variables of the engine and of the nearby cars with the original running in Spice86.

Usage: python3 -m indy500.live.live_car_sound LOG.jsonl     (Spice86 running INDYU.EXE with a race on the track, MCP on port 8081)

Samples the routine 3360-3715 (`car_sound.engine_and_nearby`) once a second: at the entry the game's memory is read (the records of the 33 cars, the sound variables), at the
exit the rebuild applied to the first image must give the sound variables of the second. Start it when the race has begun and the cars are near. Ends when the emulator is closed.
"""
from indy500.live import sampler as live
from indy500.sound import car_sound as cs

live.__doc__ = __doc__
live.ENTRY, live.EXIT = 0x3360, 0x3715
live.REBUILD = cs.engine_and_nearby
live.BLOCKS = ((0x3480, 0x20), (0x9580, 0xDC0), (0xA820, 0x80))
live.WRITTEN = set(range(0xA820, 0xA8A0)) | {cs.HEARD_SIDE, cs.HEARD_SIDE + 1, cs.SPEED_BYTE}

if __name__ == "__main__":
    live.main()
