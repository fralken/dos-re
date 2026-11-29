"""Compare the code executed in several Spice86 sessions.

Usage: compare_sessions.py NAME=DUMP_FOLDER ...

Addresses are shown as segment:offset relative to the load segment of the program.
A routine is the target of an observed call; its instructions are merged over all sessions.
"""
import collections, itertools, json, re, sys
from pathlib import Path

LOAD_SEGMENT = 0x017D


def executed(folder):
    """Return {(address, bytes)} of the instructions that really ran.

    The block dump also lists instructions that were only decoded ahead of time; the
    reload dump marks those as speculative.
    """
    nodes = json.loads((Path(folder) / "spice86dumpCfgReload.json").read_text())["nodes"]
    return {(n["addr"], n["bytes"].replace(" ", "").upper())
            for n in nodes if n["type"] == "instruction" and not n.get("speculative")}


def load(folder):
    """Return {linear address: text} of executed instructions and the routine owning each."""
    folder = Path(folder)
    blocks = json.loads((folder / "spice86dumpCfgBlocks.json").read_text())["blocks"]
    parts = json.loads((folder / "spice86dumpCfgPartitions.json").read_text())["partitions"]
    ran = executed(folder)
    code, by_block = {}, {}
    for block in blocks:
        seg, off = (int(x, 16) for x in block["entry"].split(":"))
        if seg >= 0xA000:
            continue
        addresses = []
        for ins in block["asm"]:
            raw, _, text = ins.partition("|")
            raw = raw.replace(" ", "")
            if not re.fullmatch(r"(?:[0-9A-Fa-f]{2})+", raw):
                break  # unknown length: the rest of the block cannot be placed
            if (f"{seg:04X}:{off:04X}", raw.upper()) in ran:
                code[seg * 16 + off] = (seg, off, text)
                addresses.append(seg * 16 + off)
            off += len(raw) // 2
        by_block[block["id"]] = addresses
    owner = {}
    for part in parts:
        entries = [e["address"] for e in part["entries"] if e["kind"] == "functionEntry"]
        if entries:
            for block in part["blocks"]:
                for address in by_block.get(block, []):
                    owner[address] = min(entries)
    return code, owner


def label(address):
    seg, off = (int(x, 16) for x in address.split(":"))
    return f"{(seg - LOAD_SEGMENT) & 0xFFFF:04X}:{off:04X}"


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    sessions, code, owner = {}, {}, {}
    for arg in sys.argv[1:]:
        name, folder = arg.split("=", 1)
        c, o = load(folder)
        sessions[name] = set(c)
        code.update(c)
        owner.update(o)
    names = list(sessions)
    everything = set().union(*sessions.values())
    print(f"instructions seen in at least one session: {len(everything)}; "
          f"in all sessions: {len(set.intersection(*sessions.values()))}")
    print("\nrow minus column (instructions)")
    print(" " * 8 + "".join(f"{n:>8}" for n in names) + "   only here")
    for a in names:
        others = set().union(*(sessions[b] for b in names if b != a))
        print(f"{a:8}" + "".join(f"{len(sessions[a] - sessions[b]):8}" for b in names)
              + f"{len(sessions[a] - others):12}")
    groups = collections.defaultdict(set)
    for address in everything:
        groups[tuple(n for n in names if address in sessions[n])].add(address)
    print("\ninstructions by the exact set of sessions that ran them")
    for key, members in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        print(f"  {len(members):6}  {'+'.join(key)}")
    routines = collections.defaultdict(set)
    for address in everything:
        routines[owner.get(address, "?")].add(address)
    print(f"\nroutines: {len(routines) - ('?' in routines)}")
    for key, members in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        if len(key) == len(names):
            continue
        rows = []
        for routine, addresses in routines.items():
            n = len(addresses & members)
            if routine != "?" and n >= 15:
                texts = [code[a][2].lower() for a in addresses]
                traits = collections.Counter(t.split()[0] for t in texts)
                rows.append((n, label(routine), len(addresses), traits["mul"] + traits["imul"],
                             traits["div"] + traits["idiv"], traits["in"] + traits["out"], traits["int"]))
        if rows:
            print(f"\n== {'+'.join(key)}: routines with at least 15 instructions of this group")
            print("   routine     in group  total  mul  div  port  int")
            for n, r, total, m, d, p, i in sorted(rows, reverse=True)[:14]:
                print(f"   {r}  {n:8} {total:6} {m:4} {d:4} {p:5} {i:4}")


if __name__ == "__main__":
    main()
