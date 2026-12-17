"""The view from the cockpit: the scene of the game, drawn by its own display lists and the rebuilt EGA
driver, for the driving program.

`Cockpit(m)` keeps a video model with the resources of the driver (the crowd, the dashboard) and
`render` draws a frame from the state of the car in the video model and `ppm` gives it as an image.
"""
import numpy as np

from indy500.replay import draw
from indy500.render3d import views
from indy500.core import fixed_math, messages
from indy500.core import archive, gamefiles, shapes
from indy500.drivers import palette
from indy500.drivers import gfx
from indy500.render3d import scene
from indy500.render3d import setup_bar, status_bar
from indy500.render3d import gauges
from indy500.replay import screen as replay_screen
from indy500.core.memory import Memory
from indy500.hardware.ega import Ega

# variables of the data segment used here
CAR = 0x348A

WIDTH, HEIGHT = 320, 200
BODY_COLOURS = (12, 9, 14)                      # the colour of the body of the red, blue and yellow car (the livery of `car_choice`)


class Cockpit:
    def __init__(self):
        self.ega = Ega()
        gfx.initialise(self.ega)
        data = self.data = gamefiles.read("INDY.2")
        self.items = {number: archive.item(data, number) for number in (4, 8, 9, 10, 11)}
        self.colour = None
        self.little_car = None
        self.needles_for = None
        self.flag = None
        self.set_colour(1)
        self.sprites = gfx.load_sprites(data)
        gauges.load_pieces(self.ega, data)
        self.little_car = setup_bar.load(self.ega, data, BODY_COLOURS[self.colour])     # the pictures of the views of the function keys
        self.state = {}
        self.directory = shapes.near_directory()
        self.far = shapes.far_records()
        self.code = palette.segment()
        self.stack = Memory(bytearray(fixed_math.stack_segment()))
        self.dac = palette.load()[1][2]
        self.state226, self.pending, self.backwards = 2, 0, False
        self.index = np.zeros((HEIGHT, WIDTH), dtype=np.uint8)

    def set_colour(self, colour):
        """The dashboard of the car (0 red, 1 blue, 2 yellow: INDY.2 items 8-10, and the upper edge 5-7) as the
        driver loads it when the car is chosen (entry 73h)."""
        if colour == self.colour:
            return
        self.colour = colour
        gfx.load_resources(self.ega, {4: self.items[4], 9: self.items[8 + colour], 11: self.items[11]})
        gfx.blit_picture(self.ega, gfx.DASHBOARD_OFFSET)
        if self.little_car is not None:                      # the pit board and the standings show the car of the team
            self.little_car = setup_bar.load(self.ega, self.data, BODY_COLOURS[colour])

    def needles(self, m):
        """The needles of the dashboard (C693 and entry 58h): what changed since the last frame is erased and drawn again, so the
        record is made again when the dashboard or the memory of the car is a new one."""
        if (self.needles_for is not m) or m[gauges.RECORD] != gauges.TYPE_BASE[self.colour]:
            m.data[CAR] = self.colour
            gauges.initialise(m)
            self.needles_for = m
        gauges.update(m)
        gfx.set_colour(self.ega, 0x0F00)
        gauges.draw(self.ega, m, self.code)

    def advance(self, m, ticks):
        """The timer interrupt of the game, `ticks` times (60 a second): the colours 1-3 (the tread of the tyres) and the
        texture of the crowd turn with the speed of the wheel, and the tick counter of the game goes on (1196: the messages of the status bar count
        their time with it). The steps of the colour cycle are counted for `show_colours`."""
        gfx.initialise_memory(m)
        m[messages.TICKS] = m[messages.TICKS] + ticks
        for _ in range(ticks):
            calls = gfx.timer_tick(m)
            self.pending += calls
            self.backwards = calls == 2 or (self.backwards and calls == 0)

    def show_colours(self):
        """The step of the colour cycle to show now. The game takes a step at every tick of the timer (60 a second) at any speed
        above 5 mph, two steps for a wheel that turns backwards, and its screen is drawn as often. Here the window may be late
        (the scene is drawn 15 times a second) and a delay would make the steps jump by two, which looks like a cycle that goes
        the other way: so a picture takes one step of the cycle whatever the steps that were due, two if the wheel turns backwards."""
        if self.pending:
            step = 2 if self.backwards else 1
            self.state226 = self.next_state(step)
            self.pending = 0
        return self.state226

    def next_state(self, steps):
        """The state of the cycle after `steps` calls of 34h (226h goes 2, 1, 3, 2...)."""
        order = (2, 1, 3)
        return order[(order.index(self.state226) + steps) % 3]

    def render(self, m, item=0):
        """Draw the frame of the view of the car in the memory `m` into the planes; `item` is what the status bar shows (0 the lap information, else the
        item selected by a function key, `9851`)."""
        self.set_colour(min(m[CAR], 2))               # the car (its gearing, 348Ah, chooses the dashboard)
        gfx.initialise_memory(m)
        stack = getattr(m, "stack", None) or self.stack      # the stack segment of the car: its effects have their points in it
        view = scene.Scene(self.ega, m, stack)
        views.draw_cockpit(view, self.directory, self.code, stack.data)
        self.needles(m)
        gfx.draw_tyres(self.ega, m, self.sprites, self.state, self.colour)
        gfx.draw_hood(self.ega, m)
        status_bar.clear(self.ega)
        m[status_bar.VIEW] = item                            # 0CDB: the original copies the selected item to the view at every frame
        status_bar.draw(self.ega, m, self.code)
        if item:
            bar = setup_bar.Bar(self.ega, m, self.code, self.little_car)
            bar.draw(item)
            bar.text.colour(0xF)
            bar.update(item)
        self.flag = status_bar.flag_state(m, self.flag)
        status_bar.draw_flag(self.ega, m, self.code, self.flag)
        status_bar.messages(self.ega, m, self.code)              # A046 at the end of the frame: the message of an event over the bar
        self.convert()

    def render_replay(self, m, stack=None, prepared=False, demo=False):
        """Draw a frame of the Instant Replay (the scene with the camera and the cars of the tape); `demo` has the header of the demo of the opening."""
        gfx.initialise_memory(m)
        view = scene.Scene(self.ega, m, stack or self.stack)
        draw.draw_replay(view, self.directory, self.code, (stack or self.stack).data, prepared, self.far)
        status_bar.clear(self.ega)                          # the 24 rows of the bar: what the view of the car drew there is gone before the header
        (replay_screen.draw_demo_header if demo else replay_screen.draw_header)(self.ega, m, self.code)
        gfx.blit_picture(self.ega, gfx.TV_BAND_OFFSET)      # entry 55h: the band of the TV view, as the replay shows it from its start (0C87)
        self.colour, self.needles_for = None, None           # the band replaced the dashboard: the view of the car loads it and draws the needles again
        if not demo:                                         # A046: not in the demo (0272 = 1); PAUSED when the tape is paused
            status_bar.messages(self.ega, m, self.code)
        self.convert()

    def render_ceremony(self, m, screen):
        """The victory ceremony (BECD): the screen 0, 1 or 2 is two pictures of INDY.2 (entry 7Ch, numbers 4+2s and 5+2s) in the colours of the car `348A`, the band of the
        TV view (55h) and the bar of the standings (3B89 with bx = 3Ch sets the view 1, 4E4C draws its title and the pieces)."""
        gfx.initialise_memory(m)
        for number in (4 + 2 * screen, 5 + 2 * screen):
            index = gfx.CEREMONY_ITEM + number - 4
            if index not in self.items:
                self.items[index] = archive.item(self.data, index)
            gfx.draw_picture(self.ega, self.items[index][:gfx.CEREMONY_SIZE], number, 0, m[CAR])
        gfx.blit_picture(self.ega, gfx.TV_BAND_OFFSET)
        self.colour, self.needles_for = None, None           # the dashboard is gone from the page, as after the replay
        status_bar.clear(self.ega)
        m[status_bar.VIEW] = 1
        status_bar.draw(self.ega, m, self.code)
        bar = setup_bar.Bar(self.ega, m, self.code, self.little_car)
        bar.draw(1)
        bar.text.colour(0xF)
        bar.update(1)
        self.convert()

    def begin_wipe(self, m, stack=None):
        """The end of the tape: the picture on the screen is kept, the next frame is drawn into the hidden page and the line of entry 64h will bring it in."""
        old = [bytes(plane[:gfx.HIDDEN_PAGE]) for plane in self.ega.planes]
        self.render_replay(m, stack)
        for plane, kept in zip(self.ega.planes, old):
            screen = 200 * gfx.ROW_BYTES
            plane[gfx.HIDDEN_PAGE:gfx.HIDDEN_PAGE + screen] = plane[:screen]
            plane[:gfx.HIDDEN_PAGE] = kept
        self.convert()

    def wipe(self, row):
        """One step of the rolling line: two scan lines from the hidden page, two lines of colour 15 below."""
        gfx.wipe_line(self.ega, row, self.code)
        self.convert()

    def convert(self):
        rows = np.arange(HEIGHT)[:, None] * 40 + np.arange(WIDTH // 8)[None, :]
        self.index = np.zeros((HEIGHT, WIDTH), dtype=np.uint8)
        for number, plane in enumerate(self.ega.planes):
            bytes_ = np.frombuffer(bytes(plane[:HEIGHT * 40]), dtype=np.uint8)[rows]
            self.index |= (np.unpackbits(bytes_, axis=1) << number).astype(np.uint8)

    def table(self, state=None):
        """The colour of each of the 16 pixel values; the palette registers 1-3 turn with the wheels (the original
        sets them at every tick of the timer, a step of the cycle `state`, the value of 226h)."""
        dac = self.dac
        registers = [0, *gfx.CYCLES[state or self.state226], *range(4, 16)]
        return [dac[r] if r < 8 else dac[r + 8] for r in registers]

    def ppm(self, state=None):
        """The last frame as a PPM image (what tkinter reads) with the colours of a step of the cycle."""
        rgb = np.array(self.table(state), dtype=np.uint8)[self.index]
        return b"P6 %d %d 255\n" % (WIDTH, HEIGHT) + rgb.tobytes()
