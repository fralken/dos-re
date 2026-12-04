"""Summarize the code executed in a Spice86 session of Indianapolis 500.

Usage: coverage.py DUMP_FOLDER   (the folder that holds spice86dumpCfgBlocks.json)
Region boundaries are specific to INDYU.EXE.
"""
import collections, json, pathlib, re, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "scripts"))      # compare_sessions.py is a tool of dos-re
from compare_sessions import executed

LOAD = 0x017D0  # linear address where the program image is loaded
data = json.load(open(sys.argv[1] + "/spice86dumpCfgBlocks.json"))
ran = executed(sys.argv[1])
code, variants = {}, collections.defaultdict(set)
bios = odd = 0
for block in data["blocks"]:
    seg, off = (int(x, 16) for x in block["entry"].split(":"))
    if seg >= 0xA000:
        bios += 1
        continue
    for ins in block["asm"]:
        raw = ins.split("|")[0].replace(" ", "")
        if not re.fullmatch(r"(?:[0-9A-Fa-f]{2})+", raw):
            odd += 1
            break  # unknown length: the rest of the block cannot be placed
        size = len(raw) // 2
        if (f"{seg:04X}:{off:04X}", raw.upper()) not in ran:  # never executed
            off += size
            continue
        linear = seg * 16 + off - LOAD
        variants[linear].add(raw.upper())
        for i in range(size):
            code[linear + i] = seg
        off += size
print("blocks", len(data["blocks"]), "bios blocks", bios, "unparsed", odd)
print("executed bytes", len(code), "instruction addresses", len(variants))
for name, lo, hi in (("seg 0000", 0, 0xCDF0), ("seg 0CDF", 0xCDF0, 0x14830), ("data/stack", 0x14830, 0x24280),
                     ("upper area", 0x24280, 0x2FC70), ("beyond image", 0x2FC70, 0x100000)):
    n = sum(lo <= a < hi for a in code)
    print(f"{name:13} {n:6} bytes of {hi - lo}")
changed = {a: v for a, v in variants.items() if len(v) > 1}
print("addresses with more than one instruction encoding (modified code):", len(changed))
for a in sorted(changed)[:8]:
    print(f"  {a:05x}", sorted(changed[a])[:4])
