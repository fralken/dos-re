"""Rebuilt logic: preparing the player's car at the start of a session (0000:38A1-3A68).

The position comes from the player's car record: practice, qualifying and race differ in
where it lies, in the speed the car already has, in the temperature of the new tyres and in
whether collisions do damage. Left out: finding the position and the plane coordinates
(7B25, called just before) and the panel opened at the end. Names are interpretations (see
docs/README.md).
"""
from indy500.race import settings as s
from indy500.physics.wheel_slip import REAR_AVERAGE
from indy500.physics.motion import PREVIOUS_YAW_RATE, TOTAL_ACROSS, TOTAL_ALONG
from indy500.physics.suspension import HEIGHT, PITCH, ROLL
from indy500.physics.tyre_forces import BRAKE, REVERSE, WHEEL_ALONG
from indy500.physics.controls import OTHER_AXIS, HOLD_SPEED, INPUT_MODE, PIT_FLAGS, PREVIOUS_HOLD, REDRAW_MARK, STEERING_CENTRING, STEERING_STEP
from indy500.physics.engine import GEAR, RATIO, RATIOS, RPM, SHIFT_UP, THROTTLE, THROTTLE_LIMIT, IDLE_RPM
from indy500.core.fixed_math import SIGN, WORD, polar, signed
from indy500.race.laps import AVERAGE_SPEED, AVERAGE_TEXT, CLOCK_PHASE, CROSSING, CURRENT_TEXT, FLAG_STATE, LAP_STARTED, LAP_TIME, LAPS, LAST_SPEED, LAST_TEXT, PLAYER, PREVIOUS_PIT_FLAGS, SESSION_TIME, SPEED_SUM
from indy500.core.car_state import ALONG_LAP, LATERAL, TRACK_ANGLE
from indy500.track.track import track_direction
from indy500.track.track_limits import LAP_LENGTH
from indy500.core.car_state import DAMAGE_FLAGS, HEADING, SHAKE_A, SHAKE_B, OPTIONS, SPEED, STEERING, VELOCITY_ANGLE, VELOCITY_X, VELOCITY_Y, X_FRACTION, Y_FRACTION, YAW_RATE

RECORD_ALONG, RECORD_LATERAL, RECORD_SPEED = 0x06, 0x08, 0x0C
ALONG_ORIGIN = 6930       # records measure the lap backwards from here
TIME_FACTOR = 16549        # from a distance to the time already spent in the lap
QUALIFYING_RECORD = (6000, 8320, 15000)    # along, lateral, speed (7C95)
PRACTICE_RECORD = (39525, 624, 0)           # in the pit box (seen in play)
COLD_TYRE, WARM_TYRE = 19488, 22048
ENGINE_TEMPERATURE, ENGINE_HEALTH = 0x978C, 0x978E
COLD_ENGINE, FULL_HEALTH = 21376, (0, 150)
FRAME_COUNT = 0x9584
PREVIOUS_FINISHED, SHOWN_CAR = 0x9859, 0x15DC      # byte; the car whose record the camera shows
ANALOGUE_AXIS = 0x9884                             # cleared with the controls
TIMER_LOW, TIMER_HIGH = 0x9867, 0x9869             # a 32-bit value cleared at the start (0xB226 = the game's own start value)


def start_position(m):
    """38A1-393B: place the car and start the clock of the lap."""
    along = (ALONG_ORIGIN - m[PLAYER + RECORD_ALONG]) & WORD
    if along & SIGN:
        along = (along + LAP_LENGTH) & WORD
    m[ALONG_LAP] = along
    m[LATERAL] = signed(m[PLAYER + RECORD_LATERAL]) >> 4
    track_direction(m, m[ALONG_LAP], m[LATERAL])
    m[LAP_TIME] = ((LAP_LENGTH - m[PLAYER + RECORD_ALONG]) & WORD) * TIME_FACTOR >> 16


def reset_timing(m):
    """38CE-3935: the texts and the counters of laps and times."""
    time = m[LAP_TIME]
    for position, base in ((3, 10), (2, 10), (1, 6)):
        if position == 3:
            time //= 10
        time, digit = time // base, time % base
        m.data[CURRENT_TEXT + position] = digit + ord("0")
    m.data[CURRENT_TEXT] = (time + ord("0")) & 0xFF
    for text in (LAST_TEXT, AVERAGE_TEXT):
        m.data[text:text + 5] = b"00000"
    for address in (SPEED_SUM, SPEED_SUM + 2, LAST_SPEED, AVERAGE_SPEED, LAPS,
                    SESSION_TIME, SESSION_TIME + 2):
        m[address] = 0


def reset_motion(m):
    """393C-39A8: speed along the track, everything else at rest."""
    angle = m[TRACK_ANGLE]
    speed = m[PLAYER + RECORD_SPEED]
    for address in (SPEED, REAR_AVERAGE, WHEEL_ALONG + 6, WHEEL_ALONG + 4):     # the car and the wheels 3 and 2
        m[address] = speed
    m[HEADING] = m[VELOCITY_ANGLE] = angle
    x, y_ = polar(speed, angle)
    m[VELOCITY_X], m[VELOCITY_Y] = x, -y_
    m.data[CLOCK_PHASE] = 15
    m.data[LAP_STARTED] = 0
    m.data[CROSSING] = 0xFF
    m.data[X_FRACTION] = m.data[Y_FRACTION] = 0
    for address in (YAW_RATE, PREVIOUS_YAW_RATE, SHAKE_A, SHAKE_B, TOTAL_ALONG, TOTAL_ACROSS, ROLL, PITCH,
                    *(HEIGHT + 2 * wheel for wheel in range(4)), REVERSE, THROTTLE):
        m[address] = 0
    m[THROTTLE_LIMIT] = WORD


def reset_controls(m):
    """39A8-39EA: controls, flags and the damage option of the session."""
    for address in (BRAKE, STEERING, HOLD_SPEED, PREVIOUS_HOLD, STEERING_CENTRING, SHOWN_CAR):
        m[address] = 0
    m[STEERING_STEP] = 100
    m[INPUT_MODE] = 1
    m.data[PREVIOUS_FINISHED] = 0
    m.data[FLAG_STATE] = 0x11
    if m[s.SESSION] == s.QUALIFYING:
        m.data[OPTIONS] = 2
    if m[s.SESSION] == s.PRACTICE:
        m.data[OPTIONS] = 0
        m.data[FLAG_STATE] = 1


def choose_gear(m):
    """39EB-3A1D: the gear and engine speed that fit the starting speed."""
    for gear in range(4):
        rpm = m[RATIOS + 2 * gear] * m[REAR_AVERAGE] >> 16
        if rpm < m[SHIFT_UP]:
            break
    m[RATIO] = m[RATIOS + 2 * gear]
    m[GEAR] = gear
    m[RPM] = max(rpm, IDLE_RPM)


def fresh_car(m):
    """3A24-3A68: a healthy engine, fuel to the setting and four new tyres."""
    m[ENGINE_TEMPERATURE] = COLD_ENGINE
    m.data[DAMAGE_FLAGS] &= 0xCF
    m[ENGINE_HEALTH], m[ENGINE_HEALTH + 2] = FULL_HEALTH
    s.apply_fuel(m)
    m[s.TYRE_START] = COLD_TYRE if m[s.SESSION] == s.PRACTICE else WARM_TYRE
    for wheel in (0, 1, 2, 3):
        s.new_tyre(m, wheel)
    m[s.TYRE_START] = COLD_TYRE
    m.data[REDRAW_MARK] = 0xFF
    m[ANALOGUE_AXIS], m[OTHER_AXIS] = 0, 200
    m[TIMER_LOW], m[TIMER_HIGH] = 0xB226, 0


def start_session(m):
    """38A1-3A68 with the earlier clearing of the pit flags and of the frame count."""
    m.data[PREVIOUS_PIT_FLAGS] = m.data[PIT_FLAGS] = 0
    m[FRAME_COUNT] = 0
    start_session_from_position(m)


def start_session_from_position(m):
    """38A1-3A68: the start of a session from the starting position: the position, the timing, the motion, the controls, the gear and a
    fresh car."""
    start_position(m)
    reset_timing(m)
    reset_motion(m)
    reset_controls(m)
    choose_gear(m)
    fresh_car(m)
