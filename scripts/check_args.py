#!/usr/bin/env python3
"""Compare two DOS executables on argument and file errors, which compare.py cannot reach.

Usage: check_args.py ORIGINAL.exe CANDIDATE.exe
"""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COMMAND_LINES = {
    "no arguments": "",
    "one argument": "WIN.LVL",
    "two arguments": "WIN.LVL WIN.CMD",
    "four arguments": "WIN.LVL WIN.CMD OUT.BIN EXTRA",
    "missing level": "NOFILE.LVL WIN.CMD OUT.BIN",
    "missing commands": "WIN.LVL NOFILE.CMD OUT.BIN",
    "unwritable result": "WIN.LVL WIN.CMD NODIR\\OUT.BIN",
    "success": "WIN.LVL WIN.CMD OUT.BIN",
}


def run(exe, arguments):
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        shutil.copy(exe, d / "PROG.EXE")
        for ext in ("lvl", "cmd"):
            shutil.copy(ROOT / f"bench/cases/win.{ext}", d / f"WIN.{ext.upper()}")
        bat = ["@ECHO OFF", f"PROG.EXE {arguments} > TEXT.TXT"]
        bat += [f"IF ERRORLEVEL {c} SET EC={c}" for c in [*range(17), 255]]
        bat.append("ECHO e%EC%x>CODE.TXT")
        (d / "RUN.BAT").write_bytes("\r\n".join(bat + [""]).encode())
        env = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        subprocess.run(["dosbox-x", "-defaultconf", "-nopromptfolder", "-fastlaunch", "-silent",
                        "-exit", "-c", f'mount c "{d}"', "-c", "c:", "-c", "call RUN.BAT", "-c", "exit"],
                       cwd=d, env=env, timeout=60, stdin=subprocess.DEVNULL, capture_output=True)
        files = {p.name.upper(): p.read_bytes() for p in d.iterdir() if p.is_file()}
        return tuple(files.get(n) for n in ("CODE.TXT", "TEXT.TXT", "OUT.BIN"))


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    original, candidate = (Path(a).resolve() for a in sys.argv[1:])
    ok = 0
    for name, arguments in COMMAND_LINES.items():
        a, b = run(original, arguments), run(candidate, arguments)
        if a[0] is None:
            sys.exit(f"The original did not complete '{name}': comparison is invalid")
        ok += a == b
        print(f"{name:20} {'OK' if a == b else 'DIFFERENT'}  {a[0].strip().decode()} {a[1]!r:.50}")
    print(f"Identical: {ok}/{len(COMMAND_LINES)}")
    sys.exit(0 if ok == len(COMMAND_LINES) else 1)


if __name__ == "__main__":
    main()
