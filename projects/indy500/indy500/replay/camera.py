"""The cameras of the Instant Replay (original 0000:ACBE and the programs it calls, AE61, B0B1).

The view `2F4F` chooses a program: 0 In Car (ACF2), 1 Behind (AD1E), 2 Track (AD90), 3 TV (AD63), 4 Sky (AE28), 5 Leader or Crash (AD78). They set a target (a
place on the lap `2E9A` and a lateral place `2E9C`, a direction `2E9E`) and three flags (`2EA4` look at the car, `2EA6` follow the slope of the road, `2EA8`
look up at the car from the height), then AE61 turns them into the record of the camera at `2E78`: the flag, x, y, z, heading, pitch, roll, along, lateral
and direction of the road, which 9F9C copies to `9540` for the scene.

The reference car is the first entry of the cars of the replay (`2CA6`: along `2CAE`, lateral `2CB0`, direction `2CB2`).
"""
from indy500.render3d.camera import product
from indy500.core import fixed_math as f
from indy500.track import plane, track
from indy500.core.fixed_math import SIGN, WORD, signed

REFERENCE, TARGET_ALONG, TARGET_LATERAL, TARGET_DIRECTION = 0x2CAE, 0x2E9A, 0x2E9C, 0x2E9E
LOOK, SLOPE, UP = 0x2EA4, 0x2EA6, 0x2EA8
OFFSET_PITCH, OFFSET_ROLL = 0x2EA0, 0x2EA2
VIEW, LEADER_CAR = 0x2F4F, 0x2EBA
BEHIND_LATERAL, BEHIND_AHEAD = 0x2F50, 0x2F52
LAP, LAP_START = 39600, 6930
TRACK_POINTS = 0x3006
CAMERA = 0x2E78
WHEEL = 0x96FE
NEW_X, NEW_Y, NEW_HEIGHT, NEW_DIRECTION = 0x2F62, 0x2F64, 0x2F66, 0x2F68        # the position the camera has just been given, in the plane
PREVIOUS_X, PREVIOUS_Y, PREVIOUS_HEIGHT = 0x2E7A, 0x2E7C, 0x2E7E            # the position of the frame before
CAMERA_ROLL, CAMERA_PITCH, CAMERA_DIRECTION = 0x2E82, 0x2E84, 0x2E80         # the angles of the camera record
CAMERA_ALONG, CAMERA_LATERAL, ROAD_DIRECTION = 0x2E86, 0x2E88, 0x2E8A
LAST_ALONG, LAST_LATERAL, LAST_ROLL, LAST_DIRECTION = 0x2EAE, 0x2EB0, 0x2EB2, 0x2EB4   # kept from the frame before (the speed of the picture is the change)
TRACK_ANGLE, ACROSS_SLOPE, ALONG_SLOPE = 0x95CA, 0x95CE, 0x95CC


def plane_position(m, along, lateral):
    """B0B1: the place on the plane of a place on the lap, in `2F62`-`2F68` (x, y, height, direction of the road)."""
    saved = [m[a] for a in (plane.X, plane.Y, plane.HEIGHT, plane.DIRECTION)]
    plane.track_to_plane(m, along, lateral)
    m[NEW_X], m[NEW_Y], m[NEW_HEIGHT], m[NEW_DIRECTION] = m[plane.X], m[plane.Y], m[plane.HEIGHT], m[plane.DIRECTION]
    for address, value in zip((plane.X, plane.Y, plane.HEIGHT, plane.DIRECTION), saved):
        m[address] = value


def lap_coordinate(along):
    """SUB 1B12h, NEG, and the lap added when negative: the place on the lap as the track routines count it."""
    value = (-((along - LAP_START) & WORD)) & WORD
    return (value + LAP) & WORD if value & SIGN else value


def finish(m):
    """AE61."""
    plane_position(m, m[TARGET_ALONG], m[TARGET_LATERAL])
    m[PREVIOUS_X], m[PREVIOUS_Y], m[PREVIOUS_HEIGHT] = m[NEW_X], m[NEW_Y], m[NEW_HEIGHT]
    if m[UP] == 1:
        m[PREVIOUS_HEIGHT] = (m[PREVIOUS_HEIGHT] + 400) & WORD
    m[ROAD_DIRECTION] = m[NEW_DIRECTION]
    lateral = (signed(m[TARGET_LATERAL]) >> 4) & WORD
    m[CAMERA_LATERAL] = lateral
    m[CAMERA_ALONG] = along = lap_coordinate(m[TARGET_ALONG])
    track.track_direction(m, along, lateral)
    if m[LOOK] != 1:
        m[TARGET_DIRECTION] = (m[TARGET_DIRECTION] + m[TRACK_ANGLE]) & WORD
        m[OFFSET_ROLL] = 0
    m[OFFSET_PITCH] = m[CAMERA_PITCH] = m[CAMERA_ROLL] = 0
    if m[LOOK] == 1:
        direction = m[TRACK_ANGLE]
        plane_position(m, m[LAST_ALONG], m[LAST_LATERAL])
        dx, dy = (m[NEW_X] - m[PREVIOUS_X]) & WORD, (m[NEW_Y] - m[PREVIOUS_Y]) & WORD
        heading = f.angle_of(dx, dy)
        m[LAST_DIRECTION] = m[TARGET_DIRECTION]
        m[TARGET_DIRECTION] = heading
        pitch = 0
        if m[UP]:
            distance = f.length(dx, dy)
            pitch = f.angle_of(distance, (-(m[NEW_HEIGHT] - m[PREVIOUS_HEIGHT])) & WORD)
            half = signed(pitch) >> 1
            pitch = (half + (half >> 1)) & WORD
        m[LAST_ROLL] = m[OFFSET_ROLL]
        m[OFFSET_ROLL] = pitch
        m[TRACK_ANGLE] = direction
    if m[SLOPE] == 1:
        cosine, sine = f.cos_sin((m[TARGET_DIRECTION] - m[TRACK_ANGLE]) & WORD)
        sine = (-sine) & WORD
        across, slope = m[ACROSS_SLOPE], m[ALONG_SLOPE]
        m[CAMERA_PITCH] = (product(across, cosine) + product((-signed(slope)) & WORD, sine)) & WORD
        m[CAMERA_ROLL] = (product(slope, cosine) + product(across, sine)) & WORD
    m[CAMERA_DIRECTION] = m[TARGET_DIRECTION]
    m[CAMERA_PITCH] = (m[CAMERA_PITCH] + m[OFFSET_PITCH]) & WORD
    m[CAMERA_ROLL] = (m[CAMERA_ROLL] + m[OFFSET_ROLL]) & WORD


def abs16(value):
    value = signed(value & WORD)
    return abs(value) & WORD


def in_car(m):                                                   # ACF2
    m[TARGET_ALONG], m[TARGET_LATERAL], m[TARGET_DIRECTION] = m[REFERENCE], m[REFERENCE + 2], m[REFERENCE + 4]
    m[LOOK], m[SLOPE], m[UP] = 0, 1, 0
    finish(m)


def behind(m):                                                   # AD1E
    along, lateral = m[REFERENCE], m[REFERENCE + 2]
    m[LAST_ALONG], m[LAST_LATERAL] = along, lateral
    along = (along + m[BEHIND_AHEAD]) & WORD
    if along >= 0x9AAF:
        along -= 0x9AAF
    m[TARGET_ALONG] = along
    m[TARGET_LATERAL] = ((signed((lateral - m[BEHIND_LATERAL]) & WORD) >> 2) + m[BEHIND_LATERAL]) & WORD
    m[LOOK], m[SLOPE], m[UP] = 1, 1, 0
    finish(m)


def track_camera(m, along, lateral):                             # ADA3
    """A fixed camera by the track: the table of 6-byte records `3006` (limit, along, lateral) chooses the place for this part of the lap; the
    wheel word `96FE` that the sound and the colours of the tyres follow is the speed of the picture."""
    m[LAST_ALONG], m[LAST_LATERAL] = along, lateral
    value = lap_coordinate(along)
    address = TRACK_POINTS
    while True:
        address += 6
        if value <= m[address]:
            break
    if m[address + 2] == 6750 and lateral <= 4800:
        along, lateral = (4000, 4640) if value <= 6000 else (6750, 4640)
    else:
        along, lateral = m[address + 2], m[address + 4]
    m[TARGET_ALONG], m[TARGET_LATERAL] = lap_coordinate(along), lateral
    m[LOOK] = 1
    finish(m)
    m[WHEEL] = (((abs16(m[OFFSET_ROLL] - m[LAST_ROLL]) << 1) & WORD)
                + ((abs16(m[TARGET_DIRECTION] - m[LAST_DIRECTION]) << 2) & WORD)) & WORD


def tv(m):                                                       # AD63
    m[UP], m[SLOPE] = 1, 0
    track_camera(m, m[REFERENCE], m[REFERENCE + 2])


def leader(m):                                                   # AD78
    car = m[LEADER_CAR]
    m[UP], m[SLOPE] = 1, 0
    track_camera(m, m[car + 8], m[car + 10])


def track_view(m):                                               # AD90
    m[UP], m[SLOPE] = 0, 1
    track_camera(m, m[REFERENCE], m[REFERENCE + 2])


def sky(m):                                                      # AE28
    along, lateral = m[REFERENCE], m[REFERENCE + 2]
    m[LAST_ALONG], m[LAST_LATERAL] = along, lateral
    along = (along + 280) & WORD
    if along >= 0x9AAF:
        along -= 0x9AAF
    m[TARGET_ALONG], m[TARGET_LATERAL] = along, 4800
    m[LOOK], m[SLOPE], m[UP] = 1, 0, 1
    finish(m)


PROGRAMS = (in_car, behind, track_view, tv, sky, leader)


def camera(m):
    """ACBE: the camera of the view `2F4F`."""
    view = m.data[VIEW]
    if view < len(PROGRAMS):
        PROGRAMS[view](m)
