"""The rebuilt demo (`engine/demo.py`) runs by itself: the six sections of the schedule, the crash of the player's car in the last one, and the restart of the race
after 900 frames. The comparison with the running game is `live/live_demo.py` (the first 271 frames and frames 582-881, with the crash, were identical)."""
import sys

from indy500.engine.demo import COUNTER, Demo, SECTIONS, TEXT, VIEW
from indy500.field import special
from indy500.race import car_choice
from indy500.race.laps import PLAYER


def main():
    demo = Demo(2526)
    sections, crashed_at, restarts = [], None, 0
    for frame in range(1000):
        before = demo.m[COUNTER]
        demo.step()
        m = demo.m
        if m[COUNTER] < before:
            restarts += 1
        sections.append((m.data[TEXT], m.data[VIEW]))
        if crashed_at is None and m[PLAYER + 0x26] == special.CRASH:
            crashed_at = m[COUNTER]
    assert [(t, v) for _, t, v in SECTIONS] == [sections[end - 1] for end in (0x96, 0x12C, 0x1C2, 0x258, 0x2EE, 0x384)], "the sections of the schedule"
    assert 0x2EF <= crashed_at <= 0x2EF + 8, f"the player's car crashes at the start of the last section, not at {crashed_at}"
    assert restarts == 1, "the race starts again after 900 frames"
    assert demo.m[0x2E76] > 0
    assert demo.m[car_choice.PLAYER_LIVERY] == car_choice.LIVERY[1], "the player's car is blue in the demo"
    print(f"demo: 1000 frames, the sections {len(SECTIONS)}, the crash of the player's car at frame {crashed_at}, one restart")


def dashboard_after_replay():
    """The view of the car after the replay (or the demo) shows the dashboard again, not the TV band that the replay draws in its place."""
    import numpy as np
    from indy500.frontends.game.cockpit import Cockpit
    from indy500.engine.game import Game, starting_state
    from indy500.replay import demo as replay_demo
    game = Game(starting_state("DEFSET.1"))
    used, fresh = Cockpit(), Cockpit()
    demo = Demo(5, prepare=replay_demo.start)
    demo.step()
    replay_demo.frame(demo.m, demo.buffer, used.stack)
    used.render_replay(demo.m, None, demo=True)
    used.render(game.m)
    fresh.render(game.m)
    assert np.array_equal(used.index[150:], fresh.index[150:]), "the dashboard is drawn again after the replay"
    # and the other way: the bar of the view of the car does not stay under the header of the replay
    again = Cockpit()
    again.render(game.m)
    again.render_replay(demo.m, None)
    clean = Cockpit()
    clean.render_replay(demo.m, None)
    assert np.array_equal(again.index[:24], clean.index[:24]), "the header of the replay is on a clean bar"
    print("dashboard after the demo: as in a new view")


if __name__ == "__main__":
    dashboard_after_replay()
    sys.exit(main())
