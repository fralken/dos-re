#!/usr/bin/env python3
"""Check that the packages of indy500 depend on each other only in the allowed direction (LAYERS: a package may import itself and the ones before it in its list).
Violations that are known and still to be removed are in KNOWN (listed with the reason); anything else is an error.
Usage: python3 scripts/check_layers.py   (exit status 1 if there is an unknown violation)"""
import ast, pathlib, sys

# each package may import the packages in its list (and itself)
ALLOWED = {
    "core": [],
    "hardware": ["core"],
    "drivers": ["core", "hardware"],
    "track": ["core"],
    "physics": ["core", "track"],
    "race": ["core", "track", "physics"],
    "field": ["core", "track", "physics", "race"],
    "gameplay": ["core", "track", "physics", "race", "field"],
    "sound": ["core", "drivers", "track", "physics", "race", "field", "gameplay"],
    "engine": ["core", "track", "physics", "race", "field", "gameplay", "sound"],
    "menus": ["core", "hardware", "drivers", "sound"],
    "render3d": ["core", "drivers", "hardware", "track", "field"],
    "replay": ["core", "drivers", "track", "field", "gameplay", "sound", "render3d"],
    "frontends.platform": ["core", "hardware", "drivers", "sound", "engine"],
    "frontends.topview": ["core", "hardware", "drivers", "sound", "track", "physics", "race", "field", "gameplay", "engine", "frontends.platform"],      # not render3d, not replay
    "frontends.game": ["core", "hardware", "drivers", "sound", "track", "physics", "race", "field", "gameplay", "engine", "render3d", "replay", "menus", "frontends.platform", "frontends.topview"],
    "tests": None, "live": None,                                                                  # may import everything
}
# (importing module, imported package): known violations to remove later, with the reason
KNOWN = {
}
root = pathlib.Path(__file__).resolve().parents[1] / "indy500"
bad = []
seen = set()
for f in sorted(root.rglob("*.py")):
    parts = f.relative_to(root).with_suffix("").parts
    package = parts[0] if parts[0] != "frontends" else ".".join(parts[:2])
    if package not in ALLOWED or ALLOWED[package] is None or len(parts) == 1:
        continue
    module = ".".join(parts[:3]) if parts[0] == "frontends" else ".".join(parts[:2])
    for node in ast.walk(ast.parse(f.read_text())):
        targets = []
        if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("indy500"):
            sub = node.module.split(".")
            if len(sub) > 1 and sub[1] == "frontends":
                targets = [".".join(sub[1:3])] if len(sub) > 2 else ["frontends." + a.name for a in node.names]
            else:
                targets = [sub[1]] if len(sub) > 1 else [a.name for a in node.names]
        elif isinstance(node, ast.Import):
            targets = [a.name.split(".")[1] for a in node.names if a.name.startswith("indy500.") and a.name.count(".") >= 1]
        for target in targets:
            if target == package or target in ALLOWED[package]:
                continue
            key = (module, target)
            seen.add(key)
            if key not in KNOWN:
                bad.append(f"{f.relative_to(root.parent)}: {package} must not import {target}")
unused = [k for k in KNOWN if k not in seen]
for line in bad:
    print("VIOLATION", line)
for key in unused:
    print("NOTE: the known violation", key, "is gone: remove it from KNOWN")
print(f"{len(bad)} unknown violations, {len(seen & set(KNOWN))} known ones left")
sys.exit(1 if bad else 0)
