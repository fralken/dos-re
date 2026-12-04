"""Compare the pitch and roll of the camera record (0000:30CA-312E) with the original in Unicorn.

Usage: uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_camera_record [cases]

Random heading, direction of the track, slopes of the road under the car and shakes of the body:
the words 958C, 958E and 9590 must be identical.
"""
import collections
import random
import sys

from unicorn import UC_HOOK_CODE, UcError
from unicorn.x86_const import UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_SP, UC_X86_REG_SS

from indy500.render3d import camera
from indy500.core.memory import Memory
from indy500.tests.machine import DATA, DATA_IMAGE, STACK, machine, patch_code

START, END = 0x30CA, 0x312F
reached = []


def stop_at_end(uc, address, size, data):
    if address == END:
        reached.append(True)
        uc.emu_stop()


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 2000
    patch_code()
    machine.hook_add(UC_HOOK_CODE, stop_at_end)
    rng = random.Random(500)
    seen = collections.Counter()
    for case in range(cases):
        m = Memory(bytearray(DATA_IMAGE))
        for address in (0x9606, 0x95CA, 0x95CC, 0x95CE, 0x960C, 0x960E):
            m[address] = rng.choice((rng.randrange(0x10000), rng.randrange(-300, 300) & 0xFFFF, 0))
        machine.mem_write(DATA, bytes(m.data))
        for register, value in ((UC_X86_REG_CS, 0), (UC_X86_REG_DS, DATA >> 4),
                                (UC_X86_REG_SS, STACK >> 4), (UC_X86_REG_SP, 0xF000)):
            machine.reg_write(register, value)
        reached.clear()
        try:
            machine.emu_start(START, 0, count=20000)
        except UcError as error:
            sys.exit(f"case {case}: {error}")
        if not reached:
            sys.exit(f"case {case}: the original did not return")
        expected = bytes(machine.mem_read(DATA + 0x958C, 6))
        m[0x95F9], m[0x95FC], m[0x95C8], m[0x9592], m[0x9594] = 0, 0, 0xF, 0, 0
        camera.camera_record(m)
        got = bytes(m.data[0x958C:0x9592])
        if got != expected:
            sys.exit(f"case {case}: original {expected.hex()} rebuild {got.hex()}")
        seen["identical"] += 1
    print(f"{cases} cases: {dict(seen)}")


if __name__ == "__main__":
    main()
