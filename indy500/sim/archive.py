"""Rebuilt logic: the data archives INDY.1 and INDY.2 (the loader at 0000:0000-01C3 and the
unpacking at CBB3-CDEF).

An archive starts with a table of 32-bit offsets, one per item (the first offset gives the
size of the table; the last is the size of the file). An item starts with the size it has when unpacked (32 bits) and goes on
with a stream packed with the method of Lempel, Ziv, Storer and Szymanski: groups of eight
elements preceded by a byte of flags (the lowest bit first); a set bit is a byte copied as it
is, a clear bit a copy of 3 to 18 bytes from a ring of 4096 bytes that starts filled with
spaces, given by two bytes (the low 8 bits of the position, then its high 4 bits in the
upper half and the length less 3 in the lower half). The writing starts at 4078 in the ring.

The files are the user's own; nothing of them is kept here. Names are interpretations (see
docs/indy500/notes.md).
"""
import struct
from pathlib import Path

RING_SIZE, RING_START = 4096, 4078          # 4096 - 18
FILL = 0x20


def offsets(data):
    """The offsets of the items of an archive, and at the end the size of the file."""
    count = struct.unpack_from("<I", data, 0)[0] // 4
    return struct.unpack_from(f"<{count}I", data, 0)


def unpack(stream, size):
    """A packed stream, up to `size` bytes."""
    return unpack_counting(stream, size)[0]


def unpack_counting(stream, size):
    """A packed stream, up to `size` bytes: return the bytes and how much of the stream it used."""
    ring = bytearray([FILL]) * RING_SIZE
    out = bytearray()
    position, flags, at = RING_START, 0, 0
    while len(out) < size:
        flags >>= 1
        if not flags & 0x100:
            flags = stream[at] | 0xFF00
            at += 1
        if flags & 1:
            value = stream[at]
            at += 1
            out.append(value)
            ring[position] = value
            position = (position + 1) & (RING_SIZE - 1)
        else:
            low, high = stream[at], stream[at + 1]
            at += 2
            start = low | (high & 0xF0) << 4
            for index in range((high & 0xF) + 3):
                value = ring[(start + index) & (RING_SIZE - 1)]
                out.append(value)
                ring[position] = value
                position = (position + 1) & (RING_SIZE - 1)
    return bytes(out[:size]), at


def count(data):
    """The number of items of an archive."""
    return len(offsets(data)) - 1


def item(data, index):
    """An item of an archive, unpacked."""
    table = offsets(data)
    end = table[index + 1]
    size = struct.unpack_from("<I", data, table[index])[0]
    return unpack(data[table[index] + 4:end], size)


def item_end(data, index):
    """How many bytes of the packed item are left over once it is unpacked (none, if exact)."""
    table = offsets(data)
    stream = data[table[index] + 4:table[index + 1]]
    size = struct.unpack_from("<I", data, table[index])[0]
    return len(stream) - unpack_counting(stream, size)[1]


def read_item(path, index):
    """An item of the archive in a file (a copy of INDY.1 or INDY.2)."""
    return item(Path(path).read_bytes(), index)
