"""The keys of the menus of the game program (`frontends/game/menu_screen.py`): the credits end at a key, the main menu opens the submenus and
asks the program for what Enter chooses. No comparison with the original: the drawing is compared by `live/live_menu.py`; this checks the dispatch."""
import sys

from indy500.frontends.game.menu_screen import MenuScreen
from indy500.race import settings as s


def keys(screen, *names):
    """Press the keys; return the last answer."""
    answer = None
    for name in names:
        answer = screen.key(name)
    return answer


def main():
    screen = MenuScreen()
    assert screen.stage == "credits"
    assert screen.key("space") is None and screen.stage == "main", "a key ends the credits"
    assert keys(screen, "return") == ("start", s.PRACTICE, 10)                       # the selection starts on Practice
    assert keys(screen, "down", "return") == ("start", s.QUALIFYING, 10)
    assert screen.stage == "main"
    assert keys(screen, "down", "return") is None and screen.stage == "race"
    assert keys(screen, "down", "down", "return") == ("start", s.RACE, 60)
    keys(screen, "escape")
    assert screen.stage == "main", "Escape goes back to the main menu"
    assert not screen.has_session(), "no session before the first start: Teams and File stay in the main menu"
    screen.enable_driving()
    assert screen.has_session()
    screen.open_main(0)
    assert keys(screen, "return") == ("resume",)
    screen.open_main(0)
    assert keys(screen, "down", "return") == ("replay",)
    screen.open_main(5)                                                              # Teams
    assert keys(screen, "return") is None and screen.stage == "teams"
    assert keys(screen, "down", "return") is None and screen.stage == "team_ready"      # the box NEW TEAM READY waits for Enter
    assert keys(screen, "escape", "space") is None and screen.stage == "team_ready"
    assert keys(screen, "return") == ("car", 0) and screen.stage == "main"
    screen.open_main(6)                                                              # File: three files to load, three to save, then the replay
    assert keys(screen, "return") is None and screen.stage == "file"
    assert keys(screen, "return") == ("load", 1)
    screen.open_main(6)
    keys(screen, "return")
    assert keys(screen, "down", "down", "return") == ("load", 3)
    screen.open_main(6)
    keys(screen, "return")
    assert keys(screen, "down", "down", "down", "return") == ("save", 1)
    screen.say(0x38B8)                                                               # SETTINGS SAVED waits for Enter, then the main menu with File
    assert keys(screen, "escape", "space") is None and screen.stage == "message"
    assert keys(screen, "return") is None and screen.stage == "main" and screen.m[0x3202] == 6
    screen.open_main(6)
    keys(screen, "return")
    assert keys(screen, "down", "down", "down", "down", "down", "down", "return") == ("load_replay",)
    screen.open_main(6)
    keys(screen, "return")
    assert keys(screen, *["down"] * 7, "return") == ("save_replay",)
    screen.say(0x38CD, after="replay")                                               # INSTANT REPLAY LOADED: back to the main menu on Instant Replay
    assert keys(screen, "return") is None and screen.stage == "main" and screen.m[0x3202] == 1
    screen.say(0x38A3, after="resume")
    assert keys(screen, "return") == ("resume",)
    screen.say(0x38A3, after=1)                                                      # SETTINGS LOADED before any session: the main menu on the number of the file
    assert keys(screen, "return") is None and screen.stage == "main" and screen.m[0x3202] == 1
    screen.open_main(7)                                                              # Setup: sound off, then the detail
    keys(screen, "return")
    assert keys(screen, "down", "down", "return") == ("sound", 2)
    assert screen.stage == "main" and screen.m[0x3202] == 7, "one choice closes Setup: the main menu on Setup"
    keys(screen, "return")
    assert screen.stage == "setup" and screen.m[0x3202] == 2, "Setup opens on the sound in force"
    assert keys(screen, "down", "down", "return") is None and screen.detail == 1 and screen.stage == "main"
    keys(screen, "return")
    keys(screen, "escape")
    assert screen.stage == "main" and screen.m[0x3202] == 7, "Escape in Setup: the main menu on Setup"
    screen.open_main(8)                                                              # Quit
    keys(screen, "return")
    assert screen.stage == "quit"
    assert keys(screen, "n") is None and screen.stage == "main"
    keys(screen, "return")
    assert keys(screen, "y") == ("quit",)
    music = MenuScreen()                                                             # the title music: plays through the credits, a key stops it
    music.start_music()
    assert music.m[0xA822] == 0xC3B4 and music.m.data[0xA886] == 4
    for _ in range(300):
        music.layer.timer()
    assert len(music.driver.writes) > 500, "the music writes to the chip"
    music.key("space")
    assert music.m[0xA822] == 0xC2E6 and music.m.data[0xA887] == 1 and music.m.data[0xA888] == 0    # as the running game shows it after a key
    print("menu screen: the credits, the main menu, the submenus and what Enter asks of the program: as expected")


if __name__ == "__main__":
    sys.exit(main())
