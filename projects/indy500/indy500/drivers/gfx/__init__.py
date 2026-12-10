"""The EGA graphics driver of the game (the second code segment, entries at 0Dh-7Eh), rebuilt.

The driver paints on the planar memory of `sim/ega.Ega` through the graphics controller, as
the original does: the colour is the set/reset register, the edges of a span use the bit mask, and
the body of a span is filled with `rep stosb`. The state is in the data segment of the game
(a `Memory`): 12h the segment of the page that is drawn on, 24h and 26h the first and last
row of the polygon, 28h and 2Ah the addresses of the tables of the left and the right edge (one
word per row), as the main code fills them. The screen starts 24 rows down (offset 3C0h) and a
row is 40 bytes.

The entries of the driver are in the modules of this package; this file gathers them, so that `gfx.fill_polygon(...)` and the like keep working."""
from .common import *  # noqa: F401,F403
from .lines import *  # noqa: F401,F403
from .fill import *  # noqa: F401,F403
from .cars import *  # noqa: F401,F403
from .cockpit import *  # noqa: F401,F403
from .timer import *  # noqa: F401,F403
from .sky import *  # noqa: F401,F403
from .wipe import *  # noqa: F401,F403
from .picture import *  # noqa: F401,F403
