"""Compare the rebuilt camera (607C) with the original in Unicorn.

Usage: uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_camera [cases]

Random positions and three random angles (small and large, so that the wide-angle case is also
taken), the video mode 0Dh or another: the 21 words from 9922h to 9952h and the position must be
identical.
"""
import collections
import random
import struct
import sys

from unicorn import UcError
from unicorn.x86_const import UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_SP, UC_X86_REG_SS

from indy500.render3d import camera
from indy500.core.memory import Memory
from indy500.tests.machine import DATA, DATA_IMAGE, STACK, STOP, finished, machine, patch_code

ENTRY = 0x607C


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 2000
    patch_code()
    rng = random.Random(500)
    seen = collections.Counter()
    for case in range(cases):
        position = [rng.randrange(0x10000) for _ in range(3)]
        angles = [rng.choice((rng.randrange(0x10000), rng.randrange(-4000, 4000) & 0xFFFF, 0)) for _ in range(3)]
        mode = rng.choice((0x0D, 0x0D, 0x04))
        state = bytearray(DATA_IMAGE)
        state[camera.VIDEO_MODE] = mode
        state[0xB330:0xB332] = struct.pack("<H", 0xB332)             # the cache of points is empty
        machine.mem_write(DATA, bytes(state))
        # pushed in the order of 0D5E: x, y, z, heading, pitch, roll; then the return address
        arguments = [position[0], position[1], position[2], angles[0], angles[1], angles[2]]
        sp = 0xF000
        machine.mem_write(STACK + sp, struct.pack("<H", STOP) + struct.pack("<6H", *reversed(arguments)))
        for register, value in ((UC_X86_REG_CS, 0), (UC_X86_REG_DS, DATA >> 4),
                                (UC_X86_REG_SS, STACK >> 4), (UC_X86_REG_SP, sp)):
            machine.reg_write(register, value)
        finished.clear()
        try:
            machine.emu_start(ENTRY, 0, count=20000)
        except UcError as error:
            sys.exit(f"case {case}: {error}")
        if not finished:
            sys.exit(f"case {case}: the original did not return")
        expected = bytes(machine.mem_read(DATA + 0x9922, 0x32))
        m = Memory(bytearray(state))
        camera.set_camera(m, *arguments)
        got = bytes(m.data[0x9922:0x9922 + 0x32])
        if got != expected:
            words = lambda b: [struct.unpack_from("<h", b, i)[0] for i in range(0, len(b), 2)]
            sys.exit(f"case {case} (angles {angles}, mode {mode:X}):\n{words(expected)}\n{words(got)}")
        seen["identical"] += 1
        seen["wide angle"] += expected[0] == 0xFF
    print(f"{cases} cases: {dict(seen)}")


if __name__ == "__main__":
    main()
