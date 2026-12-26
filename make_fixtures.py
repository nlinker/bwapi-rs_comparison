"""Builds a fixture tree in the layout of bwapi-rs/crates/sdk/tests/data
from a filled parity results tree: for every map, the three race dumps of
the chosen bot (they carry the full fixture-answer format, including the
"used/reserved/placeable/searches" hash blocks), plus input.txt, bwem.txt
and bweb.txt copied from the existing fixture tree (the live game cannot
regenerate them offline).

    python make_fixtures.py bot_c                   # from output_maps/ to data/
    python make_fixtures.py bot_rs --out data_bot_rs
    # data/ is a fixture-shaped tree: copy it into
    # ../bwapi-rs/crates/sdk/tests/data to feed the sdk tests
"""

import argparse
import shutil
import sys
from pathlib import Path

COMPARISON = Path(__file__).resolve().parent
# the bwapi-rs checkout next to this repo; its tests/data is the source
# of the race-independent answers the live game cannot regenerate
BWAPI_RS = COMPARISON.parent / "bwapi-rs"
DATA = BWAPI_RS / "crates" / "sdk" / "tests" / "data"

MAPS = COMPARISON / "output_maps"
RACES = ("zerg", "terran", "protoss")
def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bot", choices=("bot_c", "bot_rs"),
                        help="which side's dumps to take")
    parser.add_argument("--maps", type=Path, default=MAPS,
                        help="filled parity results tree")
    parser.add_argument("--data", type=Path, default=DATA,
                        help="fixture tree to copy input.txt from")
    parser.add_argument("--out", type=Path, default=COMPARISON / "data",
                        help="output tree to build")
    args = parser.parse_args()

    if not args.maps.is_dir():
        print(f"no results tree at {args.maps}")
        return 1

    copied = missing_input = missing_dump = 0
    for combo_dir in sorted(args.maps.rglob(f"{args.bot}-terran")):
        map_dir = combo_dir.parent
        rel = map_dir.relative_to(args.maps)
        dst = args.out / rel
        dst.mkdir(parents=True, exist_ok=True)

        # the live results carry no race-independent answers: input.txt,
        # bwem.txt and bweb.txt come from the existing fixture tree
        for name in ("input.txt", "bwem.txt", "bweb.txt"):
            src = args.data / rel / name
            if src.is_file():
                shutil.copy2(src, dst / name)
            else:
                missing_input += 1
                print(f"  no {name} for {rel.as_posix()}")

        for race in RACES:
            src_dump = map_dir / f"{args.bot}-{race}" / f"bweb.{race}.txt"
            if src_dump.is_file():
                shutil.copy2(src_dump, dst / f"bweb.{race}.txt")
                copied += 1
            else:
                missing_dump += 1
                print(f"  missing dump: {rel.as_posix()}/{race}")

    print(f"{args.bot}: {copied} race dumps, "
          f"{missing_input} maps without input.txt, {missing_dump} missing dumps")
    return 1 if missing_dump else 0


if __name__ == "__main__":
    sys.exit(main())
