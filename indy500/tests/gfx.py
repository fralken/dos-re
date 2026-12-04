"""The graphics driver of the game (second code segment of the executable) in Unicorn, with the
planar video model, for the tests of sim/gfx_driver.py.

The code is placed at GFX_BASE with its own offsets (the driver reads its tables with `cs:`), the
data segment of the game at DATA and a stack at STACK. `call(entry, **registers)` runs a far
routine of the driver to its `retf`.
"""
import struct

from unicorn import UC_ARCH_X86, UC_HOOK_CODE, UC_MODE_16, Uc, UcError
from unicorn import x86_const as x

from indy500.core import palette
from indy500.hardware.ega import Ega
from indy500.tests import ega_unicorn
from indy500.core.fixed_math import STACK_SEGMENT
from indy500.tests.machine import DATA, DATA_IMAGE, segment_image

GFX_BASE, STACK_BASE, STOP = 0x30000, 0x50000, 0xFFF0
SPRITES = 0x60000                       # where the tests put the sprite data (segment 6000h)
REGISTERS = ("ax", "bx", "cx", "dx", "si", "di", "bp")
STACK_TOP = 0xFFE0


class Driver:
    def __init__(self):
        self.machine = Uc(UC_ARCH_X86, UC_MODE_16)
        self.machine.mem_map(0, 0xA0000)
        self.machine.mem_map(0xB0000, 0x50000)
        self.machine.mem_write(GFX_BASE, palette.segment())
        self.machine.mem_write(DATA, DATA_IMAGE)
        self.machine.mem_write(STACK_BASE, segment_image(STACK_SEGMENT))
        self.ega = Ega()
        ega_unicorn.attach(self.machine, self.ega)
        self.stopped = []
        self.machine.hook_add(UC_HOOK_CODE, self._watch)

    def _watch(self, uc, address, size, data):
        if address == STOP:
            self.stopped.append(True)
            uc.emu_stop()

    def memory(self, offset, length):
        return bytes(self.machine.mem_read(DATA + offset, length))

    def write(self, offset, data):
        self.machine.mem_write(DATA + offset, bytes(data))

    def put(self, address, data):
        self.machine.mem_write(address, bytes(data))

    def call(self, entry, count=2_000_000, **registers):
        m = self.machine
        for name in REGISTERS:
            m.reg_write(getattr(x, "UC_X86_REG_" + name.upper()), registers.get(name, 0))
        for name, value in (("DS", DATA >> 4), ("ES", registers.get("es", 0)), ("SS", STACK_BASE >> 4),
                            ("CS", GFX_BASE >> 4), ("SP", STACK_TOP)):
            m.reg_write(getattr(x, "UC_X86_REG_" + name), value)
        m.mem_write(STACK_BASE + STACK_TOP, struct.pack("<HH", STOP, 0))     # the far return address
        m.reg_write(x.UC_X86_REG_EFLAGS, 0x202)
        self.stopped.clear()
        try:
            m.emu_start(GFX_BASE + entry, 0, count=count)
        except UcError:
            return False
        return bool(self.stopped)
