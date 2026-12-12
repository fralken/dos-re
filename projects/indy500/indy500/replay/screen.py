"""The header of the Instant Replay screen (original 0000:9FF0): "CAMERA REPLAY  VIEW: IN CAR / BEHIND / TRACK / TV / SKY / LEADER (or CRASH)", the view
being shown in white, the others in grey. The texts are command lists in the data segment that `Text.run` (5FDE) draws."""
from indy500.drivers.text import Text

VIEW_LIST, HEADER, GREY, WHITE, VIEW_TABLE, LAST_VIEW = 0x30AC, 0x308A, 0x30EA, 0x30ED, 0x3000, 0x300A
LEADER_TEXT, CRASH_TEXT, LEADER_FLAG, VIEW = 0x30D7, 0x30E1, 0x30AB, 0x2F4F


def draw_header(ega, m, code):
    text = Text(ega, m, code)
    views = m.data[VIEW_LIST]
    if views != 5:                                          # in a race the last view is the leader's, or the crash view
        m[LAST_VIEW] = LEADER_TEXT if m.data[LEADER_FLAG] == 1 else CRASH_TEXT
    text.run(HEADER)
    text.run(GREY)
    for view in range(views):
        if view == m.data[VIEW]:
            text.run(WHITE)
        text.run(m[VIEW_TABLE + 2 * view])
        text.run(GREY)


DEMO_TEXTS, COLOUR_WHITE = 0x3072, 0x0F00
DEMO_TEXT = 0x30F2                          # byte: the text of the demo's header (0: none)


def draw_demo_header(ega, m, code):
    """9FC5 with 0272 = 1: "DEMO / PRESS ESCAPE TO DRIVE" and the name of the view, the text of the section of the demo (`30F2` is the offset in the table at 3072)."""
    text = Text(ega, m, code)
    text.colour(0x0F)
    if m.data[DEMO_TEXT]:
        text.run(m[DEMO_TEXTS])        # the first two lines stay on the screen from the first section (the original does not redraw them)
    text.run(m[DEMO_TEXTS + m.data[DEMO_TEXT]])
