"""Connect the video model of sim/ega.py to a Unicorn machine (memory at A0000h and the ports)."""
from unicorn import UC_HOOK_INSN
from unicorn.x86_const import UC_X86_INS_IN, UC_X86_INS_OUT

from indy500.hardware.ega import VIDEO_BASE, VIDEO_SIZE


def attach(machine, ega):
    """Send the video memory and the video ports of a Unicorn machine to `ega`."""
    def read_memory(uc, offset, size, data):
        return sum(ega.read(offset + i) << (8 * i) for i in range(size))

    def write_memory(uc, offset, size, value, data):
        for i in range(size):
            ega.write(offset + i, value >> (8 * i) & 0xFF)

    machine.mmio_map(VIDEO_BASE, VIDEO_SIZE, read_memory, None, write_memory, None)
    machine.hook_add(UC_HOOK_INSN, lambda uc, port, size, value, data: ega.out(port, size, value),
                     None, 1, 0, UC_X86_INS_OUT)
    machine.hook_add(UC_HOOK_INSN, lambda uc, port, size, data: ega.read_port(port, size),
                     None, 1, 0, UC_X86_INS_IN)
