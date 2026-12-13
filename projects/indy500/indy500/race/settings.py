"""Rebuilt logic: car settings, turbo boost, anti-roll bars and pit changes (0000:3AA0-4209).

The keys of the game select a setting (F3 to F10, or the pit board) and change it. If the rules
allow it at that moment, a change is stored and then applied to the car. The
routines work on game variables in the data segment, so they are rebuilt as functions on a
64 KB data image; the tyre compound tables are read from the user's own copy of the unpacked
executable. Names are interpretations (see docs/README.md).

Wheels are in the order rear left, rear right, front left, front right.
"""
import struct
from dataclasses import dataclass

from indy500.physics import tyres as y
from indy500.physics.controls import PIT_FLAGS
from indy500.physics.engine import BOOST, BOOST_STEP, LOWEST_BOOST, FUEL, GEAR, RATIO, RATIOS
from indy500.core.fixed_math import DATA_SEGMENT, SIGN, WORD, _table, signed
from indy500.physics.motion import MASS
from indy500.core.car_state import CAMBER_SETTINGS, DAMAGE_FLAGS, tyre_field, FRONT_WING_SETTING, REAR_WING_SETTING, SHOCK_SETTINGS
from indy500.physics.air import FRONT_DOWNFORCE, REAR_DOWNFORCE
from indy500.physics.suspension import WHEEL_ANGLE_BASE

SESSION = 0x9560                            # 0 practice, 1 qualifying, 2 race
PRACTICE, QUALIFYING, RACE = 0, 1, 2
SELECTED = 0x9851                           # item the keys act on
FUEL_SETTING = 0x9796                       # 32 units per gallon
FUEL_STEP, FUEL_FULL = 160, 1280
EMPTY_MASS = 7500
NO_DRIVE = 0x20
STAGGER_SETTING, STAGGER = 0x984F, 0x984D
TYRE_AIR = 0x963E                           # air temperature
TYRE_START = 0x963C                         # temperature of a new tyre
COMPOUND_EXTRA, PRESSURE_SETTING = 0x0A, 0x16   # further fields of the tyre record
NEW_WEAR = (700, 700, 850, 850)             # high word of the wear counter
FRONT_HEATING = 0xB99A
GEAR_SETTING = 0x9782                       # fourth gear ratio times 100
OVERALL = (0x9788, 0x9786, 0x9784, GEAR_SETTING)    # first to fourth gear, times 100
RATIO_DIVISORS = ((0x9784, 0xFAE1), (0x9786, 0xAB85), (0x9788, 0x6E14))
RATIO_SCALE = 1199
FRONT_BAR, REAR_BAR = 0x9805, 0x9811        # anti-roll bars
SPRING_LEFT_FRONT, SPRING_RIGHT_FRONT, SPRING_LEFT_REAR, SPRING_RIGHT_REAR = 0x97FD, 0x9802, 0x9809, 0x980E   # per wheel, set by the shocks
STIFFNESS_FRONT, STIFFNESS_REAR, STIFFNESS_LEFT, STIFFNESS_RIGHT = 0x9813, 0x9815, 0x9817, 0x9819             # sums of those and of the bars
ROLL_SPLIT, PITCH_SPLIT, ROLL_DAMPING, PITCH_DAMPING = 0x981B, 0x981D, 0x981F, 0x9821                          # the values the suspension reads (physics/suspension.py)
BAR_MIN, BAR_MAX, BAR_STEP = 1024, 8192, 896

_HEATING = _table(DATA_SEGMENT, 0x1516, 3, "H")
_BEST = _table(DATA_SEGMENT, 0x151C, 3, "H")
_REAR_EXTRA = _table(DATA_SEGMENT, 0x1522, 3, "H")
_FRONT_EXTRA = _table(DATA_SEGMENT, 0x1528, 3, "H")

# Items selected by F3 to F10 and on the pit board
FUEL_ITEM, FRONT_WING, REAR_WING, STAGGER_ITEM, GEARS = 2, 3, 4, 9, 22
RUBBER, PRESSURES, SHOCKS, CAMBER = (5, 6, 7, 8), (10, 11, 12, 13), (14, 15, 16, 17), \
    (18, 19, 20, 21)
PIT_FUEL, PIT_TYRES = 23, (24, 25, 26, 27)
ITEM_WHEELS = (3, 1, 0, 2)                  # items go front right, rear right, rear left...
LAP_INFO_ITEM, STANDINGS_ITEM = 0, 1        # F1 and F2: the lap information, the standings
KEY_ITEMS = 0x1562                          # a byte per key: the item of F1 (scan code 3Bh) to F10, then the pit board (45h)
F1, PIT_BOARD_KEY = 0x3B, 0x45
FIRST_PLACE = 0x9857                        # the place that the standings show in their middle row
RACE_PLACE, QUALIFYING_PLACE = 0x9A52, 0x9A54
LAST_FIRST_PLACE = 32                       # 33 cars: the middle row of the three goes from the second place to the 32nd


@dataclass
class Setting:
    stored: int         # the value the keys change
    applied: int        # the value the car uses, 0 if applying it does something else
    step: int           # added by the "." key; the "," key subtracts it
    low: int
    high: int


def _settings():
    table = {FRONT_WING: Setting(FRONT_WING_SETTING, FRONT_DOWNFORCE, 383, 7672, 13800),
             REAR_WING: Setting(REAR_WING_SETTING, REAR_DOWNFORCE, 795, 12280, 25000),
             STAGGER_ITEM: Setting(STAGGER_SETTING, 0, 100, -1000, 1000),
             GEARS: Setting(GEAR_SETTING, 0, 10, 280, 490)}
    for item, wheel in zip(PRESSURES, ITEM_WHEELS):
        address = tyre_field(wheel, PRESSURE_SETTING)
        table[item] = Setting(address, 0, 512, 10240, 20480)
    springs = (SPRING_LEFT_REAR, SPRING_RIGHT_REAR, SPRING_LEFT_FRONT, SPRING_RIGHT_FRONT)
    for item, wheel in zip(SHOCKS, ITEM_WHEELS):
        table[item] = Setting(SHOCK_SETTINGS[wheel], springs[wheel], 256, 2047, 4095)
    for item, wheel, step in zip(CAMBER, ITEM_WHEELS, (-32, 32, -32, 32)):
        table[item] = Setting(CAMBER_SETTINGS[wheel], WHEEL_ANGLE_BASE + 4 * wheel, step, -640, 128)
    return table


SETTINGS = _settings()


def function_key(m, scan):
    """3B89-3B9B and 3C4B-3C67: a function key (or the pit board, which the game opens as the key 45h) selects its item; the
    standings start from the player's place in the race or on the grid. The game presses F1 itself at every timed lap of a
    qualifying attempt and F2 at the end of it (laps.count_lap)."""
    m[SELECTED] = item = m.data[KEY_ITEMS + scan - F1]
    if item == STANDINGS_ITEM:
        place = m[RACE_PLACE if m[SESSION] == RACE else QUALIFYING_PLACE]
        first = place - 1 if place > LAST_FIRST_PLACE else place      # cmp 21h, adc -1 and cmp 2, adc 0
        m[FIRST_PLACE] = first + 1 if first < 2 else first


def allowed(m, item):
    """3BB4: whether the keys may act on an item.

    Outside practice only in the pit box, and in a race no shocks, camber or gears.
    """
    if item < FUEL_ITEM or m[SESSION] == PRACTICE:
        return True
    if not m.data[PIT_FLAGS] & 1:
        return False
    return not (m[SESSION] == RACE and SHOCKS[0] <= item < PIT_FUEL)


def suspension_sums(m):
    """3AFA-3B5C: values the suspension uses, from the shocks and the anti-roll bars."""
    left_front, right_front = m[SPRING_LEFT_FRONT], m[SPRING_RIGHT_FRONT]
    left_rear, right_rear = m[SPRING_LEFT_REAR], m[SPRING_RIGHT_REAR]
    m[STIFFNESS_FRONT] = left_front + right_front + m[FRONT_BAR]
    m[STIFFNESS_REAR] = left_rear + right_rear + m[REAR_BAR]
    m[ROLL_SPLIT] = m[STIFFNESS_REAR] + m[STIFFNESS_FRONT]
    m[STIFFNESS_LEFT] = left_rear + left_front
    m[STIFFNESS_RIGHT] = right_rear + right_front
    m[PITCH_SPLIT] = m[STIFFNESS_RIGHT] + m[STIFFNESS_LEFT]
    m[PITCH_DAMPING] = y.divide(m[STIFFNESS_LEFT] << 15, m[PITCH_SPLIT])
    m[ROLL_DAMPING] = y.divide(m[STIFFNESS_FRONT] << 15, m[ROLL_SPLIT])


def apply_fuel(m):
    """3C11: fill the tank to the setting; the car can drive again."""
    m[FUEL + 2] = m[FUEL_SETTING]
    m[MASS] = m[FUEL_SETTING] + EMPTY_MASS
    m.data[DAMAGE_FLAGS] &= ~NO_DRIVE & 0xFF


def apply_pressure(m, wheel):
    """Set the pressure of a tyre from its setting and temperature."""
    factor = tyre_field(wheel, y.PRESSURE_FACTOR)
    m[factor] = m[tyre_field(wheel, PRESSURE_SETTING)]
    m[tyre_field(wheel, y.PRESSURE)] = y.divide(
        m[factor] * m[tyre_field(wheel, y.TEMPERATURES[1])], m[TYRE_AIR])


def new_tyre(m, wheel):
    """3E82-3FC5: mount a new tyre of the chosen compound."""
    index = signed(m[tyre_field(wheel, y.COMPOUND)])
    if not 0 <= index < len(_BEST):
        raise OverflowError("outside the compound tables")
    rear = wheel < 2
    heating = _HEATING[index]
    if not rear:
        heating = (heating * FRONT_HEATING >> 16) << 1
    m[tyre_field(wheel, y.HEATING)] = heating
    m[tyre_field(wheel, y.BEST_TEMPERATURE)] = _BEST[index]
    m[tyre_field(wheel, COMPOUND_EXTRA)] = (_REAR_EXTRA if rear else _FRONT_EXTRA)[index]
    if rear:
        m[STAGGER] = m[STAGGER_SETTING]     # the stagger changes with a rear tyre
    m[tyre_field(wheel, y.WEAR)] = 0
    m[tyre_field(wheel, y.WEAR) + 2] = NEW_WEAR[wheel]
    m.data[DAMAGE_FLAGS] &= ~(1 << wheel) & 0xFF
    for field in y.TEMPERATURES:
        m[tyre_field(wheel, field)] = m[TYRE_START]
    apply_pressure(m, wheel)


def apply_gears(m):
    """419A-4209: the four ratios from the fourth gear setting."""
    for target, divisor in RATIO_DIVISORS:
        m[target] = y.divide(m[GEAR_SETTING] << 16, divisor)
    for gear in (3, 2, 1, 0):
        m[RATIOS + 2 * gear] = y.divide(m[OVERALL[gear]] << 16, RATIO_SCALE)
    m[RATIO] = m[(RATIOS + 2 * m[GEAR]) & WORD]


def apply(m, item):
    """What follows a change of a setting."""
    if item in (FUEL_ITEM, PIT_FUEL):
        apply_fuel(m)
    elif item in RUBBER:
        new_tyre(m, ITEM_WHEELS[item - RUBBER[0]])
    elif item in PRESSURES:
        apply_pressure(m, ITEM_WHEELS[item - PRESSURES[0]])
    elif item == GEARS:
        apply_gears(m)
    elif item in SETTINGS and SETTINGS[item].applied:
        m[SETTINGS[item].applied] = m[SETTINGS[item].stored]
        if item in SHOCKS:
            suspension_sums(m)


def change(m, direction):
    """The "." (direction 1) and "," (direction -1) keys on the selected item."""
    item = m[SELECTED]
    if not allowed(m, item):                # the keys do nothing at all
        return
    if item in (FUEL_ITEM, PIT_FUEL):
        value = (m[FUEL_SETTING] + direction * FUEL_STEP) & WORD
        if direction > 0:
            value = min(value, FUEL_FULL)
        m[FUEL_SETTING] = value or FUEL_STEP
    elif item in RUBBER:
        address = tyre_field(ITEM_WHEELS[item - RUBBER[0]], y.COMPOUND)
        value = (m[address] + direction) & WORD
        if direction > 0 and value == len(_BEST) or direction < 0 and value & SIGN:
            value = (value - direction) & WORD
        m[address] = value
    elif item in (FRONT_WING, REAR_WING):  # these stop only exactly at the limit
        s = SETTINGS[item]
        if m[s.stored] != (s.high if direction > 0 else s.low):
            m.add(s.stored, direction * s.step)
    elif item in SETTINGS:
        s = SETTINGS[item]
        step = direction * s.step
        value = signed(m[s.stored] + step)
        m[s.stored] = min(value, s.high) if step > 0 else max(value, s.low)
    else:
        return                              # no setting on this item
    apply(m, item)


def confirm(m):
    """The Enter key: refuel, or mount new tyres."""
    item = m[SELECTED]
    if not allowed(m, item):
        return
    if item in (FUEL_ITEM, PIT_FUEL) or item in RUBBER:
        apply(m, item)
    elif item in PIT_TYRES:
        new_tyre(m, ITEM_WHEELS[item - PIT_TYRES[0]])


def turbo_boost(m, key):
    """3AA0: keys 1 to 9."""
    m[BOOST] = LOWEST_BOOST + (key - 1) * BOOST_STEP


def anti_roll_bar(m, bar, direction):
    """3AB6-3AF9: stiffen (1) or soften (-1) FRONT_BAR or REAR_BAR."""
    if m[bar] != (BAR_MAX if direction > 0 else BAR_MIN):
        m.add(bar, direction * BAR_STEP)
    suspension_sums(m)


FILE_WORDS = 27                             # a settings file: DEFSET.n and SETTING.n, 54 bytes
FILE_TABLE = 0x35D0                         # in the data segment: where each word goes
SAVED_ITEM = 0x363C                         # where the loading keeps the selected item
LAST_ITEM = 23


def save_settings(m):
    """BB93-BBA9: the 54 bytes of a settings file, the words that the table of the data segment points to (the inverse of the first step of `load_settings`)."""
    return struct.pack(f"<{FILE_WORDS}H", *(m[m[FILE_TABLE + 2 * index]] for index in range(FILE_WORDS)))


def load_settings(m, data):
    """BB39-BB91: put the settings of a file in the car and apply them, last item first.

    The words go where a table of the data segment says (the bars, the boost, the fuel, the
    wings, the compounds, the stagger, the pressures, the shocks, the camber and the gears,
    each in the order rear left, rear right, front left, front right), then every item is
    applied as if its key had been pressed, as far as the session allows it.
    """
    for index, value in enumerate(struct.unpack(f"<{FILE_WORDS}H", data)):
        m[m[FILE_TABLE + 2 * index]] = value
    saved = m[SAVED_ITEM] = m[SELECTED]
    for item in range(LAST_ITEM, 0, -1):
        m[SELECTED] = item
        if allowed(m, item):
            apply(m, item)
    m[SELECTED] = saved
