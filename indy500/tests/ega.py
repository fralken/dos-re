"""A model of the EGA/VGA planar video memory for the tests that run the game's drawing code.

The drawing code of the game writes to A000:0000 with the bit mask, the map mask, the set/reset
registers and the latches of the graphics controller (ports 3CEh and 3C4h). `Ega` keeps the four
planes of 64 KB and the registers it needs, and is hooked to a Unicorn machine by `attach`.
Only mode 0Dh (320x200, 16 colours, 40 bytes a row) is looked at by the tests.
"""
from unicorn import UC_HOOK_INSN
from unicorn.x86_const import UC_X86_INS_IN, UC_X86_INS_OUT

VIDEO_BASE, VIDEO_SIZE = 0xA0000, 0x10000


class Ega:
    def __init__(self):
        self.planes = [bytearray(0x10000) for _ in range(4)]
        self.latch = [0, 0, 0, 0]
        self.map_mask = 0xF
        self.set_reset = self.enable_set_reset = 0
        self.rotate, self.function = 0, 0
        self.read_map, self.write_mode, self.read_mode = 0, 0, 0
        self.bit_mask, self.colour_compare, self.dont_care = 0xFF, 0, 0xF
        self.graphics_index = self.sequencer_index = 0
        self.status = 0
        self.writes = 0

    # --- ports ---------------------------------------------------------------------------------
    def out(self, port, size, value):
        if size == 2 and port in (0x3CE, 0x3C4):
            self.out(port, 1, value & 0xFF)
            self.out(port + 1, 1, value >> 8)
        elif port == 0x3CE:
            self.graphics_index = value & 0xF
        elif port == 0x3C4:
            self.sequencer_index = value & 0x7
        elif port == 0x3C5 and self.sequencer_index == 2:
            self.map_mask = value & 0xF
        elif port == 0x3CF:
            index = self.graphics_index
            if index == 0: self.set_reset = value & 0xF
            elif index == 1: self.enable_set_reset = value & 0xF
            elif index == 2: self.colour_compare = value & 0xF
            elif index == 3: self.rotate, self.function = value & 7, value >> 3 & 3
            elif index == 4: self.read_map = value & 3
            elif index == 5: self.write_mode, self.read_mode = value & 3, value >> 3 & 1
            elif index == 7: self.dont_care = value & 0xF
            elif index == 8: self.bit_mask = value & 0xFF

    def read_port(self, port, size):
        if port == 0x3DA:                   # alternate the vertical retrace and display bits
            self.status ^= 0x09
            return self.status
        return 0

    # --- memory --------------------------------------------------------------------------------
    def read(self, offset):
        offset &= 0xFFFF
        self.latch = [plane[offset] for plane in self.planes]
        if self.read_mode == 0:
            return self.latch[self.read_map]
        result = 0xFF
        for plane in range(4):
            if self.dont_care >> plane & 1:
                compare = 0xFF if self.colour_compare >> plane & 1 else 0
                result &= ~(self.latch[plane] ^ compare) & 0xFF
        return result

    def write(self, offset, value):
        offset &= 0xFFFF
        self.writes += 1
        rotated = ((value >> self.rotate) | (value << (8 - self.rotate))) & 0xFF
        for plane in range(4):
            if not self.map_mask >> plane & 1:
                continue
            latch = self.latch[plane]
            if self.write_mode == 1:
                self.planes[plane][offset] = latch
                continue
            if self.write_mode == 2:
                data = 0xFF if value >> plane & 1 else 0
                mask = self.bit_mask
            elif self.write_mode == 3:
                data = 0xFF if self.set_reset >> plane & 1 else 0
                mask = self.bit_mask & rotated
            else:
                data = rotated
                if self.enable_set_reset >> plane & 1:
                    data = 0xFF if self.set_reset >> plane & 1 else 0
                mask = self.bit_mask
            if self.function == 1: data &= latch
            elif self.function == 2: data |= latch
            elif self.function == 3: data ^= latch
            self.planes[plane][offset] = (data & mask) | (latch & ~mask & 0xFF)

    def picture(self, page=0, rows=200):
        """Rows of 16-colour pixels from the four planes, 40 bytes a row, from the page address."""
        result = []
        for y in range(rows):
            row = []
            for x in range(320):
                address = page + y * 40 + x // 8
                bit = 7 - x % 8
                row.append(sum((self.planes[p][address] >> bit & 1) << p for p in range(4)))
            result.append(row)
        return result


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
