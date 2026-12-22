"""Renders the map-overlay PNGs and the BWEB text dumps of both bots on
every sscai map, then can compare the dumps.

For each map, race and bot (Microwave, bot_rs): rewrite `ai=`, `map=`
and `race=` in scbw/bwapi-data/bwapi.ini, set BwebDumpOnly in the
Microwave runtime config, launch bwheadless for a few seconds, kill the
process tree, move the produced map-overlay*.png and bweb.<race>.txt
into comparison/<map>/<bot>-<race>/.

    python run_comparison.py                     # all maps, all races
    python run_comparison.py Benzene --race zerg # one map, one race
    python run_comparison.py --compare           # diff the dumps only

Kills every StarCraft.exe when a run ends: close your own game first.
"""

import argparse
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

COMPARISON = Path(__file__).resolve().parent
# portable: override per host (docker, CI), the defaults are the D:\scai layout
SCBW = Path(os.environ.get("SCBW_DIR", COMPARISON.parent / "scbw"))
INI = SCBW / "bwapi-data" / "bwapi.ini"
MAPS_DIR = SCBW / "maps" / "sscai"
AI_DIR = SCBW / "bwapi-data" / "ai"
OUT_DIR = COMPARISON / "output_maps"
TESTBOT_DLL = COMPARISON / "bot_rs" / "target" / "i686-pc-windows-msvc" / "release" / "bot_rs.dll"
MICROWAVE_CONFIG = AI_DIR / "Microwave_Config.json"

# dll name in bwapi-data/ai, where a fresh copy comes from (if any).
# bot_c (comparison\bot_cpp) is the pristine upstream BWEM+BWEB
# v1.17 dump bot, built as bot_c.dll.
BOTS = {
    "microwave": ("Microwave.dll", None),
    "bot_rs": ("bot_rs.dll", TESTBOT_DLL),
    "bot_c": ("bot_c.dll", None),
}

RACES = {"terran": "Terran", "zerg": "Zerg", "protoss": "Protoss"}
# the result directory each bot lands in (parity_run names them by source)

# map-overlay-bweb.png is not rendered yet: the BWEB comparison is the
# text dump
OVERLAYS = ["map-overlay.png", "map-overlay-area.png"]


def patch_ini(map_rel: str, dll_rel: str, race: str) -> None:
    text = INI.read_text(encoding="utf-8")
    text = re.sub(r"(?m)^ai=.*$", f"ai={dll_rel}", text, count=1)
    text = re.sub(r"(?m)^map=.*$", f"map={map_rel}", text, count=1)
    text = re.sub(r"(?m)^race=.*$", f"race={race}", text, count=1)
    INI.write_text(text, encoding="utf-8")


def set_microwave_dump_only(value: bool) -> None:
    config = json.loads(MICROWAVE_CONFIG.read_text(encoding="utf-8"))
    config.setdefault("Debug", {})["BwebDumpOnly"] = value
    MICROWAVE_CONFIG.write_text(json.dumps(config, indent=4), encoding="utf-8")


def clear_artifacts(race_file: str) -> None:
    for name in [*OVERLAYS, race_file]:
        (SCBW / "bwapi-data" / name).unlink(missing_ok=True)


def run_game(seconds: int, race_file: str) -> None:
    """Launches the game and kills it once the dump is written, or after
    `seconds`. A slow map can need longer than a fixed sleep (the Terran
    wall search on La Mancha once got killed mid-dump that way)."""
    env = dict(os.environ, BWAPI_CONFIG_INI=str(INI))
    proc = subprocess.Popen(
        [str(SCBW / "bwheadless.exe"), "--headful",
         "-e", str(SCBW / "StarCraft.exe"),
         "-l", str(SCBW / "bwapi-data" / "BWAPI.dll"),
         "--installpath", str(SCBW)],
        cwd=str(SCBW), env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    deadline = time.monotonic() + seconds
    try:
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                break
            dump = SCBW / "bwapi-data" / race_file
            if dump.is_file():
                # wait for the size to settle: a slow first open of a map
                # can leave the bot mid-write when the file just appeared
                first = dump.stat().st_size
                time.sleep(1.5)
                if dump.stat().st_size == first:
                    time.sleep(1.0)  # a moment of gameplay for the eye
                    break
                continue
            time.sleep(0.3)
    finally:
        # the tree kill first, the image name as a fallback for strays
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                       capture_output=True)
        subprocess.run(["taskkill", "/F", "/IM", "StarCraft.exe"],
                       capture_output=True)
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            pass
    time.sleep(0.5)  # let the killed process flush its files


def collect(map_name: str, bot: str, race: str, race_file: str) -> list[str]:
    dst = OUT_DIR / map_name / f"{bot}-{race}"
    dst.mkdir(parents=True, exist_ok=True)
    artifacts = [*OVERLAYS, race_file]
    missing = []
    for name in artifacts:
        src = SCBW / "bwapi-data" / name
        if src.is_file():
            shutil.copy2(src, dst / name)
        else:
            missing.append(name)
    return missing


def compare(filter: str) -> int:
    """Diffs every collected bweb dump against the bot_c reference (the
    pristine upstream BWEB v1.17 dump bot). Newlines are normalized."""
    problems = 0
    if not OUT_DIR.is_dir():
        return 0
    # map dirs can sit in thematic subdirs, as the sdk test fixtures do
    map_dirs = [
        d for d in sorted(OUT_DIR.rglob("*"))
        if d.is_dir() and any((d / f"bot_c-{race}").is_dir() for race in RACES)
    ]
    for map_dir in map_dirs:
        shown = map_dir.relative_to(OUT_DIR).as_posix()
        if filter.lower() not in shown.lower():
            continue
        for race in RACES:
            reference = map_dir / f"bot_c-{race}" / f"bweb.{race}.txt"
            if not reference.is_file():
                continue
            b = reference.read_text(encoding="utf-8", errors="replace").splitlines()
            for bot in BOTS:
                if bot == "bot_c":
                    continue
                dump = map_dir / f"{bot}-{race}" / f"bweb.{race}.txt"
                if not dump.is_file():
                    continue
                a = dump.read_text(encoding="utf-8", errors="replace").splitlines()
                if a == b:
                    print(f"OK    {shown}/{race} {bot}")
                    continue
                problems += 1
                diff = [line for line in difflib.unified_diff(a, b, bot, "bot_c", lineterm="", n=0)]
                differing = sum(1 for line in diff if line[:1] in "+-" and line[:3] not in ("+++", "---"))
                print(f"DIFF  {shown}/{race} {bot}: {differing} differing lines")
                for line in diff[2:12]:
                    print("   ", line)
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("filter", nargs="?", default="", help="substring of the map name")
    parser.add_argument("--race", choices=[*RACES, "all"], default="all")
    parser.add_argument("--bot", choices=[*BOTS, "all"], default="all")
    parser.add_argument("--seconds", type=int, default=30,
                        help="seconds of timeout per run, the game dies earlier once the dump is written")
    parser.add_argument("--compare", action="store_true", help="only diff collected dumps")
    args = parser.parse_args()

    if args.compare:
        problems = compare(args.filter)
        print(f"\n{problems} race-map dumps differ")
        return 1 if problems else 0

    maps = sorted(p for p in MAPS_DIR.iterdir()
                  if p.suffix.lower() in (".scm", ".scx") and args.filter.lower() in p.name.lower())
    if not maps:
        print(f"no maps match {args.filter!r} in {MAPS_DIR}")
        return 1
    bots = [*BOTS] if args.bot == "all" else [args.bot]
    races = [*RACES] if args.race == "all" else [args.race]

    set_microwave_dump_only(True)
    problems = []
    for map_path in maps:
        map_name = map_path.stem
        for race_key in races:
            race_file = f"bweb.{race_key}.txt"
            for bot in bots:
                dll_name, fresh = BOTS[bot]
                if fresh and fresh.is_file():
                    shutil.copy2(fresh, AI_DIR / dll_name)
                if not (AI_DIR / dll_name).is_file():
                    print(f"SKIP {map_name}/{bot}: {dll_name} not found")
                    problems.append(f"{map_name}/{bot}-{race_key}: no dll")
                    continue

                print(f"run {map_name} x {bot} x {race_key} ...", flush=True)
                patch_ini(f"maps/sscai/{map_path.name}", f"bwapi-data/ai/{dll_name}",
                          RACES[race_key])
                clear_artifacts(race_file)
                run_game(args.seconds, race_file)
                missing = collect(map_name, bot, race_key, race_file)
                for name in missing:
                    print(f"  MISSING {name}")
                    problems.append(f"{map_name}/{bot}-{race_key}: {name}")

    print()
    if problems:
        print("problems:")
        for line in problems:
            print(" ", line)
        return 1
    print("all renders collected in", OUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
