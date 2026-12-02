"""The link to Spice86 and what the comparisons with the running game have in common.

The MCP server of Spice86 listens on port 8081 (see scripts/spice86_client.py). These modules
run with the system python: nothing here may import Unicorn or the tests.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "scripts"))
from spice86_client import call, set_breakpoints, stopped_at, words  # noqa: E402


def release():
    """Take the breakpoints off and let the game run: a script must never leave it stopped."""
    try:
        call("clear_breakpoints")
        call("resume_emulator")
    except OSError:
        pass


from indy500.sim.fixed_math import DATA_SEGMENT, _table  # noqa: E402

__all__ = ["BASE_IMAGE", "CS", "Written", "call", "set_breakpoints", "stopped_at", "words"]

CS = 0x17D                      # the load segment of the program in Spice86

# The data segment of the executable: what lies outside the memory a script reads.
BASE_IMAGE = bytes(_table(DATA_SEGMENT, 0, 0xFFFF, "B")).ljust(0x10000, b"\0")


class Written(bytearray):
    """A memory image that remembers which bytes were stored."""

    def __setitem__(self, index, value):
        if isinstance(index, slice):
            self.touched.update(range(*index.indices(len(self))))
        else:
            self.touched.add(index)
        super().__setitem__(index, value)
