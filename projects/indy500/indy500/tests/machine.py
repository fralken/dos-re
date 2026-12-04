"""The original code of the game loaded in a Unicorn machine, for the tests.

The code segment is mapped at 0, the data segment at DATA and the stack segment at STACK. The
event routine 4F52 is cut short and records the event in `events`; a test stops the run by
reaching STOP. `patch_code` brings back the code of the file and cuts short the routines that
the rebuild leaves out (the effects C8D1 and the replay 9D63).
"""
import struct

from unicorn import UC_ARCH_X86, UC_HOOK_CODE, UC_MODE_16, Uc
from unicorn.x86_const import UC_X86_REG_BX

from indy500.core.fixed_math import DATA_SEGMENT, LOAD_SEGMENT, STACK_SEGMENT
from indy500.core.gamefiles import read

EVENT, STOP = 0x4F52, 0xFFF0
DATA, STACK = 0x20000, 0x30000

image = read("INDYU.EXE")
header = struct.unpack_from("<H", image, 8)[0] * 16


def segment_image(segment):
    start = header + (segment - LOAD_SEGMENT) * 16
    return image[start:start + 0x10000].ljust(0x10000, b"\0")


DATA_IMAGE = segment_image(DATA_SEGMENT)
machine = Uc(UC_ARCH_X86, UC_MODE_16)
machine.mem_map(0, 0x100000)
machine.mem_write(0, image[header:header + 0xCDF0])
machine.mem_write(EVENT, b"\xC3")           # record the event instead of running it
machine.mem_write(STACK, segment_image(STACK_SEGMENT))
events, finished = [], []


def watch(uc, address, size, data):
    if address == EVENT:
        events.append(uc.reg_read(UC_X86_REG_BX))
    elif address == STOP:
        finished.append(True)
        uc.emu_stop()


machine.hook_add(UC_HOOK_CODE, watch)

EFFECT, REPLAY = 0xC8D1, 0x9D63
PRISTINE = bytes(machine.mem_read(0, 0xCDF0))


def patch_code():
    """The code as in the file, with the routines that are not rebuilt cut short."""
    machine.mem_write(0, PRISTINE)
    machine.mem_write(EFFECT, b"\xc2\x0c\x00")
    machine.mem_write(EVENT, b"\xc3")
    machine.mem_write(REPLAY, b"\xc3")
