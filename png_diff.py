"""Pixel-diffs the overlay PNGs of two bots for every collected map and
race: the renders must agree pixel by pixel (different PNG encoders, so
the bytes never match - only the pixels do).

    python png_diff.py                     # testbot vs bwembot, all maps
    python png_diff.py Benzene             # one map
    python png_diff.py --a bwembot         # other left side
"""

import argparse
import sys
from pathlib import Path

from PIL import Image, ImageChops

MAPS = Path(__file__).resolve().parent / "maps"
OVERLAYS = ["map-overlay.png", "map-overlay-area.png"]
RACES = ["zerg", "terran", "protoss"]


def diff_image(a: Path, b: Path) -> int:
    left = Image.open(a).convert("RGBA")
    right = Image.open(b).convert("RGBA")
    if left.size != right.size:
        return -1
    return sum(1 for _ in ImageChops.difference(left, right).getbbox() or ())


def count_diff(a: Path, b: Path) -> int:
    left = Image.open(a).convert("RGBA").load()
    right = Image.open(b).convert("RGBA").load()
    image = Image.open(a)
    differing = 0
    for y in range(image.height):
        for x in range(image.width):
            if left[x, y] != right[x, y]:
                differing += 1
    return differing


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("filter", nargs="?", default="")
    parser.add_argument("--a", default="testbot", help="left side bot")
    parser.add_argument("--b", default="bwembot", help="right side bot")
    args = parser.parse_args()

    problems = 0
    for map_dir in sorted(MAPS.iterdir()) if MAPS.is_dir() else []:
        if not map_dir.is_dir() or args.filter.lower() not in map_dir.name.lower():
            continue
        for race in RACES:
            left_dir = map_dir / f"{args.a}-{race}"
            right_dir = map_dir / f"{args.b}-{race}"
            for name in OVERLAYS:
                left = left_dir / name
                right = right_dir / name
                if not left.is_file() or not right.is_file():
                    continue
                differing = count_diff(left, right)
                if differing == 0:
                    print(f"OK    {map_dir.name}/{race} {name}")
                else:
                    problems += 1
                    print(f"DIFF  {map_dir.name}/{race} {name}:"
                          f" {differing} differing pixels")
    print(f"\n{problems} images differ")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
