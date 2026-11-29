# Function status: bench/gems.exe

Compiler: Open Watcom, `wcc -ms -0 -os -s` (see `bench/rebuild/build.sh`).
Addresses are offsets in the code segment of the original. Names are our own.

| Address | Name | Status | Evidence | Notes |
|---|---|---|---|---|
| 0x0010 | `rnd` | verified | identical instructions; `compare.py`: 8/8 given and 1600/1600 random cases identical | `seed = seed*1103515245+12345`; returns `(seed>>16) % n` |
| 0x0043 | `set_video_mode` | verified | identical instructions; `compare.py`: 8/8 given and 1600/1600 random cases identical (screen dump needs mode 13h) | `int86(0x10)`, AH=0. The return to mode 3 is not visible in any output |
| 0x0064 | `load_level` | verified | identical instructions; `compare.py`: 8/8 given and 1600/1600 random cases identical; `check_args.py`: missing level | 8-byte header `GM1`, x, y, enemies, seed (16 bit); 240 tiles; 5 bytes per enemy |
| 0x018d | `is_blocked` | verified | identical instructions; `compare.py`: 8/8 given and 1600/1600 random cases identical | Outside the map or wall |
| 0x01bb | `lose_life` | verified | identical instructions; `compare.py`: 8/8 given and 1600/1600 random cases identical | Back to start, -250 points, state 2 (lost) at 0 lives |
| 0x01e4 | `move_player` | verified | identical instructions; `compare.py`: 8/8 given and 1600/1600 random cases identical; long case (turn > 32767) | U D L R Q; any other character costs 1 point. Gem: `100 + turn/4*3`; exit: `lives*1000` |
| 0x02c3 | `move_enemy` | verified | identical instructions; `compare.py`: 8/8 given and 1600/1600 random cases identical | Type 1 random, 2 chaser (odd turns), others patrol and bounce |
| 0x037a | `check_collision` | verified | identical instructions; `compare.py`: 8/8 given and 1600/1600 random cases identical | At most one life per call |
| 0x03ad | `fill_rect` | verified | identical instructions; `compare.py`: 8/8 given and 1600/1600 random cases identical (screen dump) | `_fmemset` per row on A000:0000 |
| 0x03f2 | `draw_screen` | verified | 137/144 instructions identical; `compare.py`: 8/8 given and 1600/1600 random cases identical (screen dump) | Only difference: the stack slots of the temporaries `x*16` and `y*16` are swapped |
| 0x053b | `update_checksum` | verified | identical instructions; `compare.py`: 8/8 given and 1600/1600 random cases identical | 16-bit rolling hash, stored in the result file |
| 0x059a | `write_result` | unknown | | |
| 0x0664 | `main` | unknown | | |

