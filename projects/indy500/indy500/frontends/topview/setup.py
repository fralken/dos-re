"""The car settings in the driving program: what the keys do and what the panel shows.

The changes themselves are the rebuilt ones (settings.py). The units shown are readings of
the values (see docs/README.md); positions without a known unit are counted from 0.
"""
from indy500.physics import engine as e
from indy500.race import settings as s
from indy500.race.laps import OTHER_COUNT
from indy500.physics import tyres as y
from indy500.core.fixed_math import signed
from indy500.core.car_state import tyre_field

PANELS = {"f2": ("STANDINGS", (s.STANDINGS_ITEM,)), "f3": ("FUEL", (s.FUEL_ITEM,)), "f4": ("WINGS", (s.FRONT_WING, s.REAR_WING)),
          "f5": ("RUBBER", s.RUBBER), "f6": ("STAGGER", (s.STAGGER_ITEM,)),
          "f7": ("PRESSURES", s.PRESSURES), "f8": ("SHOCKS", s.SHOCKS),
          "f9": ("CAMBER", s.CAMBER), "f10": ("GEARS", (s.GEARS,)),
          "pit": ("PIT BOARD", (s.PIT_FUEL, *s.PIT_TYRES))}      # not a key: opens by itself
WHEEL_NAMES = ("rear left", "rear right", "front left", "front right")
COMPOUNDS = ("soft", "medium", "hard")
# Keys for the anti-roll bars, with the characters of an Italian keyboard in the same place
BAR_KEYS = {"minus": (s.FRONT_BAR, -1), "apostrophe": (s.FRONT_BAR, -1),
            "equal": (s.FRONT_BAR, 1), "igrave": (s.FRONT_BAR, 1),
            "bracketleft": (s.REAR_BAR, -1), "egrave": (s.REAR_BAR, -1),
            "bracketright": (s.REAR_BAR, 1), "plus": (s.REAR_BAR, 1)}
BOOST, BARS = "boost", "bars"               # changes outside the items
FUNCTION_KEYS = {"f1": s.F1, "f2": s.F1 + 1}  # the scan codes of the keys that only show something


def degrees(temperature):
    return temperature / 32 - 460


def boost_level(m):
    return (m[e.BOOST] - e.LOWEST_BOOST) // e.BOOST_STEP + 1


def bar_position(m, bar):
    return (m[bar] - s.BAR_MIN) // s.BAR_STEP


def tyre_lines(m):
    """Temperature across each tyre and the wear left."""
    lines = ["    in mid out left"]
    for wheel in (2, 3, 0, 1):
        temperatures = " ".join(f"{degrees(m[tyre_field(wheel, field)]):3.0f}"
                                for field in y.TEMPERATURES)
        left = signed(m[tyre_field(wheel, y.WEAR) + 2]) / s.NEW_WEAR[wheel]
        short = "".join(word[0] for word in WHEEL_NAMES[wheel].split()).upper()
        lines.append(f"{short} {temperatures} {max(left, 0):4.0%}")
    return lines


def standings(m):
    """The player's place in the standings: in the race, or on the grid after qualifying."""
    place = m[s.RACE_PLACE if m[s.SESSION] == s.RACE else s.QUALIFYING_PLACE]
    return f"place {place} of {OTHER_COUNT + 1}" if place else "no place yet"


class Setup:
    """The open panel and the settings changed so far, which survive a restart."""

    def __init__(self):
        self.panel, self.index, self.changed = None, 0, set()

    @property
    def item(self):
        return PANELS[self.panel][1][self.index]

    def open_pit(self, m):
        """Show the pit board, as the game does when the car stands or brakes in its box."""
        if self.panel != "pit":
            self.panel, self.index = "pit", 0
            m[s.SELECTED] = self.item

    def function_key(self, m, scan):
        """F1 or F2, pressed by the player or by the game itself (3B89): F1 closes the panel (the lap information), F2 shows the standings."""
        s.function_key(m, scan)
        self.panel, self.index = ("f2" if m[s.SELECTED] == s.STANDINGS_ITEM else None), 0

    def close_pit(self):
        if self.panel == "pit":
            self.panel = None

    def key(self, m, name):
        """Handle a key; return False if it is not a settings key."""
        if name in FUNCTION_KEYS:
            self.function_key(m, FUNCTION_KEYS[name])
        elif name in PANELS:
            self.panel = None if self.panel == name else name
            self.index = 0
            if self.panel:
                m[s.SELECTED] = self.item
        elif name in "123456789" and len(name) == 1:
            s.turbo_boost(m, int(name))
            self.changed.add(BOOST)
        elif name in BAR_KEYS:
            s.anti_roll_bar(m, *BAR_KEYS[name])
            self.changed.add(BARS)
        elif self.panel is None:
            return False
        elif name in ("space", "backspace"):
            step = 1 if name == "space" else -1
            self.index = (self.index + step) % len(PANELS[self.panel][1])
            m[s.SELECTED] = self.item
        elif name in ("period", "comma", "return", "kp_enter"):
            m[s.SELECTED] = self.item
            if name in ("period", "comma"):
                s.change(m, 1 if name == "period" else -1)
            else:
                s.confirm(m)
            if self.item == s.PIT_FUEL:
                self.changed.add(s.FUEL_ITEM)
            elif self.item not in s.PIT_TYRES:      # a restart mounts new tyres anyway
                self.changed.add(self.item)
        elif name == "escape":
            self.panel = None
        else:
            return False
        return True

    def carry(self, old, new):
        """Put the changed settings of one car on another that is about to start."""
        if BOOST in self.changed:
            new[e.BOOST] = old[e.BOOST]
        if BARS in self.changed:
            new[s.FRONT_BAR], new[s.REAR_BAR] = old[s.FRONT_BAR], old[s.REAR_BAR]
            s.suspension_sums(new)
        for item in sorted(i for i in self.changed if isinstance(i, int)):
            if item == s.FUEL_ITEM:
                new[s.FUEL_SETTING] = old[s.FUEL_SETTING]
            elif item in s.RUBBER:
                wheel = s.ITEM_WHEELS[item - s.RUBBER[0]]
                address = tyre_field(wheel, y.COMPOUND)
                new[address] = old[address]
                s.new_tyre(new, wheel)
                continue
            else:
                new[s.SETTINGS[item].stored] = old[s.SETTINGS[item].stored]
            if item == s.STAGGER_ITEM:
                new[s.STAGGER] = new[s.STAGGER_SETTING]
            else:
                s.apply(new, item)

    def text(self, m):
        """The lines of the open panel, or an empty string."""
        if self.panel is None:
            return ""
        title, items = PANELS[self.panel]
        if self.panel == "f2":
            return "\n".join((title, standings(m), "F1 or Esc close"))
        lines = [title]
        for position, item in enumerate(items):
            mark = ">" if position == self.index else " "
            lines.append(f"{mark} {self.describe(m, item)}")
        if not s.allowed(m, self.item):
            race = m[s.SESSION] == s.RACE and m.data[s.PIT_FLAGS] & 1
            lines.append("(not in a race)" if race else "(only in the pit box)")
        lines.append(". more   , less   Esc close")
        if len(items) > 1:
            lines.append("Space/Backspace choose")
        if self.panel == "pit":
            lines.append("Enter refuel / new tyre")
        if title in ("FUEL", "RUBBER"):
            lines.append("Enter " + ("refuel" if title == "FUEL" else "new tyre"))
        return "\n".join(lines)

    def describe(self, m, item):
        if item in s.PIT_TYRES:
            wheel = s.ITEM_WHEELS[item - s.PIT_TYRES[0]]
            left = signed(m[tyre_field(wheel, y.WEAR) + 2]) / s.NEW_WEAR[wheel]
            return f"{WHEEL_NAMES[wheel]:<12}tyre {max(left, 0):.0%} left"
        if item in (s.FUEL_ITEM, s.PIT_FUEL):
            return (f"fill to {m[s.FUEL_SETTING] / 32:.0f} gallons "
                    f"(now {m[e.FUEL + 2] / 32:.1f})")
        if item in s.RUBBER:
            wheel = s.ITEM_WHEELS[item - s.RUBBER[0]]
            return (f"{WHEEL_NAMES[wheel]:<12}"
                    f"{COMPOUNDS[m[tyre_field(wheel, y.COMPOUND)]]}")
        if item in s.PRESSURES:
            wheel = s.ITEM_WHEELS[item - s.PRESSURES[0]]
            return (f"{WHEEL_NAMES[wheel]:<12}set {m[tyre_field(wheel, s.PRESSURE_SETTING)] / 512:.0f}"
                    f" psi, now {m[tyre_field(wheel, y.PRESSURE)] / 512:.1f}")
        if item == s.GEARS:
            ratios = [m[address] / 100 for address in s.OVERALL]
            return "ratios " + "  ".join(f"{ratio:.2f}" for ratio in ratios)
        setting = s.SETTINGS[item]
        value = signed(m[setting.stored])
        if item == s.STAGGER_ITEM:
            return f"{value // 100:+d} (used from the next rear tyre)"
        position = (value - setting.low) // abs(setting.step)
        last = (setting.high - setting.low) // abs(setting.step)
        if item in (s.FRONT_WING, s.REAR_WING):
            name = "front" if item == s.FRONT_WING else "rear"
        elif item in s.SHOCKS:
            name = WHEEL_NAMES[s.ITEM_WHEELS[item - s.SHOCKS[0]]]
        else:
            name = WHEEL_NAMES[s.ITEM_WHEELS[item - s.CAMBER[0]]]
            return f"{name:<12}{value // 0x20:+d} steps"
        return f"{name:<12}{position} of {last}"
