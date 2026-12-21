"""Mirrors bwapi-rs/maps (the canonical repo copy) into
SCBW_DIR/maps/allmaps, so the parity gauntlet and the game tree share one
map set. Verifies every file byte-for-byte after the copy.

    python sync_maps.py            # mirror + verify
    python sync_maps.py --check    # verify only, no copying
"""

import argparse
import hashlib
import shutil
import sys
from pathlib import Path

COMPARISON = Path(__file__).resolve().parent
# the two project roots, as parameters: override per host (docker, CI)
BWAPI_RS = Path(r"D:\scai\bwapi-rs")
SCBW = Path(r"D:\scai\scbw")
SOURCE = BWAPI_RS / "maps"
DEST = SCBW / "maps" / "allmaps"
MAP_SUFFIXES = {".scx", ".scm"}


def digest(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()


def maps_under(root: Path) -> dict[Path, Path]:
    """Map files by their path under the root, suffix included: map names
    carry dots of their own, so no stem games."""
    return {
        p.relative_to(root): p
        for p in sorted(root.rglob("*"))
        if p.suffix.lower() in MAP_SUFFIXES
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true",
                        help="verify only, copy nothing")
    args = parser.parse_args(argv)

    if not SOURCE.is_dir():
        print(f"no map source at {SOURCE}")
        return 1

    src, dst = maps_under(SOURCE), maps_under(DEST)
    if not src:
        print(f"no maps under {SOURCE}")
        return 1

    if not args.check:
        copied = 0
        for rel, path in src.items():
            target = DEST / rel
            if not target.is_file() or digest(target) != digest(path):
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, target)
                copied += 1
        removed = 0
        for rel in set(dst) - set(src):
            (DEST / rel).unlink(missing_ok=True)
            removed += 1
        print(f"copied {copied}, removed {removed} stale, ", end="")
        src, dst = maps_under(SOURCE), maps_under(DEST)

    mismatched = [rel for rel, path in src.items()
                  if rel not in dst or digest(dst[rel]) != digest(path)]
    extra = sorted(set(dst) - set(src))
    print(f"verified {len(src) - len(mismatched)}/{len(src)} maps match")
    if mismatched or extra:
        for rel in mismatched:
            print(f"  MISSING/DIFFERS: {rel.as_posix()}")
        for rel in extra:
            print(f"  EXTRA: {rel.as_posix()}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
