"""Where the files of the game are, and what to do if they are not there.

The rebuilt logic reads its tables and its initial state from the user's own copy of the game,
never from this repository. The files are prepared once, from the original disks, in the folder
`work/indy500/run` of the repository (ignored by Git); projects/indy500/CLAUDE.md says how. `INDYU.EXE` is the executable with its
EXEPACK compression removed.
"""
from pathlib import Path

REPOSITORY = Path(__file__).parents[4]                   # the root of dos-re (projects/indy500/indy500/core/gamefiles.py)
WORK = REPOSITORY / "work" / "indy500"                  # the folder `work/` is shared by all the projects; each has its own subfolder
RUN = WORK / "run"
EXECUTABLE = RUN / "INDYU.EXE"
REQUIRED = ("INDYU.EXE", "INDY.1", "INDY.2", "DEFSET.1", "DEFSET.2", "DEFSET.3")


class GameFilesMissing(FileNotFoundError):
    """A file of the game is not in the folder where the program looks for it."""


def path(name):
    """The path of a file of the game, which must exist."""
    found = RUN / name
    if not found.is_file():
        raise GameFilesMissing(
            f"{name} is not in {RUN}. Copy the original files of the game there and unpack the "
            f"executable as projects/indy500/CLAUDE.md says (section Preparing the files of the game). "
            f"Files needed: {', '.join(REQUIRED)}.")
    return found


def read(name):
    """The bytes of a file of the game."""
    return path(name).read_bytes()
