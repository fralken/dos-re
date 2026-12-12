"""The demo of the opening as the replay shows it: the cameras of the Instant Replay on the race that `engine/demo.py` records (original 0AB0F and the replay step
0A05C without the keys: the frame shown is always the newest one of the tape)."""
from indy500.gameplay import effects, recording
from indy500.replay import camera, cars, play
from indy500.core.fixed_math import WORD

LEADER_ENTRY, SPEED_SETTING, DISTANCE = 0x2EBA, 0x2F50, 0x2F52
REDRAW_MARK = 0x9854


def start(m):
    """AB0F with AA7E: an entry of the replay for each car, the camera of the first section."""
    cars.start(m)
    m[LEADER_ENTRY] = cars.ENTRIES
    m[SPEED_SETTING], m[DISTANCE] = 4800, 70
    m.data[REDRAW_MARK] = 1
    m[play.LOG_NEXT], m[play.LOG_PLAYED] = m[recording.LOG_START], 0
    m[cars.NEAREST] = 0


def frame(m, buffer, stack):
    """The replay step for the frame that was just recorded: the cars of the newest frame of the tape, then the camera of the view `2F4F`."""
    newest = (m[recording.WRITE] - play.STEP) & WORD
    m[play.NEWEST] = m[cars.FRAME] = min(newest, play.LAST_FRAME)
    play.speed(m)
    m[play.PREVIOUS_ALONG] = m[play.REFERENCE_ALONG]
    cars.build(m, buffer)
    play.play_effects(m, buffer, stack)                         # the sparks, the debris and the crash logged for this frame (A96A)
    effects.update(m, stack)                                    # and the effects of the earlier frames move (C77C)
    camera.camera(m)
    cars.nearest(m)
