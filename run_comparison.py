"""Compares the collected dumps of the parity bots, bot_rs against the bot_c
reference, over the results tree of run_parity_windows.py.

Nothing is launched: every map directory of output_maps/ holds the three race
dumps of each bot, and the text files are diffed line by line. Combos that
match are silent; a differing map prints one line per race with its
classification:

- ULP: every differing line differs only in float bit patterns (16 hex
  digits) that are at most one unit in the last place apart - the libm
  difference of docs/read/22_ulp-float-diffs.md, no behavior change;
- DIFF: anything else, with the first differing lines shown.

    python run_comparison.py               # all maps
    python run_comparison.py Benzene       # maps whose path matches
    python run_comparison.py --maps output_maps_5aadc2c3   # another results tree
"""

import argparse
import difflib
import re
import struct
import sys
from pathlib import Path

COMPARISON = Path(__file__).resolve().parent
DEFAULT_DIR = COMPARISON / "output_maps"
RACES = ("terran", "zerg", "protoss")
BOTS = ("bot_c", "bot_rs")

BITS = re.compile(r"^[0-9a-f]{16}$")


def bits_one_ulp_apart(a: str, b: str) -> bool:
    """Whether two 16-hex-digit patterns are f64 values at most 1 ulp apart:
    neighboring (or equal) bit patterns, compared as unsigned integers."""
    x, = struct.unpack(">Q", bytes.fromhex(a))
    y, = struct.unpack(">Q", bytes.fromhex(b))
    return abs(x - y) <= 1


def classify(lines_a: list[str], lines_b: list[str]) -> tuple[str, list[str]]:
    """`ok` when equal, `ULP` when only float bits differ, else `DIFF` with
    the first differing lines."""
    diff = [line for line in difflib.unified_diff(lines_a, lines_b, lineterm="", n=0)]
    if not diff:
        return "ok", []
    pairs = []
    minus = plus = None
    for line in diff[2:]:
        if line.startswith("-"):
            minus = line[1:]
        elif line.startswith("+"):
            plus = line[1:]
            if minus is not None:
                pairs.append((minus, plus))
                minus = None
    only_bits = True
    for a, b in pairs:
        ta, tb = a.split(), b.split()
        if len(ta) != len(tb):
            only_bits = False
            break
        for x, y in zip(ta, tb):
            if x == y:
                continue
            if BITS.match(x) and BITS.match(y) and bits_one_ulp_apart(x, y):
                continue
            only_bits = False
            break
        if not only_bits:
            break
    head = ["  " + line for line in diff[2:8]]
    return ("ULP" if only_bits else "DIFF"), head


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("filter", nargs="?", default="",
                        help="maps whose path contains this, case-insensitive")
    parser.add_argument("--maps", type=Path, default=DEFAULT_DIR,
                        help="results tree to compare (default: output_maps)")
    args = parser.parse_args()
    OUT_DIR = args.maps.resolve()

    maps = sorted(d for d in OUT_DIR.rglob("*")
                  if d.is_dir() and any((d / f"bot_c-{r}").is_dir() for r in RACES))
    if args.filter:
        maps = [d for d in maps if args.filter.lower()
                in d.relative_to(OUT_DIR).as_posix().lower()]

    if not maps:
        print(f"no map results under {OUT_DIR}"
              + (f" match {args.filter!r}" if args.filter else ""))
        return 1

    problems = {}
    for map_dir in maps:
        name = map_dir.relative_to(OUT_DIR).as_posix()
        for race in RACES:
            paths = {bot: map_dir / f"{bot}-{race}" / f"bweb.{race}.txt"
                     for bot in BOTS}
            if not all(p.is_file() for p in paths.values()):
                missing = [b for b, p in paths.items() if not p.is_file()]
                problems.setdefault(name, []).append(
                    (race, "MISSING " + ",".join(missing), []))
                continue
            text = {b: p.read_text(encoding="utf-8", errors="replace")
                    .splitlines() for b, p in paths.items()}
            # the map line carries the file name the bot was told. Equal dumps
            # can differ in it
            verdict, head = classify(
                [l for l in text["bot_c"] if not l.startswith("map ")],
                [l for l in text["bot_rs"] if not l.startswith("map ")])
            if verdict != "ok":
                problems.setdefault(name, []).append((race, verdict, head))

    if not problems:
        print(f"all {len(maps)} maps identical")
        return 0
    ulp = {m: [r for r, v, _ in rs if v == "ULP"] for m, rs in problems.items()}
    other = {m: [(r, v, h) for r, v, h in rs if v != "ULP"] for m, rs in problems.items()}
    other = {m: rs for m, rs in other.items() if rs}
    print(f"{len(maps)} maps checked, {len(problems)} differ "
          f"({len(ulp)} ULP only, {len(other)} other)")
    for name, races in sorted(ulp.items()):
        if name not in other:
            print(f"ULP  {name}: {' '.join(sorted(races))}")
    for name, rows in sorted(other.items()):
        for race, verdict, head in rows:
            print(f"{verdict}  {name}/{race}")
            for line in head:
                print(line)
    return 1 if other else 0


if __name__ == "__main__":
    sys.exit(main())
