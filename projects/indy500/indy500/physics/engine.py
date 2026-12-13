"""Rebuilt logic: engine, gearbox, fuel, temperature and engine wear (original 0000:2452-26DB).

Computes the engine speed and gear from the rear wheel speed, the drive force given to the
two rear wheels and, once every 15 steps, fuel use, car mass, engine temperature and
engine damage. It works on game variables in the data segment, so it is rebuilt as a
function on a 64 KB data image. Names are interpretations (see docs/README.md).
"""
from indy500.core.fixed_math import DWORD, SIGN, WORD, signed
from indy500.physics.motion import MASS
from indy500.physics.tyre_forces import DEMAND, DRIVE_PEDAL, LIMIT_BASE, LOAD, absolute
from indy500.core.car_state import DAMAGE_FLAGS
from indy500.physics.wheel_slip import REAR_AVERAGE

# Engine and gearbox
RPM, GEAR, RATIO, RATIOS = 0x977A, 0x978A, 0x9780, 0x979E     # RATIOS: one word per gear
SHIFT_UP, SHIFT_DOWN = 0x97A8, 0x97AA
POWER_RISE, POWER_FALL = 0x97AC, 0x97AE     # power = rise * rpm^2 - fall * rpm^3, scaled
IDLE_RPM, RPM_STEP, TOP_GEAR, FORCE_LIMIT = 1000, 250, 3, 6000
THROTTLE, THROTTLE_LIMIT = 0x9843, 0x9845
BOOST, BOOST_SMOOTHED = 0x984B, 0x9849
LOWEST_BOOST, BOOST_STEP = 49151, 2048     # the boost of the setting 1, and what each setting above adds
SPLIT = 0x984D                              # share of the force moved between rear wheels
SHARE_LEFT, SHARE_RIGHT = 0x979A, 0x979C
# Fuel, temperature and wear
MIXTURE_TARGET, MIXTURE = 0x977E, 0x977C
SLOW_COUNTER, SLOW_PERIOD = 0x9778, 15
FLOW, FLOW_FACTOR = 0x9798, 0x97A6
FUEL = 0x9792                               # 32 bits; the high word adds to the mass
EMPTY_MASS = 7500
TEMPERATURE, AIR_TEMPERATURE, AIR_SPEED = 0x978C, 0x963E, 0x9624
COLDEST = 20768
SAFE_RPM, WEAR_FACTOR = 0x97B0, 0x97B2
HEALTH = 0x978E                             # 32 bits, counts down
WARNING = 0x97B4                            # byte
FAILURE_MARK = 0xA882                       # byte
ENGINE_BROKEN, NO_DRIVE = 0x10, 0x20        # bits of the damage flags
OUT_OF_FUEL_EVENT, ENGINE_FAILURE_EVENT = 0x1C, 0x20


def engine_speed(m, wheel_speed):
    """Move the engine speed toward what the wheels impose, at most RPM_STEP per step."""
    target = wheel_speed * m[RATIO] >> 16
    if target < IDLE_RPM and not m.data[DAMAGE_FLAGS] & NO_DRIVE:
        target = IDLE_RPM
    change = (target - m[RPM]) & WORD
    step = min(absolute(change), RPM_STEP)
    m.add(RPM, -step if change & SIGN else step)


def shift_gears(m):
    """Automatic gearbox: change gear when the engine speed crosses a threshold."""
    rpm = m[RPM]
    for needed, limit, step in ((rpm >= m[SHIFT_UP], TOP_GEAR, 1),
                                (rpm < m[SHIFT_DOWN], 0, -1)):
        if needed and m[GEAR] != limit:
            m.add(GEAR, step)
            m[RATIO] = m[(RATIOS + 2 * m[GEAR]) & WORD]


def force_available(m, wheel_speed):
    """Power curve at this engine speed, divided by the wheel speed."""
    rpm = m[RPM]
    cube = ((m[POWER_FALL] * rpm >> 16) * rpm >> 8 & WORD) * rpm
    square = (m[POWER_RISE] * rpm >> 8 & WORD) * rpm
    power = (square - cube) & DWORD
    if power >> 16 >= wheel_speed:
        return FORCE_LIMIT
    return min(power // wheel_speed, FORCE_LIMIT)


def throttle_and_mixture(m):
    """Return the effective throttle, and move the mixture toward its target."""
    if m.data[DAMAGE_FLAGS] & ENGINE_BROKEN:
        m[RPM] = 0
        broken = True
    else:
        broken = not m[FUEL + 2]
    if broken:
        m.data[DAMAGE_FLAGS] |= NO_DRIVE
        throttle, target = 0, 17929
    else:
        m.add(BOOST_SMOOTHED, signed(m[BOOST] - m[BOOST_SMOOTHED]) >> 6)
        pedal = min(m[THROTTLE], m[THROTTLE_LIMIT])
        throttle = m[BOOST_SMOOTHED] * pedal >> 16
        target = (throttle - (pedal >> 1) + 20000) & WORD
    m[MIXTURE_TARGET] = target
    m.add(MIXTURE, signed(target - m[MIXTURE]) >> 5)
    return throttle


def drive_rear_wheels(m, force):
    """Split the drive force between the rear wheels, limited by what each one takes."""
    moved = signed(m[SPLIT]) * signed(force) >> 16
    m[SHARE_LEFT] = signed(force + moved) >> 1
    m[SHARE_RIGHT] = signed(force - moved) >> 1
    for wheel, share in enumerate((SHARE_LEFT, SHARE_RIGHT)):
        dividend, divisor = m[share] << 15, m[LOAD[wheel]]
        limit = m[LIMIT_BASE[wheel]]
        demand = limit if dividend >> 16 >= divisor else min(dividend // divisor, limit)
        m[DEMAND + 2 * wheel] = demand


def use_fuel(m, wheel_speed):
    """Burn fuel and set the mass; return the event for an empty tank, if any."""
    amount = (m[MIXTURE] * m[RPM] >> 16) * ((wheel_speed + 2000) & WORD) >> 16
    m[FLOW] = amount * m[FLOW_FACTOR] >> 8
    fuel = (m[FUEL] | m[FUEL + 2] << 16) - 17 * m[FLOW]
    event = []
    # As in the original, the tank counts as empty as soon as the high word reaches zero.
    if fuel < 0 or not fuel >> 16:
        fuel = 0
        if not m.data[DAMAGE_FLAGS] & NO_DRIVE:
            event = [OUT_OF_FUEL_EVENT]
    m[FUEL], m[FUEL + 2] = fuel, fuel >> 16
    m[MASS] = m[FUEL + 2] + EMPTY_MASS
    return event


def temperature(m):
    """Cooling grows with air speed and temperature difference; burning fuel heats."""
    excess = (m[TEMPERATURE] - m[AIR_TEMPERATURE]) & WORD
    air = (m[AIR_SPEED] + 1742) & WORD
    cooling = ((air * excess >> 16) * 707 >> 8) & WORD
    drop = (signed(cooling - m[FLOW] + 32) >> 6) or 1
    m.add(TEMPERATURE, -drop)
    if m[TEMPERATURE] < COLDEST:
        m[TEMPERATURE] = COLDEST


def wear(m):
    """Over-revving a hot engine uses up its health; return the failure event, if any."""
    over = (m[RPM] - m[SAFE_RPM]) & WORD
    if over & SIGN:
        over = 0
    stress = (over * over >> 8 & WORD) * m[FLOW] >> 16
    heat = (m[TEMPERATURE] - 20416) & WORD
    if heat & SIGN:
        heat = 0
    loss = (stress * heat >> 8 & WORD) * m[WEAR_FACTOR]
    low = loss & WORD
    m.data[WARNING] = bool(loss >> 16 or low >= 3400)
    health = (m[HEALTH] | m[HEALTH + 2] << 16) - loss
    m[HEALTH], m[HEALTH + 2] = health, health >> 16
    event = []
    if health < 0:
        m.data[DAMAGE_FLAGS] |= ENGINE_BROKEN
        m.data[FAILURE_MARK] = 127
        event, low = [ENGINE_FAILURE_EVENT], 20000
    if (m[HEALTH + 2] < 75 and low >= 850) or m[HEALTH + 2] < 30:
        m.data[WARNING] = 1
    return event


def engine(m):
    """Run one step; return the events the original passes to 4F52."""
    wheel_speed = m[REAR_AVERAGE] if not m[REAR_AVERAGE] & SIGN else 0
    engine_speed(m, wheel_speed)
    shift_gears(m)
    available = force_available(m, wheel_speed)
    throttle = throttle_and_mixture(m)
    m[DRIVE_PEDAL] = throttle
    drive_rear_wheels(m, throttle * available >> 16)
    m.add(SLOW_COUNTER, -1)
    if m[SLOW_COUNTER]:
        return []
    m[SLOW_COUNTER] = SLOW_PERIOD
    events = use_fuel(m, wheel_speed)
    temperature(m)
    return events + wear(m)
