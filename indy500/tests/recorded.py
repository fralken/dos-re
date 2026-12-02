"""States of the game recorded in play, as data images for the tests of the whole step.

The live comparisons keep the memory they read in logs under work/indy500 (ignored by Git);
the tests take the older ones, which hold one block of game variables and the sound variables.
"""
import json
from pathlib import Path

from unicorn.x86_const import UC_X86_REG_BX

from indy500.tests.machine import DATA_IMAGE, events

SOUND = 0x3B89                                  # the routine that opens a panel
LOGS = Path(__file__).parents[2] / "work/indy500"


def note_sound(uc, address, size, data):
    if address == SOUND:
        events.append(("panel", uc.reg_read(UC_X86_REG_BX)))


def recorded_states():
    """Data images made from the samples of the live sessions."""
    for log in sorted(LOGS.glob("live*.jsonl")):
        sound = 0x320 if "controls" in log.name else 0x300
        for line in log.read_text().splitlines():
            before = json.loads(line).get("before", "")
            if not isinstance(before, str):     # logs of the newer scripts keep blocks apart
                continue
            raw = bytes.fromhex(before)
            if len(raw) < sound + 0x20:
                continue
            image = bytearray(DATA_IMAGE)
            image[0x9580:0x9580 + sound] = raw[:sound]
            image[0xA870:0xA890] = raw[sound:sound + 0x20]
            yield bytes(image)
