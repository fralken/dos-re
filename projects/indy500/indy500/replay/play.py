"""The playback of the Instant Replay (original 0000:9EAD, A05C and the routines it calls: A623 with A6EE and A731, A75E, A96A, AFAE).

State (data segment): `2E8E` the frame being shown (offset in the ring of the buffer `[2C20]`), `2E90` the oldest frame, `2E92` the newest, `2F4C` the
state of the tape (bit 0 pause, 1 one step, 2 forward fast, 3 backward), `2F4D` toggled by a step, `2F4E` a key was held, `3084` the tape reached an end,
`3085` the replay is over (the rolling line), `2F48` the next log entry and `2F4A` how many were played.
"""
from indy500.gameplay import effects, recording
from indy500.field.behaviour import distance_between
from indy500.replay import cars as cars
from indy500.sound import layer as sound, replay_sound
from indy500.replay import camera as replay_camera
from indy500.core import messages
from indy500.core.fixed_math import WORD

FRAME, OLDEST, NEWEST = 0x2E8E, 0x2E90, 0x2E92
STATE, TOGGLE, HELD, AT_END, OVER = 0x2F4C, 0x2F4D, 0x2F4E, 0x3084, 0x3085
LOG_NEXT, LOG_PLAYED = 0x2F48, 0x2F4A
SPEED, REFERENCE_ALONG, PREVIOUS_ALONG, WHEEL = None, 0x2CAE, 0x2EB6, 0x96FE
STEP = recording.RECORD_BYTES
LAST_FRAME = recording.RING_END
LOG_FIRST, LOG_LAST, LOG_BYTES = recording.LOG_FIRST, recording.LOG_LAST, recording.LOG_BYTES
VIEWS = 0x30AC
FRAME_COUNT, PREVIOUS_ANGLE, TRACK_ANGLE, REDRAW_MARK = 0x9584, 0x2E8C, 0x95CA, 0x9854     # of the game
LOADED, JUST_STARTED, MENU_STATE, MENU_FLAGS = 0x356F, 0x3087, 0x986D, 0x986F          # bytes: a replay file was loaded; the replay has just begun; flags the menus read
VIEW, BEHIND_LATERAL, BEHIND_AHEAD, NEAREST = 0x2F4F, 0x2F50, 0x2F52, 0x2EAA          # the camera views and settings (replay/camera.py)


def start(m):
    """9EAD (without the driver calls and the short tape): the first and the last frame of the tape and the first view."""
    m[FRAME_COUNT] = 0
    m[PREVIOUS_ANGLE] = m[TRACK_ANGLE]
    m.data[REDRAW_MARK] = 1
    newest = (m[recording.WRITE] - STEP) & WORD
    if newest > LAST_FRAME:
        newest = LAST_FRAME
    m[NEWEST] = newest
    m[OLDEST] = m[recording.WRITE] if m[recording.FRAMES] >= 300 else 0
    m[FRAME] = m[OLDEST]
    m[LOG_NEXT] = m[recording.LOG_START]
    if m.data[LOADED] != 1:
        cars.start(m)
    views = 5
    if m[recording.SESSION] == 2:
        views = 6
        for index in range(m[cars.COUNT]):
            entry = cars.ENTRIES + cars.ENTRY_BYTES * index
            if m[entry + cars.ENTRY_RECORD] == m[recording.CAMERA_CAR]:
                m[cars.LEADER_ENTRY] = entry
    m.data[VIEWS], m.data[OVER], m.data[JUST_STARTED] = views, 0, 1
    m.data[STATE] = 1 if m.data[MENU_STATE] & 1 else 0
    m.data[TOGGLE], m.data[VIEW] = 1, 0
    m[BEHIND_LATERAL], m[BEHIND_AHEAD] = 4800, 70
    m[LOG_PLAYED], m[NEAREST] = 0, 0


def skip_logged(m, buffer, frame, stack=None):
    """A6EE: going forward fast, the log entries of the frame that is left behind are passed over; then the effects are moved (C77C)."""
    if m.data[STATE] & 4:
        before = (frame - STEP) & WORD                      # (the original compares with 0 and never takes the wrap)
        position = m[LOG_NEXT]
        while buffer[position] == before:
            position = (position + LOG_BYTES) & WORD
            if position > LOG_LAST:
                position = LOG_FIRST
            m[LOG_NEXT] = position
    if stack is not None:
        effects.update(m, stack)


def rewind_logged(m, buffer, frame):
    """A731: going backward, the log entries of the frame that is left are taken back."""
    position = m[LOG_NEXT]
    while True:
        position -= LOG_BYTES
        if position < LOG_FIRST:
            position = LOG_LAST
        if buffer[position] != frame:
            break
        m[LOG_NEXT] = position


def move(m, buffer, stack=None):
    """A623: one frame of the tape forward, back or still, by the state `2F4C`."""
    state = m.data[STATE]
    m.data[AT_END] = 0
    count, still = 1, False
    if state & 2:
        m.data[AT_END] = 1
        count = m.data[TOGGLE] ^ 1
        m.data[TOGGLE] = count
        still = count == 0
    else:
        if state & 4:
            m.data[AT_END] = 1
            count = 4
        still = bool(state & 1)
    frame = m[FRAME]
    if still:
        m[WHEEL] = 0
        m.data[AT_END] = 1
    elif state & 8:                                            # backward
        m.data[AT_END] = 1
        if frame != m[OLDEST]:
            while True:
                rewind_logged(m, buffer, frame)
                frame = (frame - STEP) & WORD
                if frame > LAST_FRAME:
                    frame = LAST_FRAME
                if frame == m[OLDEST]:
                    break
                count -= 1
                if count == 0:
                    break
    elif frame == m[NEWEST]:                                   # forward, at the newest frame
        m.data[AT_END] = 1
        if m.data[HELD] != 1:
            frame = m[OLDEST]
    else:
        while True:
            frame += STEP
            if frame > LAST_FRAME:
                frame = 0
            skip_logged(m, buffer, frame, stack)
            if frame == m[NEWEST]:
                m.data[AT_END] = 1
                if m.data[HELD] != 1:
                    frame = m[OLDEST]
                break
            count -= 1
            if count == 0:
                break
    if frame == m[OLDEST]:
        m.data[AT_END] = 1
    m[FRAME] = frame


def end_of_tape(m, stack=None):
    """A75E: at the oldest frame the first time the replay ends; the effects are cleared (C765)."""
    if m[FRAME] != m[OLDEST]:
        return
    if m.data[JUST_STARTED] == 1:
        m.data[JUST_STARTED] = 0
        return
    if m.data[STATE] & 1 or m.data[STATE] & 8:
        return
    m.data[OVER] = 1
    m[LOG_NEXT] = m[recording.LOG_START]
    m[LOG_PLAYED] = 0
    effects.reset(m)


def play_effects(m, buffer, stack):
    """A96A: the effects logged for the frame shown, from the entry `2F48` on."""
    position = m[LOG_NEXT]
    frame = m[FRAME]
    while buffer[position] == frame:
        energy, colours, other, closing, lateral, along = (buffer[position + 2 * k] for k in range(1, 7))
        effects.perform(m, stack, along, lateral, closing, other, colours, energy)
        m[LOG_PLAYED] += 1
        position += LOG_BYTES
        if position > LOG_LAST:
            position = LOG_FIRST
        m[LOG_NEXT] = position


def speed(m):
    """AFAE: the wheel word from the movement of the reference car along the lap since the last frame."""
    value = distance_between(m[PREVIOUS_ALONG], m[REFERENCE_ALONG])
    m[WHEEL] = (value & 0xFF) << 8 | (value & 0xFF)


# The keys of A798 are bytes of the keyboard table of the code segment (cs:4C89 + the scan code): bit 7 is a new press (cleared when read), bit 0 a key that is down.
KEYS = {"escape": 0x4C8A, "backspace": 0x4C97, "tab": 0x4C98, "p": 0x4CA2, "ctrl": 0x4CA6, "s": 0x4CA8, "lshift": 0x4CB3, "c": 0x4CB7,
        "comma": 19644, "period": 19645, "rshift": 19647, "space": 19650, "up": 19665, "left": 19668, "right": 19670, "down": 19673}


def change_view(m, step):
    views = m.data[VIEWS]
    m.data[VIEW] = (m.data[VIEW] + step) % views
    m.data[REDRAW_MARK] = 1


def keys(m, pressed, down=(), layer=None):
    """A798: what the keys do. `pressed` are the keys pressed (or repeated) since the last frame, `down` the ones held (Ctrl, the Shifts). Space, Down, Tab: the next
    view (Shift Tab, Backspace, Up: the previous one); Right or full stop: forward (a step if the tape is paused, else fast), Left or comma: backward; P: pause;
    Escape or Ctrl-C: leave (`986F` bit 0 and the wheel word cleared); Ctrl-S: the option of the sound (C368, on `layer`, a sound layer on the memory of the
    tape: by default one without a driver). The sound of the pause (C5B2 and C540 in 3811) is the program's. Returns True if the replay is left."""
    m.data[HELD] = 0
    state = m.data[STATE]
    shifted = bool({"lshift", "rshift"} & set(down))

    def leave():
        m.data[MENU_FLAGS] |= 1
        m[WHEEL] = 0
        return True

    if "p" in pressed:
        m.data[STATE] = (state & ~1) | ((state & 1) ^ 1)
        messages.post(m, messages.PAUSED_EVENT)                                 # A7C0, then the pause of the game (3811): PAUSED blinks
        messages.pause(m)
    elif "c" in pressed and "ctrl" in down:
        return leave()
    elif "s" in pressed and "ctrl" in down:                                      # A7FC
        (layer or sound.SoundLayer(m, sound.NoDriver())).sound_key()
    elif "space" in pressed or "down" in pressed or ("tab" in pressed and not shifted):
        change_view(m, 1)
    elif "tab" in pressed:
        change_view(m, -1)
    elif "period" in pressed or "right" in pressed:
        m.data[HELD] = 1
        m.data[STATE] |= 2 if state & 1 else 4
    elif "comma" in pressed or "left" in pressed:
        m.data[STATE] |= 8 | (2 if state & 1 else 4)
    elif "escape" in pressed:
        return leave()
    elif "backspace" in pressed or "up" in pressed:
        change_view(m, -1)
    return False


def step(m, buffer, stack, pressed=(), down=(), layer=None):
    """A05C (the keys, A798, are the caller's: they set `2F4C`, `2F4E` and the view `2F4F`): the end of the tape, the frame, the cameras."""
    if m.data[OVER]:
        return
    end_of_tape(m, stack)
    m.data[STATE] &= 1
    if keys(m, pressed, down, layer):
        return True
    speed(m)
    m[PREVIOUS_ALONG] = m[REFERENCE_ALONG]
    cars.build(m, buffer)
    play_effects(m, buffer, stack)
    move(m, buffer, stack)
    replay_camera.camera(m)
    cars.nearest(m)
    if not m.data[OVER]:                                         # A086-A08D: the sound of the cars (A0DD)
        try:
            replay_sound.update(m, buffer)
        except (ZeroDivisionError, OverflowError):               # the divide error of the original on a degenerate case
            pass
