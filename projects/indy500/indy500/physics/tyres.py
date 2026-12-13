"""Rebuilt logic: tyre temperature, wear, blowout and pressure (original 0000:1646-1D1D).

Every few steps each tyre is heated by its work and cooled by the air, loses wear when it is
far from its working temperature, and its pressure follows the temperature. Temperature and
pressure change the grip factor and the pressure sets the rolling resistance. It works on
game variables in the data segment, so it is rebuilt as a function on a 64 KB data image.
Names are interpretations (see docs/README.md).

Wheels are always in the order rear left, rear right, front left, front right.
"""
from indy500.physics.engine import AIR_SPEED, AIR_TEMPERATURE
from indy500.core.fixed_math import MAX_SIGNED, SIGN, WORD, signed
from indy500.physics.suspension import WHEEL_ANGLE
from indy500.physics.tyre_forces import ROLLING_RESISTANCE, SLIDE_LIMIT, WORK, absolute
from indy500.core.car_state import DAMAGE_FLAGS, tyre_field

# One record of 36 bytes per wheel (core/car_state.tyre_field gives the address of a field).
COMPOUND = -0x02                            # the word before the record: 0 soft, 1 medium, 2 hard
HEATING, COOLING = 0x00, 0x02               # factors
WEAR = 0x04                                 # 32 bits, counts down to the blowout
BEST_TEMPERATURE = 0x08
HEAT_COUNTER, PRESSURE_COUNTER = 0x0C, 0x0E
TEMPERATURE_GRIP = 0x10
RESISTANCE = 0x12                           # from the pressure
PRESSURE_FACTOR = 0x14
PRESSURE, PRESSURE_ERROR = 0x18, 0x1A
TEMPERATURES = (0x1C, 0x1E, 0x20)           # three points across the tyre
HEAT_PERIOD, PRESSURE_PERIOD = 10, 40
# Shared by the four wheels
HEAT, CAMBER_HEAT, PRESSURE_HEAT = 0x96D8, 0x96DA, 0x96DC     # of the wheel being computed
CAMBER_DIVISOR = (0x96DE, 0x96DE, 0x96E0, 0x96E0)
PRESSURE_DIVISOR = (0x96E2, 0x96E2, 0x96E4, 0x96E4)
EVEN_PRESSURE, GRIP_PRESSURE = 0x96E6, 0x96E8   # no uneven heating; most grip
RESISTANCE_NUMERATOR = 0x12C0000
BLOWOUT_MARK = 0xA882                       # byte
BLOWOUT_EVENT = 0x24


def high(a, b):
    """mul: high word of the unsigned product."""
    return a * b >> 16


def middle(a, b):
    """imul, then keep bits 8 to 23 of the product."""
    return signed(a) * signed(b) >> 8 & WORD


def idiv(dividend, divisor):
    """Signed division rounding toward zero, with the faults of the processor."""
    divisor = signed(divisor)
    if not divisor:
        raise ZeroDivisionError("divide fault")
    quotient = abs(dividend) // abs(divisor)
    if (dividend < 0) != (divisor < 0):
        quotient = -quotient
    if not -SIGN <= quotient <= MAX_SIGNED:
        raise ZeroDivisionError("divide fault")
    return quotient & WORD


def divide(dividend, divisor):
    """Unsigned 32 by 16 bit division, with the faults of the processor."""
    if dividend >> 16 >= divisor:
        raise ZeroDivisionError("divide fault")
    return dividend // divisor


def spread(m, hotter, colder):
    """Move heat from one temperature to the other: twice the difference / 256, at least 1."""
    step = signed((m[hotter] - m[colder]) << 1 & WORD) >> 8 or 1
    m.add(hotter, -step)
    m.add(colder, step)


def heat_tyre(m, wheel):
    """Heating by the work, uneven for camber and pressure; return nothing."""
    inner, middle_point, outer = (tyre_field(wheel, field) for field in TEMPERATURES)
    m[HEAT] = high(m[WORK + 2 * wheel], m[tyre_field(wheel, HEATING)])
    heat = signed(m[HEAT])
    m[CAMBER_HEAT] = idiv(signed(m[WHEEL_ANGLE + 2 * wheel]) * heat,
                          m[CAMBER_DIVISOR[wheel]])
    error = m[tyre_field(wheel, PRESSURE)] - m[EVEN_PRESSURE]
    m[tyre_field(wheel, PRESSURE_ERROR)] = error
    m[PRESSURE_HEAT] = idiv((signed(m[tyre_field(wheel, PRESSURE_ERROR)]) >> 2) * heat,
                            m[PRESSURE_DIVISOR[wheel]])
    camber, pressure = m[CAMBER_HEAT], m[PRESSURE_HEAT]
    m.add(inner, m[HEAT] - camber - pressure)
    m.add(middle_point, 2 * pressure + m[HEAT])
    m.add(outer, m[HEAT] + camber - pressure)
    spread(m, outer, middle_point)
    spread(m, inner, middle_point)


def cool_tyre(m, wheel):
    """Exchange heat with the air; return the mean temperature before doing so."""
    inner, middle_point, outer = (tyre_field(wheel, field) for field in TEMPERATURES)
    mean = ((m[middle_point] + (m[outer] >> 1) + (m[inner] >> 1)) & WORD) >> 1
    product = signed(m[AIR_TEMPERATURE] - mean & WORD) * signed(m[tyre_field(wheel, COOLING)])
    speed = (m[AIR_SPEED] >> 2) + 711
    change = signed(middle(product >> 16 & WORD, speed)) >> 4
    for temperature in (inner, middle_point, outer):
        m.add(temperature, change)
    return mean


def wear_tyre(m, wheel):
    """Wear grows with the square of the excess of the hottest point; may blow the tyre."""
    hottest = max(m[tyre_field(wheel, field)] for field in TEMPERATURES)
    excess = ((hottest + 3200) & WORD) - m[tyre_field(wheel, BEST_TEMPERATURE)]
    excess = max(excess, 0)
    amount = m[HEAT] * (excess * excess >> 16)
    wear = tyre_field(wheel, WEAR)
    left = (m[wear] | m[wear + 2] << 16) - amount
    m[wear], m[wear + 2] = left, left >> 16
    if left >= 0 or m.data[DAMAGE_FLAGS] & (1 << wheel):
        return []
    m.data[DAMAGE_FLAGS] |= 1 << wheel
    m.data[BLOWOUT_MARK] = 127
    return [BLOWOUT_EVENT]


def temperature_and_wear(m, wheel):
    """1646-1B7D, one wheel: the slow part, then the effect on the grip factor."""
    events = []
    m.add(tyre_field(wheel, HEAT_COUNTER), -1)
    if not m[tyre_field(wheel, HEAT_COUNTER)]:
        m[tyre_field(wheel, HEAT_COUNTER)] = HEAT_PERIOD
        heat_tyre(m, wheel)
        mean = cool_tyre(m, wheel)
        distance = absolute((mean - m[tyre_field(wheel, BEST_TEMPERATURE)]) & WORD)
        m[tyre_field(wheel, TEMPERATURE_GRIP)] = WORD - (distance << 1 & WORD)
        events = wear_tyre(m, wheel)
    factor = SLIDE_LIMIT + 2 * wheel
    m[factor] = high(m[tyre_field(wheel, TEMPERATURE_GRIP)], m[factor])
    return events


def pressure_grip(m, wheel):
    """1B7E-1C3D, one wheel: grip lost to wrong pressure and to camber."""
    error = absolute(m[tyre_field(wheel, PRESSURE_ERROR)])
    lean = absolute(m[WHEEL_ANGLE + 2 * wheel]) << 1 & WORD
    loss = middle(lean, m[tyre_field(wheel, PRESSURE)] - m[GRIP_PRESSURE] & WORD)
    factor = SLIDE_LIMIT + 2 * wheel
    m[factor] = high((WORD - error - loss) & WORD, m[factor])


def pressure(m, wheel):
    """1C3E-1D1D, one wheel: pressure follows temperature and sets the rolling resistance."""
    counter = tyre_field(wheel, PRESSURE_COUNTER)
    m.add(counter, -1)
    if not m[counter]:
        m[counter] = PRESSURE_PERIOD
        value = tyre_field(wheel, PRESSURE)
        m[tyre_field(wheel, RESISTANCE)] = divide(RESISTANCE_NUMERATOR, m[value])
        wanted = divide(m[tyre_field(wheel, PRESSURE_FACTOR)]
                        * m[tyre_field(wheel, TEMPERATURES[1])], m[AIR_TEMPERATURE])
        m.add(value, signed(wanted - m[value] & WORD) >> 4 | 1)
    m[ROLLING_RESISTANCE + 2 * wheel] = m[tyre_field(wheel, RESISTANCE)]


def tyres(m):
    """Run one step; return the events the original passes to 4F52."""
    events = []
    for wheel in range(4):
        events += temperature_and_wear(m, wheel)
    for wheel in range(4):
        pressure_grip(m, wheel)
    for wheel in range(4):
        pressure(m, wheel)
    return events
