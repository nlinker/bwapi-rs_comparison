"""Builds a fixture tree in the layout of bwapi-rs/crates/sdk/tests/data
from a filled parity results tree: for every map, the three race dumps of
the chosen bot (their "map" line rewritten to the group-qualified name,
as the fixture answers have it), plus input.txt, bwem.txt and bweb.txt
copied from the existing fixture tree (the live game cannot regenerate
them offline).

The live dumps carry no "used/reserved/placeable/searches" hash blocks:
those are computed by the sdk test harness from input.txt. To complete a
tree the harness writes answers itself:

    TEST_MAPS=all UPDATE_ANSWERS=1 cargo test -p bwapi-sdk

    python make_fixtures.py bwembot                   # from maps/ to data/
    python make_fixtures.py testbot --out data_testbot
"""

import argparse
import shutil
import sys
from pathlib import Path

COMPARISON = Path(__file__).resolve().parent
# the two project roots, as parameters: override per host (docker, CI)
BWAPI_RS = Path(r"D:\scai\bwapi-rs")
DATA = BWAPI_RS / "crates" / "sdk" / "tests" / "data"

MAPS = COMPARISON / "maps"
RACES = ("zerg", "terran", "protoss")
# the game tree, to recover each map's file name (with suffix) for the
# "map <group>/<name>.scx" line the live dumps write without the group
SCBW = Path(r"D:\scai\scbw")


def map_file(rel: Path) -> Path | None:
    """The map file of a results entry, as under maps/allmaps."""
    allmaps = SCBW / "maps" / "allmaps"
    if (allmaps / rel).with_suffix(".scx").is_file():
        return rel.with_suffix(".scx")
    if (allmaps / rel).with_suffix(".scm").is_file():
        return rel.with_suffix(".scm")
    for cand in allmaps.glob(f"{rel.as_posix()}.*"):
        return cand.relative_to(allmaps)
    return None


def rewrite_map_line(text: str, rel: Path) -> str:
    """Give the dump's "map" line its group-qualified name, as the fixture
    answers have it (their input.txt records the path under allmaps)."""
    name = map_file(rel)
    if name is None:
        return text
    lines = text.splitlines(keepends=True)
    for i, line in enumerate(lines):
        if line.startswith("map "):
            lines[i] = f"map {name.as_posix()}\n"
            break
    return "".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bot", choices=("bwembot", "testbot"),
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
                text = src_dump.read_text(encoding="utf-8", errors="replace")
                (dst / f"bweb.{race}.txt").write_text(
                    rewrite_map_line(text, rel), encoding="utf-8", newline="\n")
                copied += 1
            else:
                missing_dump += 1
                print(f"  missing dump: {rel.as_posix()}/{race}")

    print(f"{args.bot}: {copied} race dumps, "
          f"{missing_input} maps without input.txt, {missing_dump} missing dumps")
    return 1 if missing_dump else 0


if __name__ == "__main__":
    sys.exit(main())
