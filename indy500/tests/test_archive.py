"""Check the unpacking of the data archives on the user's own files.

Usage: python3 -m indy500.tests.test_archive

Every item of INDY.1 and INDY.2 must unpack to the size in its header and use its packed
bytes exactly, none left over. The AdLib driver (item 2 of INDY.1) is compared with the copy the
game holds in memory in a session recorded with /ad, if there is one. This test does not need
Unicorn.
"""
import glob
import struct
import sys
from pathlib import Path

from indy500.sim import archive

RUN = Path(__file__).parents[2] / "work/indy500/run"
SESSIONS = Path(__file__).parents[2] / "work/indy500/sessions"
DRIVER_SEGMENT = 0x2FC7 + 0x17D             # relative to the load segment, as in Spice86


def main():
    for name in ("INDY.1", "INDY.2"):
        data = (RUN / name).read_bytes()
        table = archive.offsets(data)
        sizes = []
        for index in range(archive.count(data)):
            size = struct.unpack_from("<I", data, table[index])[0]
            unpacked = archive.item(data, index)
            if len(unpacked) != size:
                sys.exit(f"{name} item {index}: {len(unpacked)} bytes instead of {size}")
            if archive.item_end(data, index):
                sys.exit(f"{name} item {index}: bytes left over after the unpacking")
            sizes.append(size)
        print(f"{name}: {archive.count(data)} items unpacked, {sum(sizes)} bytes in all")
    driver = archive.read_item(RUN / "INDY.1", 2)
    dumps = glob.glob(str(SESSIONS / "live2[4-9]*/*/spice86dumpMemoryDump.bin"))
    if dumps:
        memory = Path(dumps[0]).read_bytes()
        held = memory[DRIVER_SEGMENT * 16:DRIVER_SEGMENT * 16 + len(driver)]
        different = sum(a != b for a, b in zip(driver, held))
        print(f"AdLib driver, {len(driver)} bytes: {different} differ from the copy in memory")
        if different > len(driver) // 20:
            sys.exit("the driver does not match the copy in memory")


if __name__ == "__main__":
    main()
