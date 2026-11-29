#!/usr/bin/env python3
"""Compare the behaviour of two DOS executables on the same cases, in DOSBox-X.

Usage: compare.py ORIGINAL.exe CANDIDATE.exe CASES_FOLDER [--summary]

Each case is NAME.lvl, plus NAME.cmd if present. The program is run as
    PROG Cnnn.LVL Cnnn.CMD Cnnn.OUT
Exit code, console output and the produced file are compared.
"""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

CODES = [*range(17), 255]


def run(exe, cases):
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        shutil.copy(exe, d / "PROG.EXE")
        bat = ["@ECHO OFF"]
        for i, case in enumerate(cases):
            n = f"C{i:03d}"
            for ext in ("lvl", "cmd"):
                src = case.with_suffix("." + ext)
                if src.exists():
                    shutil.copy(src, d / f"{n}.{ext.upper()}")
            bat.append(f"PROG.EXE {n}.LVL {n}.CMD {n}.OUT > {n}.TXT")
            # Redirection applies even when IF is false: set a variable, then ECHO once.
            bat += [f"IF ERRORLEVEL {c} SET EC={c}" for c in CODES]
            bat.append(f"ECHO e%EC%x>{n}.EC")
        bat.append("ECHO ok>DONE.TXT")
        (d / "RUN.BAT").write_bytes("\r\n".join(bat + [""]).encode())
        env = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        cmd = ["dosbox-x", "-defaultconf", "-nopromptfolder", "-fastlaunch", "-silent",
               "-exit", "-set", "cpu cycles=max",
               "-c", f'mount c "{d}"', "-c", "c:", "-c", "call RUN.BAT", "-c", "exit"]
        try:
            subprocess.run(cmd, cwd=d, env=env, timeout=60 + 5 * len(cases),
                           stdin=subprocess.DEVNULL, capture_output=True)
        except subprocess.TimeoutExpired:
            print(f"{exe}: timed out (program hung?)")
        files = {p.name.upper(): p for p in d.iterdir()}
        read = lambda n: files[n].read_bytes() if n in files else None
        res = [tuple(read(f"C{i:03d}.{e}") for e in ("EC", "TXT", "OUT")) for i in range(len(cases))]
        return res, "DONE.TXT" in files


def main():
    args = [a for a in sys.argv[1:] if a != "--summary"]
    quiet = "--summary" in sys.argv
    if len(args) != 3:
        sys.exit(__doc__)
    orig, cand, folder = map(Path, args)
    cases = sorted(folder.glob("*.lvl"))
    if not cases:
        sys.exit("No cases found")
    a, done = run(orig.resolve(), cases)
    if not done or any(not (r[0] or b"").strip() for r in a):
        sys.exit("The original did not complete all cases: comparison is invalid")
    b, _ = run(cand.resolve(), cases)
    ok = 0
    for case, x, y in zip(cases, a, b):
        diffs = []
        for label, p, q in zip(("exit", "text", "file"), x, y):
            if p == q:
                continue
            if label == "file" and p is not None and q is not None:
                at = next((i for i, (m, n) in enumerate(zip(p, q)) if m != n), min(len(p), len(q)))
                diffs.append(f"file: first differing byte at {at} (lengths {len(p)}/{len(q)})")
            else:
                diffs.append(f"{label}: expected {p!r:.60}, got {q!r:.60}")
        ok += not diffs
        if not quiet:
            print(f"{case.stem:10} {'OK' if not diffs else '; '.join(diffs)}")
    print(f"Identical cases: {ok}/{len(cases)}")
    sys.exit(0 if ok == len(cases) else 1)


if __name__ == "__main__":
    main()
