"""Parallel parity gauntlet: every map in SCBW_DIR/maps/allmaps, as every
race, with every parity bot (testbot = the Rust port, bwemb_cpp = the
pristine C++ BWEM+BWEB dump bot), one headless --single match per combo,
N workers in parallel. The map set mirrors bwapi-rs/maps automatically
(sync_maps.py) before the run starts.

    python parity_run.py                  # all combos, 8 workers
    python parity_run.py -w 16            # all combos, 16 workers
    python parity_run.py Benzene          # maps whose path matches
    python parity_run.py --bot testbot    # one bot

Results land in the layout run_comparison.py --compare already reads:
comparison/<map>/<bot>-<race>/{bweb.<race>.txt, map-overlay*.png} plus a
meta.json (exit, frames, wall). A combo whose meta.json records a zero
exit and a complete dump is skipped, so an interrupted run resumes.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

COMPARISON = Path(__file__).resolve().parent
# portable: override per host (docker, CI), the defaults are the D:\scai layout.
# The maps live with the game, under SCBW_DIR/maps/allmaps; sync_maps.py
# mirrors bwapi-rs/maps (the canonical repo copy) into them.
SCBW = Path(os.environ.get("SCBW_DIR", COMPARISON.parent / "scbw"))
MAPS_ROOT = SCBW / "maps" / "allmaps"
BWAPI_DLL = COMPARISON / "worker01" / "bwapi-data" / "BWAPI.dll"
BWH = COMPARISON / "bwh.exe"
OUT_DIR = COMPARISON / "maps"
WORKERS_ROOT = COMPARISON

# The artifact names each bot produces inside its bwapi-data.
BOTS = {
    # the Rust port: fresh dll, renders overlays + the bweb dump
    "testbot": {
        "dll": "testbot.dll",
        "source": COMPARISON / "bot_rs" / "target" / "i686-pc-windows-msvc"
        / "release" / "testbot.dll",
        "artifacts": ["map-overlay.png", "map-overlay-area.png", "walk.txt", "fixture.txt"],
    },
    # the pristine upstream BWEM+BWEB dump bot: the dump and the same
    # overlay PNGs (DRAW_MAP_OVERLAYS)
    "bwembot": {
        "dll": "bwembot_cpp.dll",
        "source": COMPARISON / "bot_cpp" / "Release" / "bwembot_cpp.dll",
        "artifacts": ["map-overlay.png", "map-overlay-area.png", "walk.txt"],
    },
}
RACES = {"zerg": "Z", "terran": "T", "protoss": "P"}
RACE_FILE = {"zerg": "bweb.zerg.txt", "terran": "bweb.terran.txt",
             "protoss": "bweb.protoss.txt"}
MAX_FRAMES = 500
RUN_TIMEOUT = 120

print_lock = threading.Lock()
queue_lock = threading.Lock()


def say(message: str) -> None:
    with print_lock:
        print(message, flush=True)


def map_names(maps: list[Path]) -> dict[Path, str]:
    """Result directory per map: its path under allmaps without the suffix,
    so maps/ mirrors the thematic layout of the sdk test fixtures."""
    return {
        path: path.relative_to(MAPS_ROOT).with_suffix("").as_posix()
        for path in maps
    }


def prepare_worker(index: int) -> Path:
    """A worker directory with both bot dlls and its own ini."""
    root = WORKERS_ROOT / f"worker{index:02d}"
    ai = root / "bwapi-data" / "ai"
    ai.mkdir(parents=True, exist_ok=True)
    if not (root / "bwapi-data" / "BWAPI.dll").is_file():
        shutil.copy2(BWAPI_DLL, root / "bwapi-data" / "BWAPI.dll")
    for bot in BOTS.values():
        shutil.copy2(bot["source"], ai / bot["dll"])
    ini = root / "bwapi-data" / "bwapi.ini"
    text = ini.read_text(encoding="utf-8")
    text = re.sub(r"(?m)^;?\s*save_replay.*$", "", text)
    ini.write_text(text, encoding="utf-8", newline="\n")
    return root


def run_combo(worker: Path, bot: str, race_key: str, map_path: Path,
              timeout: int) -> dict:
    """One match; returns the meta record."""
    data = worker / "bwapi-data"
    dll = data / "ai" / BOTS[bot]["dll"]
    artifacts = [*BOTS[bot]["artifacts"], RACE_FILE[race_key]]
    for name in artifacts:
        (data / name).unlink(missing_ok=True)

    ini = data / "bwapi.ini"
    text = ini.read_text(encoding="utf-8")
    text = re.sub(r"(?m)^ai=.*$", lambda m: f"ai={dll}", text, count=1)
    ini.write_text(text, encoding="utf-8", newline="\n")

    # testbot renders the overlay PNGs only with DRAW_MAP_OVERLAYS set;
    # both bots print the map's group-qualified name from PARITY_MAP
    env = dict(os.environ, BWAPI_CONFIG_INI=str(ini),
               DRAW_MAP_OVERLAYS="1",
               PARITY_MAP=map_path.relative_to(MAPS_ROOT).as_posix())
    started = time.monotonic()
    with open(worker / "run.log", "w", encoding="utf-8", errors="replace") as log:
        proc = subprocess.Popen(
            [str(BWH), "-e", str(SCBW / "StarCraft.exe"), "--single",
             "-m", str(map_path), "-n", "parity", "-r", RACES[race_key],
             "--max-frames", str(MAX_FRAMES),
             "-l", str(data / "BWAPI.dll")],
            cwd=str(worker), env=env, stdout=log, stderr=subprocess.STDOUT)
        try:
            code = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                           capture_output=True)
            code = -1
    wall = time.monotonic() - started

    frames = None
    log_text = (worker / "run.log").read_text(encoding="utf-8",
                                              errors="replace")
    found = re.search(r"frames (\d+)", log_text)
    if found:
        frames = int(found.group(1))

    return {
        "bot": bot, "race": race_key, "map": str(map_path),
        "exit": code, "frames": frames, "wall": round(wall, 1),
        "artifacts": artifacts,
    }


def collect(worker: Path, meta: dict, dst: Path) -> list[str]:
    """Copies the artifacts into the results tree; returns the missing."""
    dst.mkdir(parents=True, exist_ok=True)
    missing = []
    for name in meta["artifacts"]:
        src = worker / "bwapi-data" / name
        if src.is_file() and src.stat().st_size > 0:
            shutil.copy2(src, dst / name)
        else:
            missing.append(name)
    meta.pop("artifacts")
    meta["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    (dst / "meta.json").write_text(
        json.dumps(meta, indent=2), encoding="utf-8", newline="\n")
    return missing


def done(bot: str, dst: Path, race_key: str) -> bool:
    """Resume check: a recorded clean finish with every artifact."""
    meta_file = dst / "meta.json"
    if not meta_file.is_file():
        return False
    try:
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return False
    if meta.get("exit") != 0:
        return False
    wanted = [*BOTS[bot]["artifacts"], RACE_FILE[race_key]]
    return all((dst / name).is_file() for name in wanted)


def worker_loop(index: int, jobs: list[tuple], results: dict) -> None:
    worker = prepare_worker(index)
    while True:
        with queue_lock:
            if not jobs:
                return
            bot, race_key, map_path, name = jobs.pop()
        dst = OUT_DIR / name / f"{bot}-{race_key}"
        if done(bot, dst, race_key):
            with queue_lock:
                results["skipped"] += 1
            continue
        meta = run_combo(worker, bot, race_key, map_path, RUN_TIMEOUT)
        missing = collect(worker, meta, dst)
        with queue_lock:
            if meta["exit"] != 0 or missing:
                results["failed"] += 1
                say(f"FAIL {name}/{bot}-{race_key}: exit {meta['exit']}"
                    f"{'' if not missing else ', missing ' + ','.join(missing)}")
            else:
                results["ok"] += 1


def main() -> int:
    global MAX_FRAMES

    # the gauntlet runs on the game tree's copy of the maps: mirror the
    # canonical bwapi-rs/maps into it first
    import sync_maps
    if sync_maps.main([]):
        return 1

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("filter", nargs="?", default="",
                        help="substring of the map path")
    parser.add_argument("-w", "--workers", type=int, default=8)
    parser.add_argument("--bot", choices=[*BOTS, "all"], default="all")
    parser.add_argument("--race", choices=[*RACES, "all"], default="all")
    parser.add_argument("--max-frames", type=int, default=MAX_FRAMES)
    args = parser.parse_args()
    MAX_FRAMES = args.max_frames

    maps = sorted(p for p in MAPS_ROOT.rglob("*")
                  if p.suffix.lower() in (".scx", ".scm")
                  and args.filter.lower() in str(p.relative_to(MAPS_ROOT)).lower())
    if not maps:
        print(f"no maps under {MAPS_ROOT} match {args.filter!r}")
        return 1
    names = map_names(maps)
    bots = [*BOTS] if args.bot == "all" else [args.bot]
    races = [*RACES] if args.race == "all" else [args.race]
    jobs = [(bot, race, map_path, names[map_path])
            for map_path in maps for race in races for bot in bots]
    say(f"{len(maps)} maps x {len(races)} races x {len(bots)} bots"
        f" = {len(jobs)} combos, {args.workers} workers")

    results = {"ok": 0, "failed": 0, "skipped": 0}
    started = time.monotonic()
    threads = [threading.Thread(target=worker_loop,
                                args=(i + 1, jobs, results))
               for i in range(min(args.workers, len(jobs)))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    wall = time.monotonic() - started

    print(f"\nok {results['ok']}, failed {results['failed']},"
          f" skipped {results['skipped']} in {wall:.0f}s")
    return 1 if results["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
