"""Merges the per-race fixture dumps of the results tree into the input.txt
of the sdk test fixtures: the race-independent head of one race, then the
start section of each race. The head must be the same in all three.

    python merge_fixtures.py                # output_maps/ -> tests/data
    python merge_fixtures.py --dry-run
"""

import argparse
import sys
from pathlib import Path

COMPARISON = Path(__file__).resolve().parent
MAPS = COMPARISON / "output_maps"
BWAPI_RS = Path(r"D:\scai\bwapi-rs")
DATA = BWAPI_RS / "crates" / "sdk" / "tests" / "data"
RACES = ("terran", "zerg", "protoss")


def split(text: str) -> tuple[list[str], list[str]]:
    """The lines before the first `start` section, and it."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("start "):
            return lines[:i], lines[i:]
    raise ValueError("no start section")


def merge(map_dir: Path) -> str:
    parts = []
    head = None
    for race in RACES:
        path = map_dir / f"bot_rs-{race}" / "fixture.txt"
        if not path.is_file():
            raise FileNotFoundError(path)
        this_head, section = split(path.read_text(encoding="utf-8"))
        if head is None:
            head = this_head
        elif this_head != head:
            raise ValueError(f"{path}: the race-independent part differs")
        parts.append(section)
    return "\n".join(head + [line for p in parts for line in p]) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--maps", type=Path, default=MAPS,
                        help="the filled parity results tree")
    parser.add_argument("--data", type=Path, default=DATA,
                        help="the sdk test fixture tree to write into")
    parser.add_argument("--dry-run", action="store_true",
                        help="only report what would change")
    args = parser.parse_args()

    written = same = failed = 0
    for combo in sorted(args.maps.rglob("bot_rs-terran")):
        map_dir = combo.parent
        rel = map_dir.relative_to(args.maps)
        try:
            text = merge(map_dir)
        except (FileNotFoundError, ValueError) as e:
            failed += 1
            print(f"  {rel.as_posix()}: {e}")
            continue
        dst = args.data / rel / "input.txt"
        if not args.dry_run:
            dst.parent.mkdir(parents=True, exist_ok=True)
            if not dst.is_file() or dst.read_text(encoding="utf-8") != text:
                dst.write_text(text, encoding="utf-8", newline="\n")
                written += 1
            else:
                same += 1
        elif not dst.is_file() or dst.read_text(encoding="utf-8") != text:
            written += 1

    print(f"{written} input files "
          f"{'to write' if args.dry_run else 'written'}, {same} unchanged"
          f"{', ' + str(failed) + ' failed' if failed else ''}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
