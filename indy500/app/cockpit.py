"""The view from the cockpit: the scene of the game, drawn by its own display lists and the rebuilt EGA
driver, for the driving program.

`Cockpit(m)` keeps a video model with the resources of the driver (the crowd, the dashboard) and
`render` draws a frame from the state of the car in the video model and `ppm` gives it as an image.
"""
import numpy as np

from indy500.sim import archive, gamefiles, gfx_driver, palette, scene, shapes
from indy500.sim import wall_response as w
from indy500.sim.ega import Ega

WIDTH, HEIGHT = 320, 200


class Cockpit:
    def __init__(self):
        self.ega = Ega()
        gfx_driver.initialise(self.ega)
        data = gamefiles.read("INDY.2")
        gfx_driver.load_resources(self.ega, {number: archive.item(data, number) for number in (4, 9, 11)})
        gfx_driver.blit_picture(self.ega, gfx_driver.DASHBOARD_OFFSET)
        self.sprites = gfx_driver.load_sprites(data)
        self.state = {}
        self.directory = shapes.near_directory()
        self.code = palette.segment()
        self.stack = w.Memory(bytearray(scene.stack_segment()))
        colours = palette.load()[1][2]
        self.colours = [colours[i] if i < 8 else colours[i + 8] for i in range(16)]

    def render(self, m):
        """Draw the frame of the view of the car in the memory `m`; return the picture (rows of 0-15)."""
        gfx_driver.initialise_memory(m)
        gfx_driver.advance_texture(m)
        view = scene.Scene(self.ega, m, self.stack)
        scene.draw_cockpit(view, self.directory, self.code, self.stack.data)
        gfx_driver.draw_tyres(self.ega, m, self.sprites, self.state)
        gfx_driver.draw_hood(self.ega, m)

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
