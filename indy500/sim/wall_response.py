"""Rebuilt logic: what a wall contact does to the car (original 0000:44E0-4644).

Status: verified against the original (evidence and gaps in docs/indy500/notes.md).
The routine works on game variables in the data segment, so it is rebuilt as a function on
a 64 KB data image. Names are interpretations (see docs/indy500/notes.md).
"""
from indy500.sim.fixed_math import angle_of, length, polar, signed

DEPTH, ALONG_SHIFT, WALL_NORMAL = 0x95D8, 0x95DA, 0x95DC
HEADING_ERROR, TURN_AWAY = 0x95DE, 0x95E0
PUSH_X, PUSH_Y = 0x95E2, 0x95E4
MOVE_X, MOVE_Y = 0x95E6, 0x95E8
IMPACT = 0x95F6
X_FRACTION, X, Y_FRACTION, Y = 0x95F8, 0x95F9, 0x95FB, 0x95FC
VELOCITY_X, VELOCITY_Y = 0x95FE, 0x9600
SPEED, VELOCITY_ANGLE, HEADING, YAW_RATE = 0x9602, 0x9604, 0x9606, 0x9608
SHAKE_A, SHAKE_B = 0x960C, 0x960E
DAMAGE_FLAGS, OPTIONS, STEERING = 0x9853, 0x985B, 0x9598
DAMAGE_ENABLED = 0x02
LIGHT_TABLE, HEAVY_TABLE = 0x152E, 0x1536   # eight bytes each, one per direction
LIGHT_IMPACT, HEAVY_IMPACT = 250, 600


class Memory:
    """Word and byte access to a data segment image."""

    def __init__(self, image):
        self.data = bytearray(image)

    def __getitem__(self, address):
        return self.data[address] | self.data[address + 1] << 8

    def __setitem__(self, address, value):
        self.data[address] = value & 0xFF
        self.data[address + 1] = value >> 8 & 0xFF

    def add(self, address, value):
        self[address] = self[address] + value


def absolute(value, sign_of):
    """The original's cwd / xor / sub idiom: negate value if sign_of is negative."""
    return (-value if sign_of & 0x8000 else value) & 0xFFFF


def respond_to_wall(m):
    """Apply a contact described by DEPTH, ALONG_SHIFT and WALL_NORMAL.

    Returns the list of event codes the original passes to 0000:4F52.
    """
    depth, normal = m[DEPTH], m[WALL_NORMAL]

    # 1. The shift along the wall is never larger than the depth.
    shift = m[ALONG_SHIFT]
    if absolute(shift, shift) >= depth:
        m[ALONG_SHIFT] = absolute(depth, shift)

    # 2. Push vector: depth along the normal plus half the shift along the wall.
    x, y = polar(depth, normal)
    wall_x, wall_y = polar(signed(m[ALONG_SHIFT]) >> 1, normal - 0x4000)
    m[PUSH_X] = push_x = (x + wall_x) & 0xFFFF
    m[PUSH_Y] = push_y = (-y - wall_y) & 0xFFFF

    # 3. Impact strength; the largest value of the frame is kept.
    impact = (absolute(push_x, push_x) + absolute(push_y, push_y)) << 4 & 0xFFFF
    if impact >= m[IMPACT]:
        m[IMPACT] = impact

    # 4. Turn the car: its heading and yaw rate get two corrections.
    error = (m[HEADING] - normal) & 0xFFFF
    m[HEADING_ERROR] = error
    side = -0x4000 if error & 0x8000 else 0x4000
    m[TURN_AWAY] = side + normal - m[HEADING]
    cosine = polar(0x80, error << 1)[0]
    gain = (cosine + 0x200) & 0xFFFF
    depth_gain = (0x100 - (cosine << 1)) & 0xFFFF
    for factor, value in ((gain, m[ALONG_SHIFT]),
                          (depth_gain, absolute(m[DEPTH], m[TURN_AWAY]))):
        turn = signed(signed(factor) * signed(value)) >> 3    # low word of the product
        m.add(YAW_RATE, turn)
        m.add(HEADING, turn)

    # 5. Move the car out of the wall and add the push to its velocity.
    for push, move, position, fraction, velocity in (
            (m[PUSH_X], MOVE_X, X, X_FRACTION, VELOCITY_X),
            (m[PUSH_Y], MOVE_Y, Y, Y_FRACTION, VELOCITY_Y)):
        m.add(move, -push)
        m.add(position, push)
        m.add(velocity, push << 7)
        m.data[fraction] = 0
    m[VELOCITY_ANGLE] = angle_of(m[VELOCITY_X], m[VELOCITY_Y])
    m[SPEED] = length(m[VELOCITY_X], m[VELOCITY_Y])
    for target, source in ((SHAKE_A, HEADING_ERROR), (SHAKE_B, WALL_NORMAL)):
        low = m[source] & 0xFF
        m.add(target, (low - 0x100 if low & 0x80 else low) << 2)

    # 6. Damage, only when the option bit is set and the impact is strong enough.
    events = []
    if m.data[OPTIONS] & DAMAGE_ENABLED and m[IMPACT] >= LIGHT_IMPACT:
        direction = ((0x80 - m.data[HEADING_ERROR + 1] + 0x0F) & 0xFF) >> 5
        table = LIGHT_TABLE if m[IMPACT] < HEAVY_IMPACT else HEAVY_TABLE
        damage = m.data[table + direction]
        m.data[DAMAGE_FLAGS] |= damage
        if damage & 0x10:
            events.append(0x20)
        events.append(0x24)
    m[STEERING] = 0
    return events
