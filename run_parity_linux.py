"""Parallel parity gauntlet: every map in bwapi-rs/maps, as every race,
with every parity bot (bot_rs = the Rust port, bot_c = the pristine
C++ BWEM+BWEB dump bot), one headless --single match per combo, N
workers in parallel - the Linux twin of run_parity_windows.py: same
code and structure, only the transport differs, every combo runs in its
own throwaway docker container (wine + Xvfb) instead of a local bwh
process.

    python3 run_parity_linux.py            # all combos, 8 workers
    python3 run_parity_linux.py -w 16      # all combos, 16 workers
    python3 run_parity_linux.py Benzene     # maps whose path matches
    python3 run_parity_linux.py --bot bot_rs   # one bot

Every combo runs in its own throwaway copy of worker_template under
tmp/worker_<random>, mounted into the container, deleted after the
artifacts are collected. Results land in the same
output_maps/<map>/<bot>-<race>/{bweb.<race>.txt, map-overlay*.png}
tree as the Windows runner, plus a meta.json (exit, frames, wall). A
combo whose dumps are already complete is skipped, so an interrupted
run resumes.
"""

import argparse
import json
import os
import re
import secrets
import shlex
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

COMPARISON = Path(__file__).resolve().parent
# portable: override per host (docker, CI), the defaults are the ~/scai
# layout. The maps come straight from the canonical bwapi-rs/maps,
# mounted into the container - no sync_maps step on Linux.
MAPS_ROOT = Path(os.environ.get("BWAPI_RS_MAPS",
                                COMPARISON.parent / "bwapi-rs" / "maps"))
# the template every combo copies into tmp/ under a random name. The copy
# is mounted into the container, deleted after a successful run, kept for
# post-mortem on a give-up
WORKER_TEMPLATE = COMPARISON / "worker_template"
TMP_ROOT = COMPARISON / "tmp"
BWAPI_DLL = WORKER_TEMPLATE / "bwapi-data" / "BWAPI.dll"
# the same results tree as the Windows runner: the whole gauntlet is
# host-symmetric, only the transport (containers vs local processes)
# differs
OUT_DIR = COMPARISON / "output_maps"
# the game side of the container
GAME_DIR = "/app/sc"
BWH = f"{GAME_DIR}/bwh.exe"
IMAGE = os.environ.get("PARITY_IMAGE", "starcraft:single")

# The artifact names each bot produces inside its bwapi-data. race_file
# marks the per-race bweb dump, bots without it are race-independent.
BOTS = {
    # the Rust port: fresh dll, renders overlays + the bweb dump
    "bot_rs": {
        "dll": "bot_rs.dll",
        "source": COMPARISON / "bot_rs" / "target" / "i686-pc-windows-msvc"
        / "release" / "bot_rs.dll",
        "artifacts": ["map-overlay.png", "map-overlay-area.png", "walk.txt", "fixture.txt"],
        "race_file": True,
    },
    # the pristine upstream BWEM+BWEB dump bot: the dump and the same
    # overlay PNGs (DRAW_MAP_OVERLAYS). Built with clang in the MSVC ABI
    # (docs/read/25), Release/ is the same sources under MSVC on Windows
    "bot_c": {
        "dll": "bot_c.dll",
        "source": COMPARISON / "bot_c" / "build-clang" / "bot_c.dll",
        "artifacts": ["map-overlay.png", "map-overlay-area.png", "walk.txt"],
        "race_file": True,
    },
    # the upstream FAP (N00byEdge/FAP) scenario dumper: 64 deterministic
    # fights built from the map, fap.txt
    "fap_c": {
        "dll": "fap_c.dll",
        "source": COMPARISON / "fap_c" / "build-clang" / "fap_c.dll",
        "artifacts": ["fap.txt"],
        "race_file": False,
    },
}
RACES = {"zerg": "Z", "terran": "T", "protoss": "P"}
RACE_FILE = {"zerg": "bweb.zerg.txt", "terran": "bweb.terran.txt",
             "protoss": "bweb.protoss.txt"}
MAX_FRAMES = 500
# a container pays for docker start + wine boot before the first frame,
# so the per-combo budget is wider than the Windows one
RUN_TIMEOUT = 300
# BWAPI itself exits through an access violation after a finished dump on
# some runs (the same fault offset every time, both bots). With every
# artifact collected such a combo counts as done
TEARDOWN_CRASH = 0xC0000005
ATTEMPTS = 3

print_lock = threading.Lock()
queue_lock = threading.Lock()
results_lock = threading.Lock()


def say(message: str) -> None:
    with print_lock:
        print(message, flush=True)


def map_names(maps: list[Path]) -> dict[Path, str]:
    """Result directory per map: its path under the map root without the
    suffix, so output_maps_linux/ mirrors the thematic layout of the sdk
    test fixtures."""
    return {
        path: path.relative_to(MAPS_ROOT).with_suffix("").as_posix()
        for path in maps
    }


def prepare_template(bots: list[str]) -> None:
    """Refreshes the template worker: fresh dlls of the selected bots,
    no replay saving. Every combo mounts its own copy of this directory."""
    ai = WORKER_TEMPLATE / "bwapi-data" / "ai"
    ai.mkdir(parents=True, exist_ok=True)
    if not BWAPI_DLL.is_file():
        raise SystemExit(f"missing BWAPI.dll in the template: {BWAPI_DLL}")
    for name in bots:
        bot = BOTS[name]
        if not bot["source"].is_file():
            raise SystemExit(f"missing bot dll, build it first: "
                             f"{bot['source']}")
        shutil.copy2(bot["source"], ai / bot["dll"])
    ini = WORKER_TEMPLATE / "bwapi-data" / "bwapi.ini"
    text = ini.read_text(encoding="utf-8")
    text = re.sub(r"(?m)^;?\s*save_replay.*$", "", text)
    ini.write_text(text, encoding="utf-8", newline="\n")


def combo_artifacts(bot: str, race_key: str) -> list[str]:
    """The files a combo must leave in its bwapi-data."""
    return BOTS[bot]["artifacts"] + (
        [RACE_FILE[race_key]] if BOTS[bot]["race_file"] else [])


def run_combo(worker: Path, bot: str, race_key: str, map_path: Path,
              timeout: int) -> dict:
    """One match in its own container; returns the meta record."""
    data = worker / "bwapi-data"
    artifacts = combo_artifacts(bot, race_key)
    for name in artifacts:
        (data / name).unlink(missing_ok=True)

    ini = data / "bwapi.ini"
    text = ini.read_text(encoding="utf-8")
    # the ini travels into the container, so ai= must name the in-game
    # path (Z: is how wine maps /app)
    ai = f"Z:{GAME_DIR}/bwapi-data/ai/{BOTS[bot]['dll']}"
    text = re.sub(r"(?m)^ai=.*$", lambda m: f"ai={ai}", text, count=1)
    ini.write_text(text, encoding="utf-8", newline="\n")

    rel = map_path.relative_to(MAPS_ROOT).as_posix()
    # bot_rs renders the overlay PNGs only with DRAW_MAP_OVERLAYS set.
    # both bots print the map's group-qualified name from PARITY_MAP
    env = {
        "DISPLAY": ":1",
        "PARITY_MAP": rel,
        "DRAW_MAP_OVERLAYS": "1",
        "BWAPI_CONFIG_INI": f"Z:{GAME_DIR}/bwapi-data/bwapi.ini",
        "WINEPREFIX": "/home/starcraft/.wine",
    }
    game = (
        f"cd {GAME_DIR}; "
        "Xvfb :1 -screen 0 1280x1024x24 -nolisten tcp & sleep 2; "
        f"wine {BWH} -l {GAME_DIR}/bwapi-data/BWAPI.dll "
        f"-e {GAME_DIR}/StarCraft.exe --installpath {GAME_DIR} --single "
        f"-m {shlex.quote(GAME_DIR + '/maps/allmaps/' + rel)} "
        f"-n parity -r {RACES[race_key]} --max-frames {MAX_FRAMES} "
        f"> /app/logs/run.log 2>&1; echo EXIT:$? >> /app/logs/run.log"
    )
    cmd = ["timeout", str(timeout), "docker", "run", "--rm", "--user", "0",
           # rootless docker of the test host denies the image user reads
           # (libtinfo: Permission denied), root also fixes volume writes
           "-v", f"{data}:{GAME_DIR}/bwapi-data",
           "-v", f"{worker}:/app/logs",
           "-v", f"{MAPS_ROOT}:{GAME_DIR}/maps/allmaps"]
    for key, value in env.items():
        cmd += ["-e", f"{key}={value}"]
    cmd += [IMAGE, "bash", "-c", game]
    log = worker / "run.log"
    log.unlink(missing_ok=True)

    started = time.monotonic()
    try:
        # the outer timeout kills the docker client. The container then
        # still runs to its own --max-frames exit and --rm reaps it
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              timeout=timeout + 60)
    except subprocess.TimeoutExpired:
        proc = None
    wall = time.monotonic() - started

    # wine's exit status reaches us through the log, not the client code
    code = proc.returncode if proc else -1
    frames = None
    log_text = (log.read_text(encoding="utf-8", errors="replace")
                if log.is_file() else "")
    found = re.search(r"EXIT:(-?\d+)", log_text)
    if found:
        code = int(found.group(1))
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
    """Resume check: every artifact of this combo already collected.
    A crash on the way out counts too - the artifacts decide."""
    return all((dst / name).is_file()
               for name in combo_artifacts(bot, race_key))


# The sdk test fixtures: a full bot_rs run (all races, no filter) ends
# with merging the per-race fixture dumps into the input.txt files the
# sdk tests replay - the race-independent head of one race, then the
# start section of each race. The head must be the same in all three.
FIXTURE_DATA = COMPARISON.parent / "bwapi-rs" / "crates" / "sdk" / "tests" / "data"
FIXTURE_RACES = ("terran", "zerg", "protoss")


def fixture_split(text: str) -> tuple[list[str], list[str]]:
    """The lines before the first `start` section, and it."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("start "):
            return lines[:i], lines[i:]
    raise ValueError("no start section")


def write_fixtures() -> None:
    """Merges the bot_rs fixture dumps of the results tree into the sdk
    test fixtures; maps with missing or inconsistent dumps are reported."""
    written = same = failed = 0
    for combo in sorted(OUT_DIR.rglob("bot_rs-terran")):
        map_dir = combo.parent
        rel = map_dir.relative_to(OUT_DIR)
        try:
            head = None
            sections = []
            for race in FIXTURE_RACES:
                path = map_dir / f"bot_rs-{race}" / "fixture.txt"
                if not path.is_file():
                    raise FileNotFoundError(path)
                this_head, section = fixture_split(
                    path.read_text(encoding="utf-8"))
                if head is None:
                    head = this_head
                elif this_head != head:
                    raise ValueError(
                        f"{path}: the race-independent part differs")
                sections.append(section)
            text = "\n".join(
                head + [line for s in sections for line in s]) + "\n"
            dst = FIXTURE_DATA / rel / "input.txt"
            dst.parent.mkdir(parents=True, exist_ok=True)
            if not dst.is_file() or dst.read_text(encoding="utf-8") != text:
                dst.write_text(text, encoding="utf-8", newline="\n")
                written += 1
            else:
                same += 1
        except (FileNotFoundError, ValueError) as e:
            failed += 1
            say(f"FIXTURE {rel.as_posix()}: {e}")
    say(f"fixtures: {written} input files written, {same} unchanged"
        f"{', ' + str(failed) + ' failed' if failed else ''}")


def worker_loop(jobs: list[tuple], results: dict) -> None:
    while True:
        with queue_lock:
            if not jobs:
                return
            bot, race_key, map_path, name = jobs.pop()
        dst = OUT_DIR / name / f'{bot}-{race_key}'
        if done(bot, dst, race_key):
            with queue_lock:
                results["skipped"] += 1
            continue
        worker = TMP_ROOT / f"worker_{secrets.token_hex(4)}"
        shutil.copytree(WORKER_TEMPLATE, worker)
        missing = []
        try:
            for attempt in range(1, ATTEMPTS + 1):
                meta = run_combo(worker, bot, race_key, map_path, RUN_TIMEOUT)
                meta["attempts"] = attempt
                missing = collect(worker, meta, dst)
                if not missing:
                    # the artifacts decide. BWAPI itself walks into an
                    # access violation on the way out of some runs
                    if meta["exit"] == TEARDOWN_CRASH:
                        say(f"TEARDOWN {name}/{bot}-{race_key}: dump "
                            f"complete, exit {TEARDOWN_CRASH:#x}")
                    elif meta["exit"] != 0:
                        say(f"CRASHED {name}/{bot}-{race_key}: dump "
                            f"complete, exit {meta['exit']}")
                    with queue_lock:
                        results["ok"] += 1
                    break
                say(f"RETRY {name}/{bot}-{race_key}: attempt {attempt}, "
                    f"exit {meta['exit']}"
                    f"{'' if not missing else ', missing ' + ','.join(missing)}")
            else:
                meta["permanent"] = True
                (dst / "meta.json").write_text(
                    json.dumps(meta, indent=2), encoding="utf-8")
                with results_lock:
                    results["failed"] += 1
                    results["failures"].append(
                        f"{name}/{bot}-{race_key}: exit {meta['exit']}"
                        f"{'' if not missing else ', missing ' + ','.join(missing)}"
                        f", kept {worker.name}")
        finally:
            if not missing:
                shutil.rmtree(worker, ignore_errors=True)


def main() -> int:
    global MAX_FRAMES

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("filter", nargs="?", default="",
                        help="substring of the map path")
    parser.add_argument("-w", "--workers", type=int, default=8)
    parser.add_argument("--bot", choices=[*BOTS, "all"], default="all")
    parser.add_argument("--race", choices=[*RACES, "all"], default="all")
    parser.add_argument("--max-frames", type=int, default=MAX_FRAMES)
    args = parser.parse_args()
    MAX_FRAMES = args.max_frames

    TMP_ROOT.mkdir(exist_ok=True)

    maps = sorted(p for p in MAPS_ROOT.rglob("*")
                  if p.suffix.lower() in (".scx", ".scm")
                  and args.filter.lower() in str(p.relative_to(MAPS_ROOT)).lower())
    if not maps:
        print(f"no maps under {MAPS_ROOT} match {args.filter!r}")
        return 1
    names = map_names(maps)
    bots = [*BOTS] if args.bot == "all" else [args.bot]
    races = [*RACES] if args.race == "all" else [args.race]
    prepare_template(bots)
    jobs = [(bot, race, map_path, names[map_path])
            for map_path in maps for race in races for bot in bots]
    say(f"{len(maps)} maps x {len(races)} races x {len(bots)} bots"
        f" = {len(jobs)} combos, {args.workers} workers, image {IMAGE}")

    results = {"ok": 0, "failed": 0, "skipped": 0, "failures": []}
    started = time.monotonic()
    threads = [threading.Thread(target=worker_loop, args=(jobs, results))
               for _ in range(min(args.workers, len(jobs)))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    wall = time.monotonic() - started

    print(f"\nok {results['ok']}, failed {results['failed']},"
          f" skipped {results['skipped']} in {wall:.0f}s")
    if "bot_rs" in bots and not args.filter and set(races) == set(RACES):
        write_fixtures()
    if results["failures"]:
        (OUT_DIR / "_failures.json").write_text(
            json.dumps(results["failures"], indent=2), encoding="utf-8")
        for line in results["failures"]:
            say(f"GAVE UP {line}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
