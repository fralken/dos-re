"""The variables of the player's car in the data segment of the game, with the addresses that every part of the rebuild uses: the position, the velocity, the heading,
the damage and options flags, the position on the track. (Names are interpretations: see docs/README.md.)"""
TRACK_ANGLE, ALONG_LAP, LATERAL = 0x95CA, 0x9592, 0x9594
MOVE_X, MOVE_Y = 0x95E6, 0x95E8
IMPACT = 0x95F6
X_FRACTION, X, Y_FRACTION, Y = 0x95F8, 0x95F9, 0x95FB, 0x95FC
VELOCITY_X, VELOCITY_Y = 0x95FE, 0x9600
SPEED, VELOCITY_ANGLE, HEADING, YAW_RATE = 0x9602, 0x9604, 0x9606, 0x9608
SHAKE_A, SHAKE_B = 0x960C, 0x960E
DAMAGE_FLAGS, OPTIONS, STEERING = 0x9853, 0x985B, 0x9598
DAMAGE_ENABLED = 0x02

# The wheels, in the order of the game: rear left, rear right, front left, front right.
REAR_LEFT, REAR_RIGHT, FRONT_LEFT, FRONT_RIGHT = 0, 1, 2, 3
TYRE_RECORDS, TYRE_RECORD_BYTES = 0x964A, 0x24      # one record for each wheel (physics/tyres.py names the fields)


def tyre_field(wheel, field):
    """The address of a field of the record of a tyre."""
    return TYRE_RECORDS + TYRE_RECORD_BYTES * wheel + field


# The settings that the keys change (race/settings.py) and the setup bar shows (render3d/setup_bar.py).
FRONT_WING_SETTING, REAR_WING_SETTING = 0x9630, 0x962C
SHOCK_SETTINGS = (0x9807, 0x980C, 0x97FB, 0x9800)            # by wheel
CAMBER_SETTINGS = (0x97ED, 0x97F1, 0x97F5, 0x97F9)           # by wheel; the angle applied is the word before (physics/suspension.WHEEL_ANGLE_BASE)
