"""Saving a settings file (`settings.save_settings`, 0BB93) is the inverse of loading it: the 54 bytes of each file of the game come back as they were."""
import sys

from indy500.core import gamefiles
from indy500.engine.boot import initial_memory
from indy500.race import settings as s

NAMES = ("DEFSET.1", "DEFSET.2", "DEFSET.3", "SETTING.1", "SETTING.2", "SETTING.3")


def main():
    done = 0
    for name in NAMES:
        try:
            data = gamefiles.read(name)[:2 * s.FILE_WORDS]
        except gamefiles.GameFilesMissing:
            continue
        m = initial_memory(data)
        s.load_settings(m, data)
        assert s.save_settings(m) == data, name
        done += 1
    assert done >= 3, "the settings files of the game are missing"
    print(f"settings save: {done} files loaded and saved again, the same bytes")


if __name__ == "__main__":
    sys.exit(main())
