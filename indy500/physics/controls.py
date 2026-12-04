"""Rebuilt logic: steering, pedals, speed hold and reverse (original 0000:1297-14C8).

Turns the keys held down, or the analogue inputs already read by the game, into the steering
angle and the throttle and brake values. It works on game variables in the data segment, so
it is rebuilt as a function on a 64 KB data image; the keys come from the key table in the
code segment and are passed as a set of scancodes. Names are interpretations (see
docs/indy500/notes.md).
"""
from indy500.core.fixed_math import signed
from indy500.physics.tyre_forces import BRAKE, REVERSE, absolute, apply_sign
from indy500.physics.engine import THROTTLE
from indy500.physics.wall_response import DAMAGE_FLAGS, SPEED, STEERING
from indy500.physics.wheel_slip import STEERING_CENTRING, STEERING_STEP

# Keys, by scancode. The game keeps one byte per scancode at CS:4C89; bit 0 means held.
KEY_TABLE = 0x4C89
LEFT_KEYS = {0x4B, 0x1E}                    # left arrow, A
RIGHT_KEYS = {0x4D, 0x20}                   # right arrow, D
THROTTLE_KEYS = {0x48, 0x11, 0x31}          # up arrow, W, N
BRAKE_KEYS = {0x4C, 0x30}                   # keypad 5, B
S_KEY, CTRL_KEY = 0x1F, 0x1D                # S brakes unless Ctrl is held
HOLD_KEY = 0x2E                             # C
REVERSE_KEYS = {0x50, 0x2D}                 # down arrow, X

INPUT_MODE = 0x982D                         # 1 keys, 2 and 3 analogue
KEYS_MODE, SECOND_MODE, THIRD_MODE = 1, 2, 3
STEERING_AXIS, PEDAL_AXIS, OTHER_AXIS = 0x9889, 0x988B, 0x9886
BUTTONS_A, BUTTONS_B = 0x9888, 0x9891       # bytes
HOLD_SPEED, PREVIOUS_HOLD = 0x983D, 0x983F  # 0 = off
PIT_FLAGS, REDRAW_MARK = 0x9855, 0x9854     # bytes; flag bit 0: standing in the pit box
STEERING_LIMIT = 0xC80
HOLD_MARGIN = 0x28
PEDAL_PRESS, PEDAL_RELEASE, PEDAL_FULL = 0x4000, 0x2000, 0xE000
HOLD_RISE, HOLD_FALL, HOLD_CEILING = 0x800, 0x400, 0xC400
NO_DRIVE = 0x20
PIT_BOARD = ("panel", 0x45)                 # call of 3B89: show the pit board
HOLD_OFF_EVENT, HOLD_ON_EVENT = ("event", 4), ("event", 8)     # calls of 4F52


def sign_mask(value):
    return 0xFFFF if value & 0x8000 else 0


def steering(m, keys):
    """1297-1336: new steering angle, positive to the left."""
    angle = m[STEERING]
    for held, direction in ((keys & LEFT_KEYS, 1), (keys & RIGHT_KEYS, -1)):
        if held:
            angle = (angle + direction * m[STEERING_STEP]) & 0xFFFF
            m[INPUT_MODE] = KEYS_MODE
    if m[INPUT_MODE] == KEYS_MODE:              # the wheel returns toward the centre
        left = (absolute(angle) - m[STEERING_CENTRING]) & 0xFFFF
        angle = apply_sign(0 if left & 0x8000 else left, sign_mask(angle))
    elif m[INPUT_MODE] == SECOND_MODE:          # square response to the axis
        axis = m[STEERING_AXIS]
        part = ((signed(axis) ** 2 & 0xFFFF) * 10000) >> 16
        angle = apply_sign(-part & 0xFFFF, sign_mask(axis))
    else:                                       # square response to the angle itself
        angle = apply_sign((signed(angle) ** 2 >> 6) & 0xFFFF, sign_mask(angle))
    size = min(absolute(angle), STEERING_LIMIT)
    m[STEERING] = apply_sign(size, sign_mask(angle))


def speed_hold(m, keys):
    """1337-1388: the hold key stores a speed; the pedals then follow it."""
    if HOLD_KEY in keys:
        wanted = signed(m[HOLD_SPEED] or m[SPEED]) + HOLD_MARGIN
        m[HOLD_SPEED] = min(wanted, 0x7FFF)
    if not m[HOLD_SPEED]:
        return
    m[BRAKE] = 0
    if not (m[HOLD_SPEED] - m[SPEED]) & 0x8000:
        m.add(THROTTLE, HOLD_RISE)
        m[THROTTLE] = min(m[THROTTLE], HOLD_CEILING)
    m[THROTTLE] = max(m[THROTTLE] - HOLD_FALL, 0)


def press(m, pedal):
    value = m[pedal] + PEDAL_PRESS
    m[pedal] = PEDAL_FULL if value > 0xFFFF else value


def release(m, pedal):
    m[pedal] = max(m[pedal] - PEDAL_RELEASE, 0)


def pedals(m, keys):
    """1389-1461: throttle and brake rise and fall in steps. The brake wins."""
    braking = bool(keys & BRAKE_KEYS or (S_KEY in keys and CTRL_KEY not in keys)
                   or m.data[BUTTONS_A] & 1)
    if not braking and m.data[BUTTONS_B] & 2:
        m[INPUT_MODE] = SECOND_MODE
        braking = True
    if braking:
        events = []
        m[HOLD_SPEED] = m[THROTTLE] = 0
        press(m, BRAKE)
        if m.data[PIT_FLAGS] & 1:
            events.append(PIT_BOARD)
            m.data[REDRAW_MARK] = 0xFF
        release(m, BRAKE)
        return events
    release(m, BRAKE)
    accelerating = bool(keys & THROTTLE_KEYS or m.data[BUTTONS_A] & 2)
    if not accelerating and m.data[BUTTONS_B] & 1:
        m[INPUT_MODE] = SECOND_MODE
        accelerating = True
    if accelerating:
        m[HOLD_SPEED] = m[BRAKE] = 0
        press(m, THROTTLE)
    if not m[HOLD_SPEED]:
        release(m, THROTTLE)
    return []


def reverse(m, keys):
    """1462-14A7: with both pedals at rest, a reverse input pushes the car backwards."""
    m[REVERSE] = 0
    if m[THROTTLE] | m[BRAKE] or m.data[DAMAGE_FLAGS] & NO_DRIVE:
        return
    if (keys & REVERSE_KEYS or signed(m[PEDAL_AXIS]) > 0x58
            or signed(m[OTHER_AXIS]) >= 0x172 and m[INPUT_MODE] == THIRD_MODE):
        m[HOLD_SPEED] = 0
        m[REVERSE] = 0xFFFF


def hold_change(m):
    """14A8-14C8: report when the speed hold starts or stops."""
    now, before = m[HOLD_SPEED], m[PREVIOUS_HOLD]
    m[PREVIOUS_HOLD] = now
    if bool(now) == bool(before):
        return []
    return [HOLD_ON_EVENT if now else HOLD_OFF_EVENT]


def controls(m, keys):
    """Run one step with the given keys held; return the calls the original makes."""
    steering(m, keys)
    speed_hold(m, keys)
    events = pedals(m, keys)
    reverse(m, keys)
    return events + hold_change(m)
