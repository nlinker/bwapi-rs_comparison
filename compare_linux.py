#!/usr/bin/env python3
"""Byte-compare the Linux docker dumps against the MSVC reference tree.

compare_linux.py [filter-substring]
Walks output_maps_msvc/<map>/bot_c-<race>/bweb.<race>.txt and diffs the
matching file from output_maps_linux. Prints one line per mismatch class,
exit 1 if anything differs or is missing.
"""
import hashlib
import sys
from pathlib import Path

HOME = Path.home()
MSVC = HOME / "scai/output_maps_msvc"
LINUX = HOME / "scai/output_maps_linux"


def digest(path):
    return hashlib.md5(path.read_bytes()).hexdigest()


def main():
    filter_text = sys.argv[1] if len(sys.argv) > 1 else None
    ok = diff = missing = 0
    failing = []
    for ref in sorted(MSVC.rglob("bweb.*.txt")):
        if "bot_c" not in ref.parent.name:
            continue
        rel = ref.relative_to(MSVC)
        if filter_text and filter_text not in rel.as_posix():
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
    print(f"OK {ok}  DIFF {diff}  MISSING {missing}")
    for line in failing[:40]:
        print(line)
    if diff or missing:
        sys.exit(1)


if __name__ == "__main__":
    main()
