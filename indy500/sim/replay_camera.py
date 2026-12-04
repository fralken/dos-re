"""The cameras of the Instant Replay (original 0000:ACBE and the programs it calls, AE61, B0B1).

The view `2F4F` chooses a program: 0 In Car (ACF2), 1 Behind (AD1E), 2 Track (AD90), 3 TV (AD63), 4 Sky (AE28), 5 Leader or Crash (AD78). They set a target (a
place on the lap `2E9A` and a lateral place `2E9C`, a direction `2E9E`) and three flags (`2EA4` look at the car, `2EA6` follow the slope of the road, `2EA8`
look up at the car from the height), then AE61 turns them into the record of the camera at `2E78`: the flag, x, y, z, heading, pitch, roll, along, lateral
and direction of the road, which 9F9C copies to `9540` for the scene.

The reference car is the first entry of the cars of the replay (`2CA6`: along `2CAE`, lateral `2CB0`, direction `2CB2`).
"""
from indy500.core import fixed_math as f
from indy500.track import plane, track
from indy500.sim import scene
from indy500.core.fixed_math import signed

REFERENCE, TARGET_ALONG, TARGET_LATERAL, TARGET_DIRECTION = 0x2CAE, 0x2E9A, 0x2E9C, 0x2E9E
LOOK, SLOPE, UP = 0x2EA4, 0x2EA6, 0x2EA8
OFFSET_PITCH, OFFSET_ROLL = 0x2EA0, 0x2EA2
VIEW, LEADER_CAR = 0x2F4F, 0x2EBA
BEHIND_LATERAL, BEHIND_AHEAD = 0x2F50, 0x2F52
LAP, LAP_START = 0x9AB0, 0x1B12
TRACK_POINTS = 0x3006
CAMERA = 0x2E78
WHEEL = 0x96FE


def plane_position(m, along, lateral):
    """B0B1: the place on the plane of a place on the lap, in `2F62`-`2F68` (x, y, height, direction of the road)."""
    saved = [m[a] for a in (plane.X, plane.Y, plane.HEIGHT, plane.DIRECTION)]
    plane.track_to_plane(m, along, lateral)
    m[0x2F62], m[0x2F64], m[0x2F66], m[0x2F68] = m[plane.X], m[plane.Y], m[plane.HEIGHT], m[plane.DIRECTION]
    for address, value in zip((plane.X, plane.Y, plane.HEIGHT, plane.DIRECTION), saved):
        m[address] = value


def lap_coordinate(along):
    """SUB 1B12h, NEG, and the lap added when negative: the place on the lap as the track routines count it."""
    value = (-((along - LAP_START) & 0xFFFF)) & 0xFFFF
    return (value + LAP) & 0xFFFF if value & 0x8000 else value


def finish(m):
    """AE61."""
    plane_position(m, m[TARGET_ALONG], m[TARGET_LATERAL])
    m[0x2E7A], m[0x2E7C], m[0x2E7E] = m[0x2F62], m[0x2F64], m[0x2F66]
    if m[UP] == 1:
        m[0x2E7E] = (m[0x2E7E] + 0x190) & 0xFFFF
    m[0x2E8A] = m[0x2F68]
    lateral = (signed(m[TARGET_LATERAL]) >> 4) & 0xFFFF
    m[0x2E88] = lateral
    m[0x2E86] = along = lap_coordinate(m[TARGET_ALONG])
    track.track_direction(m, along, lateral)
    if m[LOOK] != 1:
        m[TARGET_DIRECTION] = (m[TARGET_DIRECTION] + m[0x95CA]) & 0xFFFF
        m[OFFSET_ROLL] = 0
    m[OFFSET_PITCH] = m[0x2E84] = m[0x2E82] = 0
    if m[LOOK] == 1:
        direction = m[0x95CA]
        plane_position(m, m[0x2EAE], m[0x2EB0])
        dx, dy = (m[0x2F62] - m[0x2E7A]) & 0xFFFF, (m[0x2F64] - m[0x2E7C]) & 0xFFFF
        heading = f.angle_of(dx, dy)
        m[0x2EB4] = m[TARGET_DIRECTION]
        m[TARGET_DIRECTION] = heading
        pitch = 0
        if m[UP]:
            distance = f.length(dx, dy)
            pitch = f.angle_of(distance, (-(m[0x2F66] - m[0x2E7E])) & 0xFFFF)
            half = signed(pitch) >> 1
            pitch = (half + (half >> 1)) & 0xFFFF
        m[0x2EB2] = m[OFFSET_ROLL]
        m[OFFSET_ROLL] = pitch
        m[0x95CA] = direction
    if m[SLOPE] == 1:
        cosine, sine = f.cos_sin((m[TARGET_DIRECTION] - m[0x95CA]) & 0xFFFF)
        sine = (-sine) & 0xFFFF
        across, slope = m[0x95CE], m[0x95CC]
        m[0x2E84] = (scene.product(across, cosine) + scene.product((-signed(slope)) & 0xFFFF, sine)) & 0xFFFF
        m[0x2E82] = (scene.product(slope, cosine) + scene.product(across, sine)) & 0xFFFF
    m[0x2E80] = m[TARGET_DIRECTION]
    m[0x2E84] = (m[0x2E84] + m[OFFSET_PITCH]) & 0xFFFF
    m[0x2E82] = (m[0x2E82] + m[OFFSET_ROLL]) & 0xFFFF


def abs16(value):
    value = signed(value & 0xFFFF)
    return abs(value) & 0xFFFF


def in_car(m):                                                   # ACF2
    m[TARGET_ALONG], m[TARGET_LATERAL], m[TARGET_DIRECTION] = m[REFERENCE], m[REFERENCE + 2], m[REFERENCE + 4]
    m[LOOK], m[SLOPE], m[UP] = 0, 1, 0
    finish(m)


def behind(m):                                                   # AD1E
    along, lateral = m[REFERENCE], m[REFERENCE + 2]
    m[0x2EAE], m[0x2EB0] = along, lateral
    along = (along + m[BEHIND_AHEAD]) & 0xFFFF
    if along >= 0x9AAF:
        along -= 0x9AAF
    m[TARGET_ALONG] = along
    m[TARGET_LATERAL] = ((signed((lateral - m[BEHIND_LATERAL]) & 0xFFFF) >> 2) + m[BEHIND_LATERAL]) & 0xFFFF
    m[LOOK], m[SLOPE], m[UP] = 1, 1, 0
    finish(m)


def track_camera(m, along, lateral):                             # ADA3
    """A fixed camera by the track: the table of 6-byte records `3006` (limit, along, lateral) chooses the place for this part of the lap; the
    wheel word `96FE` that the sound and the colours of the tyres follow is the speed of the picture."""
    m[0x2EAE], m[0x2EB0] = along, lateral
    value = lap_coordinate(along)
    address = TRACK_POINTS
    while True:
        address += 6
        if value <= m[address]:
            break
    if m[address + 2] == 0x1A5E and lateral <= 0x12C0:
        along, lateral = (0x0FA0, 0x1220) if value <= 0x1770 else (0x1A5E, 0x1220)
    else:
        along, lateral = m[address + 2], m[address + 4]
    m[TARGET_ALONG], m[TARGET_LATERAL] = lap_coordinate(along), lateral
    m[LOOK] = 1
    finish(m)
    m[WHEEL] = (((abs16(m[OFFSET_ROLL] - m[0x2EB2]) << 1) & 0xFFFF)
                + ((abs16(m[TARGET_DIRECTION] - m[0x2EB4]) << 2) & 0xFFFF)) & 0xFFFF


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
    m[0x2EAE], m[0x2EB0] = along, lateral
    along = (along + 0x118) & 0xFFFF
    if along >= 0x9AAF:
        along -= 0x9AAF
    m[TARGET_ALONG], m[TARGET_LATERAL] = along, 0x12C0
    m[LOOK], m[SLOPE], m[UP] = 1, 0, 1
    finish(m)


PROGRAMS = (in_car, behind, track_view, tv, sky, leader)


def camera(m):
    """ACBE: the camera of the view `2F4F`."""
    view = m.data[VIEW]
    if view < len(PROGRAMS):
        PROGRAMS[view](m)
