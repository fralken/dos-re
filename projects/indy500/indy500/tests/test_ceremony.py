"""The victory ceremony (`Cockpit.render_ceremony`): three different screens, the pictures in the colours of the car, the band at the bottom. The pictures themselves are
compared with the original in `test_gfx_picture` (entry 7Ch, three cars); a screenshot of the running game was compared by hand (see docs/menu.md)."""
import sys

import numpy as np

from indy500.engine.game import Game, starting_state
from indy500.frontends.game.cockpit import Cockpit


def main():
    game = Game(starting_state("DEFSET.1"))
    cockpit = Cockpit()
    images = []
    for screen in range(3):
        cockpit.render_ceremony(game.m, screen)
        images.append(cockpit.index.copy())
    assert all(not np.array_equal(images[a], images[b]) for a, b in ((0, 1), (0, 2), (1, 2))), "three different screens"
    assert all(np.array_equal(image[150:], images[0][150:]) for image in images), "the same band at the bottom"
    assert all(len(np.unique(image[24:148])) > 8 for image in images), "the pictures are drawn"
    game.m.data[0x348A] = 0
    cockpit.render_ceremony(game.m, 0)
    assert not np.array_equal(cockpit.index[24:148], images[0][24:148]), "the red car has other colours than the blue one"
    print("ceremony: three screens, band, colours of the car")


if __name__ == "__main__":
    sys.exit(main())
