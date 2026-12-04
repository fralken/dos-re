"""The data segment of the game as the rebuilt code sees it: an image of the bytes with word access (little endian). Every module of the rebuild that works on the
state of the game takes one of these (by tradition `m`)."""


class Memory:
    """Word and byte access to a data segment image."""

    def __init__(self, image):
        self.data = bytearray(image)

    def __getitem__(self, address):
        return self.data[address] | self.data[address + 1] << 8

    def __setitem__(self, address, value):
        self.data[address] = value & 0xFF
        self.data[address + 1] = value >> 8 & 0xFF

    def add(self, address, value):
        self[address] = self[address] + value
