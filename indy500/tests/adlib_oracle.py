"""The AdLib driver of the game run in Unicorn: what it writes to the sound chip.

The driver (item 2 of INDY.1, unpacked by sim/archive.py) is a block of code with a table of
twelve jumps at its start; the game calls the entries as far calls. Here the code is loaded at
a segment of its own, the music (item 0 of INDY.1) at another, and every OUT is recorded with
the number of the call that made it. This is the reference the rebuilt driver is compared with:
it needs the user's own INDY.1 and is never part of the program.

Entries (offset of the stub): 00 tick of the sequencer (the timer calls it), 03 start the music
(CX = segment of the music), 06 stop it, 09 prepare the sound effects, 0C, 0F update the engine
sounds (DI, SI, BP, BL, BH, DL, DH, AX), 12, 15, 18, 1B one-shot effects (DL = strength), 1E
nothing, 21 reset the chip.
"""
from unicorn import UC_ARCH_X86, UC_HOOK_INSN, UC_MODE_16, Uc
from unicorn.x86_const import (UC_X86_INS_IN, UC_X86_INS_OUT, UC_X86_REG_CS, UC_X86_REG_DS,
                               UC_X86_REG_ES, UC_X86_REG_SP, UC_X86_REG_SS)

from indy500.core import archive, gamefiles

DRIVER, MUSIC, STACK, RETURN = 0x3000, 0x4000, 0x5000, 0x6000
ENTRIES = {"tick": 0x00, "start music": 0x03, "stop music": 0x06, "effects": 0x09,
           "update": 0x0F, "crash": 0x12, "effect 7": 0x15, "effect 8": 0x18,
           "effect 9": 0x1B, "reset": 0x21}
ADDRESS_PORT, DATA_PORT = 0x388, 0x389


class AdlibDriver:
    """The driver in a machine of its own. `writes` holds (call, port, value) of every OUT."""

    def __init__(self):
        self.machine = Uc(UC_ARCH_X86, UC_MODE_16)
        self.machine.mem_map(0, 0x100000)
        data = gamefiles.read("INDY.1")
        self.machine.mem_write(DRIVER * 16, archive.item(data, 2))
        self.machine.mem_write(MUSIC * 16, archive.item(data, 0))
        self.machine.mem_write(RETURN * 16, b"\xf4")
        self.writes, self.calls = [], 0
        self.machine.hook_add(UC_HOOK_INSN, self._out, None, 1, 0, UC_X86_INS_OUT)
        self.machine.hook_add(UC_HOOK_INSN, lambda *args: 0, None, 1, 0, UC_X86_INS_IN)

    def _out(self, machine, port, size, value, data):
        self.writes.append((self.calls, port, value & 0xFF))

    def call(self, entry, **registers):
        """Call an entry (by name or stub offset); return the (register, value) pairs written."""
        from unicorn import x86_const
        stub = ENTRIES[entry] if isinstance(entry, str) else entry
        self.calls += 1
        machine = self.machine
        for register, value in (("SS", STACK), ("DS", 0x1000), ("ES", 0x1000)):
            machine.reg_write(getattr(x86_const, "UC_X86_REG_" + register), value)
        sp = 0xFFF0 - 4
        machine.mem_write(STACK * 16 + sp, (0).to_bytes(2, "little") + RETURN.to_bytes(2, "little"))
        machine.reg_write(UC_X86_REG_SP, sp)
        for name, value in registers.items():
            machine.reg_write(getattr(x86_const, "UC_X86_REG_" + name.upper()), value)
        machine.reg_write(UC_X86_REG_CS, DRIVER)
        before = len(self.writes)
        machine.emu_start(stub, RETURN * 16, count=2000000)
        self.last = self.writes[before:]
        return self.chip_writes(self.last)

    def load_music(self, data):
        self.machine.mem_write(MUSIC * 16, bytes(data))

    def poke(self, address, data):
        self.machine.mem_write(DRIVER * 16 + address, bytes(data))

    def image(self):
        return bytes(self.machine.mem_read(DRIVER * 16, len(archive.item(gamefiles.read("INDY.1"), 2))))

    @staticmethod
    def chip_writes(writes):
        """(register, value) pairs: an address written to 388h and the data that follows."""
        pairs, register = [], None
        for _, port, value in writes:
            if port == ADDRESS_PORT:
                register = value
            elif port == DATA_PORT and register is not None:
                pairs.append((register, value))
        return pairs
