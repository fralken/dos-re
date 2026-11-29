#!/usr/bin/env python3
"""Compare the instructions of a rebuilt executable with the original, per function.

Usage: funcdiff.py [-v] [FUNCTION...]

Original function and library addresses come from docs/functions.md and the
tables below; rebuilt addresses come from the linker map. Code and data
addresses are replaced by symbol names, so only real differences are reported.
"""
import difflib, re, struct, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ORIGINAL = ROOT / "bench/gems.exe"
REBUILT = ROOT / "bench/rebuild/rebuilt.exe"
MAP = ROOT / "bench/rebuild/rebuilt.map"
USER_END = 0x73B  # first byte after the last user function in the original

ORIGINAL_LIBRARY = {
    0x73C: "__U4M", 0x754: "__I4D", 0x79D: "__U4D", 0x8C1: "int86_", 0xAB0: "fopen_",
    0xB4D: "fread_", 0xC97: "memcmp_", 0xD52: "fclose_", 0xD74: "_fmemset_",
    0xD8B: "fwrite_", 0xEED: "_fmemcpy_", 0xF12: "puts_", 0xFED: "fgetc_",
    0x106C: "printf_",
}
# Global variables of the original: address -> (name in the rebuild, size)
ORIGINAL_DATA = {
    0xD2: ("tile_colors", 5), 0xFE: ("screen", 4), 0x2C8: ("map", 240),
    0x3B8: ("player_x", 1), 0x3B9: ("player_y", 1), 0x3BA: ("lives", 2),
    0x3BC: ("score", 4), 0x3C0: ("gems_left", 2), 0x3C2: ("turn", 2),
    0x3C4: ("enemy_count", 2), 0x3C6: ("state", 2), 0x3C8: ("seed", 4),
    0x3CC: ("checksum", 2), 0x3CE: ("enemies", 30), 0x3EC: ("start_x", 1),
    0x3ED: ("start_y", 1),
}


def image(path):
    data = path.read_bytes()
    return data[struct.unpack_from("<H", data, 8)[0] * 16:]


def original_functions():
    text = (ROOT / "docs/functions.md").read_text()
    return {int(a, 16): n + "_" for a, n in
            re.findall(r"^\| (0x[0-9a-f]{4}) \| `(\w+)` \|", text, re.M)}


def read_map():
    code, data, segment_end = {}, {}, 0
    for line in MAP.read_text().splitlines():
        m = re.match(r"_TEXT\s+CODE\s+\S+\s+0000:([0-9a-f]{4})\s+([0-9a-f]{8})", line)
        if m:
            segment_end = int(m[1], 16) + int(m[2], 16)
        m = re.match(r"([0-9a-f]{4}):([0-9a-f]{4})[*+]?\s+(\S+)", line)
        if m:
            if m[1] == "0000":
                code[int(m[2], 16)] = m[3]
            else:
                data[m[3]] = int(m[2], 16)  # several symbols may share an offset
    return code, data, segment_end


def disassemble(blob, start, end):
    out = subprocess.run(["ndisasm", "-b16", "-o", str(start), "-"], input=blob[start:end],
                         capture_output=True, check=True).stdout.decode()
    result = []
    for line in out.splitlines():
        parts = line.split(None, 2)
        if len(parts) == 3:
            result.append(parts[2])
    return result


def normalise(lines, start, end, code, data):
    starts = sorted(code)

    def code_name(target):
        if start <= target < end:
            return f".+{target - start:#x}"
        base = max((a for a in starts if a <= target), default=None)
        if base is None:
            return f"{target:#x}"
        return code[base] + (f"+{target - base:#x}" if target != base else "")

    def memory(m):
        value = int(m[0], 16)
        for address, (name, size) in data.items():
            if address <= value < address + size:
                return name + (f"+{value - address}" if value != address else "")
        return m[0]

    def symbol(text):
        value = int(text[1:], 16)
        return "," + data[value][0] if value in data else text

    result = []
    for line in lines:
        m = re.match(r"(call|j\w+|loop\w*) (?:short |near )?(0x[0-9a-f]+)$", line)
        if m:
            line = f"{m[1]} {code_name(int(m[2], 16))}"
        else:
            line = re.sub(r"\[[^]]*\]", lambda b: re.sub(r"0x[0-9a-f]+", memory, b[0]), line)
            # Addresses of globals are only passed in AX; other immediates are
            # constants, even when they happen to equal an address.
            line = re.sub(r"(?<=^mov ax),(0x[0-9a-f]+)$|(?<=^add ax),(0x[0-9a-f]+)$",
                          lambda n: symbol(n[0]), line)
        result.append(line)
    return result


def main():
    verbose = "-v" in sys.argv
    wanted = [a for a in sys.argv[1:] if a != "-v"]
    functions = original_functions()
    original_code = {**functions, **ORIGINAL_LIBRARY}
    rebuilt_code, rebuilt_symbols, text_end = read_map()
    sizes = {n.lstrip("_"): s for n, s in ORIGINAL_DATA.values()}
    rebuilt_data = {rebuilt_symbols["_" + n]: (n, size)
                    for n, size in sizes.items() if "_" + n in rebuilt_symbols}
    original, rebuilt = image(ORIGINAL), image(REBUILT)
    by_name = {n: a for a, n in rebuilt_code.items()}
    addresses = sorted(functions)
    same = total = 0
    for i, address in enumerate(addresses):
        name = functions[address]
        if wanted and name[:-1] not in wanted:
            continue
        total += 1
        end = addresses[i + 1] if i + 1 < len(addresses) else USER_END
        if name not in by_name:
            print(f"{name[:-1]:18} missing from the rebuild")
            continue
        r_start = by_name[name]
        r_end = min((a for a in rebuilt_code if a > r_start), default=text_end)
        a = normalise(disassemble(original, address, end), address, end,
                      original_code, ORIGINAL_DATA)
        b = normalise(disassemble(rebuilt, r_start, r_end), r_start, r_end,
                      rebuilt_code, rebuilt_data)
        while b and b[-1] == "db 0x00":  # alignment byte before the library code
            b.pop()
        if a == b:
            same += 1
            print(f"{name[:-1]:18} identical ({len(a)} instructions)")
        else:
            matcher = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
            equal = sum(block.size for block in matcher.get_matching_blocks())
            print(f"{name[:-1]:18} differs: {equal}/{len(a)} original instructions matched, "
                  f"rebuild has {len(b)}")
            if verbose:
                for line in difflib.unified_diff(a, b, "original", "rebuilt", lineterm="", n=3):
                    print("   ", line)
    print(f"Identical functions: {same}/{total}")


if __name__ == "__main__":
    main()
