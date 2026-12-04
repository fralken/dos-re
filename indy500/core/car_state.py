"""The variables of the player's car in the data segment of the game, with the addresses that every part of the rebuild uses: the position, the velocity, the heading,
the damage and options flags, the position on the track. (Names are interpretations: see docs/indy500/notes.md.)"""
TRACK_ANGLE, ALONG_LAP, LATERAL = 0x95CA, 0x9592, 0x9594
MOVE_X, MOVE_Y = 0x95E6, 0x95E8
IMPACT = 0x95F6
X_FRACTION, X, Y_FRACTION, Y = 0x95F8, 0x95F9, 0x95FB, 0x95FC
VELOCITY_X, VELOCITY_Y = 0x95FE, 0x9600
SPEED, VELOCITY_ANGLE, HEADING, YAW_RATE = 0x9602, 0x9604, 0x9606, 0x9608
SHAKE_A, SHAKE_B = 0x960C, 0x960E
DAMAGE_FLAGS, OPTIONS, STEERING = 0x9853, 0x985B, 0x9598
DAMAGE_ENABLED = 0x02
