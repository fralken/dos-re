"""The view from the cockpit: the scene of the game, drawn by its own display lists and the rebuilt EGA
driver, for the driving program.

`Cockpit(m)` keeps a video model with the resources of the driver (the crowd, the dashboard) and
`render` draws a frame from the state of the car in the video model and `ppm` gives it as an image.
"""
import numpy as np

from indy500.sim import archive, gamefiles, gfx_driver, palette, scene, shapes, status_bar
from indy500.sim import gauges
from indy500.sim import wall_response as w
from indy500.sim.ega import Ega

WIDTH, HEIGHT = 320, 200


class Cockpit:
    def __init__(self):
        self.ega = Ega()
        gfx_driver.initialise(self.ega)
        data = gamefiles.read("INDY.2")
        self.items = {number: archive.item(data, number) for number in (4, 8, 9, 10, 11)}
        self.colour = None
        self.needles_for = None
        self.flag = None
        self.set_colour(1)
        self.sprites = gfx_driver.load_sprites(data)
        gauges.load_pieces(self.ega, data)
        self.state = {}
        self.directory = shapes.near_directory()
        self.code = palette.segment()
        self.stack = w.Memory(bytearray(scene.stack_segment()))
        colours = palette.load()[1][2]
        self.colours = [colours[i] if i < 8 else colours[i + 8] for i in range(16)]

    def set_colour(self, colour):
        """The dashboard of the car (0 red, 1 blue, 2 yellow: INDY.2 items 8-10, and the upper edge 5-7) as the
        driver loads it when the car is chosen (entry 73h)."""
        if colour == self.colour:
            return
        self.colour = colour
        gfx_driver.load_resources(self.ega, {4: self.items[4], 9: self.items[8 + colour], 11: self.items[11]})
        gfx_driver.blit_picture(self.ega, gfx_driver.DASHBOARD_OFFSET)

    def needles(self, m):
        """The needles of the dashboard (C693 and entry 58h): what changed since the last frame is erased and drawn again, so the
        record is made again when the dashboard or the memory of the car is a new one."""
        if (self.needles_for is not m) or m[gauges.RECORD] != gauges.TYPE_BASE[self.colour]:
            m.data[0x348A] = self.colour
            gauges.initialise(m)
            self.needles_for = m
        gauges.update(m)
        gfx_driver.set_colour(self.ega, 0x0F00)
        gauges.draw(self.ega, m, self.code)

    def render(self, m):
        """Draw the frame of the view of the car in the memory `m`; return the picture (rows of 0-15)."""
        self.set_colour(min(m[0x348A], 2))               # the car (its gearing, 348Ah, chooses the dashboard)
        gfx_driver.initialise_memory(m)
        gfx_driver.advance_texture(m)
        view = scene.Scene(self.ega, m, self.stack)
        scene.draw_cockpit(view, self.directory, self.code, self.stack.data)
        self.needles(m)
        gfx_driver.draw_tyres(self.ega, m, self.sprites, self.state, self.colour)
        gfx_driver.draw_hood(self.ega, m)
        status_bar.clear(self.ega)
        status_bar.draw(self.ega, m, self.code)
        self.flag = status_bar.flag_state(m, self.flag)
        status_bar.draw_flag(self.ega, m, self.code, self.flag)

    def ppm(self, picture=None):
        """The screen as a PPM image (what tkinter reads), straight from the four planes."""
        rows = np.arange(HEIGHT)[:, None] * 40 + np.arange(WIDTH // 8)[None, :]
        index = np.zeros((HEIGHT, WIDTH), dtype=np.uint8)
        for number, plane in enumerate(self.ega.planes):
            bytes_ = np.frombuffer(bytes(plane[:HEIGHT * 40]), dtype=np.uint8)[rows]
            bits = np.unpackbits(bytes_, axis=1)
            index |= (bits << number).astype(np.uint8)
        rgb = np.array(self.colours, dtype=np.uint8)[index]
        return b"P6 %d %d 255\n" % (WIDTH, HEIGHT) + rgb.tobytes()
