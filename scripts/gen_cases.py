#!/usr/bin/env python3
"""Generate random cases for compare.py.

Usage: gen_cases.py FOLDER [COUNT] [SEED]

Most levels are valid, with varied densities and enemy behaviours; about one in
eight is damaged in a way the loader has to deal with.
"""
import random, sys
from pathlib import Path

W, H = 20, 12


def level(rng):
    border = rng.random() < 0.6
    weights = rng.choice([
        (70, 15, 10, 3, 2),   # ordinary
        (20, 5, 70, 0, 5),    # many gems: large scores
        (40, 5, 0, 5, 50),    # no gems, many exits: quick wins
        (50, 10, 5, 30, 5),   # many traps: quick losses
        (90, 5, 3, 0, 2),     # open field
    ])
    tiles = [[rng.choices(range(5), weights)[0] for _ in range(W)] for _ in range(H)]
    if border:
        for y in range(H):
            for x in range(W):
                if x in (0, W - 1) or y in (0, H - 1):
                    tiles[y][x] = 1
    if rng.random() < 0.15:    # a single gem next to the start, then an exit
        tiles = [[0 if t in (2, 3) else t for t in row] for row in tiles]
    px, py = rng.randrange(1, W - 1), rng.randrange(1, H - 1)
    if rng.random() < 0.1:
        px, py = rng.choice([0, W - 1]), rng.randrange(H)
    count = rng.choice([0, 1, 2, 3, 4, 5, 6, 6])
    enemies = bytearray()
    for _ in range(count):
        if rng.random() < 0.35:    # start close to the player
            ex = min(W - 1, max(0, px + rng.randint(-2, 2)))
            ey = min(H - 1, max(0, py + rng.randint(-2, 2)))
        else:
            ex, ey = rng.randrange(W), rng.randrange(H)
        steps = [0, 1, 255] if rng.random() < 0.8 else [2, 3, 127, 128, 200, 254]
        kind = rng.choice([0, 1, 1, 2, 2, 3, rng.randrange(256)])
        enemies += bytes([ex, ey, rng.choice(steps), rng.choice(steps), kind])
    header = bytearray(b"GM1" + bytes([px, py, count, rng.randrange(256), rng.randrange(256)]))
    body = bytearray(t for row in tiles for t in row)
    data = header + body + enemies

    if rng.random() < 0.125:
        damage = rng.randrange(9)
        if damage == 0:
            data[rng.randrange(3)] ^= 1 + rng.randrange(255)
        elif damage == 1:
            data[3] = rng.choice([W, W + 1, 128, 255])
        elif damage == 2:
            data[4] = rng.choice([H, H + 1, 128, 255])
        elif damage == 3:
            data[5] = rng.choice([7, 8, 128, 255])
        elif damage == 4:
            data[8 + rng.randrange(W * H)] = rng.choice([5, 6, 128, 255])
        elif damage == 5:
            data = data[:rng.choice([0, 3, 7, 8, 100, 247])]
        elif damage == 6 and count:
            data = data[:len(data) - rng.randrange(1, 6)]
        elif damage == 7 and count:
            data[248 + 5 * rng.randrange(count) + rng.randrange(2)] = rng.choice([W, 255])
        else:
            data += bytes(rng.randrange(256) for _ in range(rng.randrange(1, 20)))
    return bytes(data)


def commands(rng):
    length = rng.choice([0, 1, 5, 20, 60, 150, 400])
    letters = b"UDLR.\r\nQ x"
    weights = rng.choice([(20, 20, 20, 20, 8, 3, 3, 0, 1, 1),
                          (20, 20, 20, 20, 8, 2, 2, 1, 1, 1),
                          (3, 3, 3, 3, 80, 2, 2, 0, 2, 2)])
    data = bytearray(rng.choices(letters, weights, k=length))
    if data and rng.random() < 0.1:    # arbitrary bytes, including NUL and ^Z
        for _ in range(5):
            data[rng.randrange(len(data))] = rng.choice([0, 26, 128, 255, ord("u"), ord("q")])
    return bytes(data)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    folder = Path(sys.argv[1])
    count = int(sys.argv[2]) if len(sys.argv) > 2 else 100
    seed = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    folder.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    for i in range(count):
        stem = folder / f"g{seed:02d}_{i:03d}"
        stem.with_suffix(".lvl").write_bytes(level(rng))
        stem.with_suffix(".cmd").write_bytes(commands(rng))


if __name__ == "__main__":
    main()
