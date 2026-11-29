# Function status: bench/gems.exe

Compiler: Open Watcom, `wcc -ms -0 -os -s` (see `bench/rebuild/build.sh`).
Addresses are offsets in the code segment of the original. Names are our own.

| Address | Name | Status | Evidence | Notes |
|---|---|---|---|---|
| 0x0010 | `rnd` | verified | identical instructions; `compare.py`: 8/8 given and 1600/1600 random cases identical | `seed = seed*1103515245+12345`; returns `(seed>>16) % n` |
| 0x0043 | `set_video_mode` | verified | identical instructions; `compare.py`: 8/8 given and 1600/1600 random cases identical (screen dump needs mode 13h) | `int86(0x10)`, AH=0. The return to mode 3 is not visible in any output |
| 0x0064 | `load_level` | verified | identical instructions; `compare.py`: 8/8 given and 1600/1600 random cases identical; `check_args.py`: missing level | 8-byte header `GM1`, x, y, enemies, seed (16 bit); 240 tiles; 5 bytes per enemy |
| 0x018d | `is_blocked` | unknown | | |
| 0x01bb | `lose_life` | unknown | | |
| 0x01e4 | `move_player` | unknown | | |
| 0x02c3 | `move_enemy` | unknown | | |
| 0x037a | `check_collision` | unknown | | |
| 0x03ad | `fill_rect` | unknown | | |
| 0x03f2 | `draw_screen` | unknown | | |
| 0x053b | `update_checksum` | unknown | | |
| 0x059a | `write_result` | unknown | | |
| 0x0664 | `main` | unknown | | |

