"""The keys of the programs, as the help panel (key H) and the line at the bottom of the window show them."""

DRIVING = """DRIVING
  Left/Right or A/D     steer
  Up, W or N            throttle
  Space, B or S         brake
  Down or X             reverse (when the pedals are at rest)
  C                     hold the speed (cruise control)
  P                     pause (P again goes on)
  G                     damage on / off"""

SESSIONS = """SESSIONS
  T practice from the pit    Q qualifying (average of 4 laps)
  E race (32 other cars)     L length of the next race: 10, 30, 60, 200
  R start the session again  O practice on the main straight
  K the car: red, blue, yellow (dashboard, setup, engine; a new session)"""

SETTINGS = """SETTINGS (as in the game; outside practice only in the pit box)
  F1 the lap information (closes the panel)                 F2 the standings
  F3 fuel      F4 wings      F5 rubber (tyre compounds)     F6 stagger
  F7 pressures F8 shocks     F9 camber                      F10 gears
  (the same key or Esc closes the panel)
  in a panel: Space / Backspace choose the item, . and , change its value,
              Enter refuels or mounts a new tyre
  1 ... 9               turbo boost
  - and =               front anti-roll bar (the two keys right of 0)
  [ and ]               rear anti-roll bar (the two keys right of P)
                        on an Italian keyboard: ' and ì, è and +"""

VIEW = """WINDOW
  PgUp / PgDn           zoom the map
  Ctrl+S                the sound: on, low (no engine), off, as in the game
  M                     the program's sound on / off (music included)
  H                     this help
  Esc                   close the result panel, then quit"""

GAME_VIEW = """THE FULL GAME
  V                     the view from the cockpit (3D scene) / from above
  I                     the Instant Replay of the last seconds"""

REPLAY = """INSTANT REPLAY
  Space, Down, Tab      next view: in car, behind, track, TV, sky, leader
                        (crash instead of leader outside a race)
  Backspace, Up, Shift-Tab   the previous view
  Right or .            forward fast (one step when it is paused)
  Left or ,             backwards
  P                     pause
  H                     this help
  Esc or I              leave the replay"""

FOOTER = ("arrows drive · Space brake · C hold · P pause · R restart · O straight · T practice · Q qualify · E race · L race length · K car\n"
          "F3-F10 setup · 1-9 boost · - = [ ] anti-roll bars · G damage · Ctrl+S/M sound{extra} · PgUp/PgDn zoom · H all keys · Esc quit")


def help_text(game=False, replay=False):
    """The full list of the keys for the view that is shown."""
    if replay:
        return REPLAY
    sections = [DRIVING, SESSIONS, SETTINGS, VIEW]
    if game:
        sections.insert(3, GAME_VIEW)
    return "\n\n".join(sections)
