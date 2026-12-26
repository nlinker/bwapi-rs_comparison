#!/usr/bin/env python3
"""Byte-compare the Linux docker dumps against the Windows reference tree.

compare_linux.py [--bot bot_c|bot_rs] [filter-substring]

bot_c   diffs output_maps_msvc/<map>/bot_c-<race>/bweb.<race>.txt
bot_rs  diffs output_maps_msvc_rs/<map>/bot_rs-<race>/{bweb.<race>.txt,
        walk.txt, fixture.txt} - everything but the PNGs, whose encoders
        differ across hosts (pixel-level diff is png_diff.py's job).
The reference trees are copies of the Windows comparison/output_maps,
see docs/read/25 for the one-time transfer. Prints one line per combo
class, exit 1 if anything differs or is missing.
"""
import argparse
import hashlib
import sys
from pathlib import Path

HOME = Path.home()
BOTS = {
    "bot_c": (HOME / "scai/output_maps_msvc", ["bweb"]),
    "bot_rs": (HOME / "scai/output_maps_msvc_rs", ["bweb", "walk", "fixture"]),
}
LINUX = HOME / "scai/output_maps_linux"


def digest(path):
    return hashlib.md5(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bot", choices=[*BOTS], default="bot_c")
    parser.add_argument("filter", nargs="?", default="")
    args = parser.parse_args()

    ref_root, prefixes = BOTS[args.bot]
    ok = diff = missing = 0
    failing = []
    for ref in sorted(ref_root.rglob(f"{args.bot}-*/*.txt")):
        if not ref.name.startswith(tuple(prefixes)):
            continue
        rel = ref.relative_to(ref_root)
        if args.filter and args.filter not in rel.as_posix():
            continue
        mine = LINUX / rel
        if not mine.is_file():
            missing += 1
            failing.append(f"MISSING {rel}")
            continue
        if digest(ref) == digest(mine):
            ok += 1
        else:
            diff += 1
            failing.append(f"DIFF {rel}")
    print(f"[{args.bot}] OK {ok}  DIFF {diff}  MISSING {missing}")
    for line in failing[:40]:
        print(line)
    if diff or missing:
        sys.exit(1)


if __name__ == "__main__":
    main()
