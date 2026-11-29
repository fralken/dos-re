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
| 0x059a | `write_result` | verified | identical instructions; `compare.py`: 8/8 given and 1600/1600 random cases identical; `check_args.py`: unwritable result | A failing `fwrite` or `fclose` (e.g. disk full) was not tested |
| 0x0664 | `main` | verified | identical instructions; `compare.py`: 8/8 given and 1600/1600 random cases identical; `check_args.py` 8/8 | Exit codes: 0 ok, 1 usage, 2 level, 3 commands, 4 result |

Library code (Open Watcom run-time) starts at `0x073b`.

## Reproducing the checks

    bench/rebuild/build.sh
    scripts/funcdiff.py -v
    scripts/compare.py bench/gems.exe bench/rebuild/rebuilt.exe bench/cases
    scripts/check_args.py bench/gems.exe bench/rebuild/rebuilt.exe
    for s in 1 2 3 4 5 6 7 8; do
        scripts/gen_cases.py work/fuzz/s$s 200 $s
        scripts/compare.py bench/gems.exe bench/rebuild/rebuilt.exe work/fuzz/s$s --summary
    done

Branch coverage of the random and given cases was measured once with `gcov` on a
host build of the source (not of the original): all 132 branches were reached and
the only outcomes never taken were the four error paths covered by `check_args.py`.

The long case (50001 commands, gems taken after the turn counter wraps) was run
once with a larger time limit than `compare.py` allows: identical result file,
text and exit code. It is not stored in `bench/cases`.
