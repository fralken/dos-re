"""Compare the choice of the sprite of a car (0000:8553 (the far set, for a high camera)) with the original in Unicorn.

Usage: uv run --python 3.13 --with unicorn==2.1.4 python -m indy500.tests.test_far_sprite [cases]

A random camera near a random place of the track, a random car (along, lateral, angle, colours) in
front of or behind it: the original calls the driver entry 49h or not; when it does, the record of
the near set (its place in the directory), the colours, the column and row offsets, the mirror and
the pointer to the scales must be those of the rebuild.
"""
import collections
import random
import struct
import sys

from unicorn import UC_HOOK_CODE, UcError
from unicorn.x86_const import (UC_X86_REG_AX, UC_X86_REG_BP, UC_X86_REG_BX, UC_X86_REG_CS, UC_X86_REG_DI,
                               UC_X86_REG_DS, UC_X86_REG_DX, UC_X86_REG_ES, UC_X86_REG_SI, UC_X86_REG_SP,
                               UC_X86_REG_SS)

from indy500.render3d import car_sprites
from indy500.render3d import camera
from indy500.core import archive, gamefiles, shapes
from indy500.track import plane
from indy500.core.memory import Memory
from indy500.hardware.ega import Ega
from indy500.tests.machine import DATA, DATA_IMAGE, STACK, STOP, finished, machine, patch_code

ENTRY, BLOB, DRIVER_49, DRIVER = 0x8553, 0x60000, 0xCDF0 + 0x49, 0xCDF0
EXIT = 0xFFF0
calls = []


def watch(uc, address, size, data):
    if address == DRIVER_49:
        calls.append({name: uc.reg_read(register) for name, register in (
            ("ax", UC_X86_REG_AX), ("bx", UC_X86_REG_BX), ("dx", UC_X86_REG_DX), ("si", UC_X86_REG_SI),
            ("di", UC_X86_REG_DI), ("bp", UC_X86_REG_BP), ("es", UC_X86_REG_ES))})


def main():
    cases = int(sys.argv[1]) if len(sys.argv) > 1 else 1500
    patch_code()
    machine.hook_add(UC_HOOK_CODE, watch)
    for offset in (0x49, 0x4C, 0x6D, 0x70):                       # the driver entries: retf
        machine.mem_write(DRIVER + offset, b"\xcb")
    data = gamefiles.read("INDY.2")
    directory_item, records_item = archive.item(data, 3), archive.item(data, 1)
    machine.mem_write(BLOB, directory_item + records_item)
    words = struct.unpack(f"<{len(directory_item) // 2}H", directory_item)
    starts = [words[2 * k + 1] * 16 + words[2 * k] for k in range(len(words) // 2)]
    index_of = {start: index for index, start in enumerate(starts)}
    near = shapes.far_records()
    rng = random.Random(500)
    seen = collections.Counter()
    for case in range(cases):
        m = Memory(bytearray(DATA_IMAGE))
        m.data[camera.VIDEO_MODE] = 0x0D
        m[0x9992] = BLOB >> 4
        along = rng.randrange(0x400, 0x9000)
        lateral = rng.randrange(0x0, 0x3000)
        plane.track_to_plane(m, along, lateral)
        direction = m[plane.DIRECTION]
        heading = (direction + rng.choice((0, rng.randrange(0x10000), rng.randrange(-0x600, 0x600)))) & 0xFFFF
        camera.set_camera(m, m[plane.X], m[plane.Y], 0x1E, heading, rng.randrange(-60, 60) & 0xFFFF,
                         rng.randrange(-60, 60) & 0xFFFF)
        m[0x9548] = heading
        m[0x954A] = rng.choice((0, rng.randrange(0x10000), rng.randrange(-0x1000, 0x200) & 0xFFFF, rng.randrange(-0x4000, 0) & 0xFFFF))      # the camera looks down
        car_along = (along + rng.randrange(-0x700, 0x700)) & 0xFFFF
        car_lateral = rng.randrange(0x400, 0x3800)
        car_angle = rng.choice((0, rng.randrange(0x10000), rng.randrange(-0x400, 0x400) & 0xFFFF))
        car = 0x9B6A
        colours = rng.randrange(0x10000)
        m[car + 0x19] = colours
        entry = 0xA320
        for number, value in enumerate((0, car, car_along, car_lateral, car_angle)):
            m[entry + 2 * number] = value
        machine.mem_write(DATA, bytes(m.data))
        stack = bytes(machine.mem_read(STACK, 0x10000))
        for register, value in ((UC_X86_REG_CS, 0), (UC_X86_REG_DS, DATA >> 4), (UC_X86_REG_SS, STACK >> 4),
                                (UC_X86_REG_SP, 0xF000), (UC_X86_REG_SI, entry + 2), (UC_X86_REG_ES, 0)):
            machine.reg_write(register, value)
        machine.mem_write(STACK + 0xF000, struct.pack("<H", EXIT))
        calls.clear()
        finished.clear()
        try:
            machine.emu_start(ENTRY, 0, count=200000)
        except UcError as error:
            sys.exit(f"case {case}: {error}")
        if not finished:
            sys.exit(f"case {case}: the original did not return")
        view = Memory(bytearray(m.data))
        sprite = car_sprites.far_sprite(view, near, (0, car, car_along, car_lateral, car_angle))
        if len(calls) == 0 and sprite is None:
            seen["not drawn by both"] += 1
            continue
        if len(calls) != 1 or sprite is None:
            sys.exit(f"case {case}: the original made {len(calls)} calls, the rebuild {'drew' if sprite else 'did not draw'}"
                     f" (along {along:X} lateral {lateral:X}; car {car_along:X}, {car_lateral:X}, {car_angle:X}; heading {heading:X})")
        call = calls[0]
        absolute = call["es"] * 16 + call["si"] - BLOB
        record = index_of.get(absolute + BLOB if False else absolute + 0 + 0, None)
        record = index_of.get(call["es"] * 16 + call["si"] - BLOB + 0, record)
        expected = (record, call["ax"], call["bx"], call["di"], call["dx"], call["bp"])
        groups, got_colours, column, row, mirror, scales = sprite
        got = (near.index(groups) if groups in near else None, got_colours, column & 0xFFFF, row & 0xFFFF, mirror, scales)
        if expected[1:] != got[1:] or expected[0] is None or near[expected[0]] != groups:
            sys.exit(f"case {case}: original {expected}, rebuild {got}\n(along {along:X} lateral {lateral:X}; car {car_along:X}, {car_lateral:X}, {car_angle:X}; heading {heading:X})")
        seen["drawn, identical"] += 1
    print(f"{cases} cases: {dict(seen)}")


if __name__ == "__main__":
    main()
