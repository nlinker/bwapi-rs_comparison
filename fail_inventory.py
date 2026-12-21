import json
import sys
from pathlib import Path

MAPS = Path(__file__).resolve().parent / "maps"

fails = []
# map dirs can sit in thematic subdirs, as the sdk test fixtures do
for combo in sorted(MAPS.rglob("*")):
    meta_file = combo / "meta.json"
    if not combo.is_dir() or not meta_file.is_file():
        continue
    meta = json.loads(meta_file.read_text(encoding="utf-8"))
    if meta.get("exit") == 0:
        continue
    race = combo.name.rsplit("-", 1)[1]
    has_dump = (combo / f"bweb.{race}.txt").is_file()
    fails.append((combo.parent.relative_to(MAPS).as_posix(), combo.name,
                  meta.get("exit"), has_dump))

print(f"total failed: {len(fails)}")
before = [f for f in fails if not f[3]]
after = [f for f in fails if f[3]]
print(f"\ncrash BEFORE dump (no artifacts): {len(before)}")
for name in ("bwembot", "testbot"):
    rows = [f for f in before if f[1].startswith(name)]
    maps = sorted({f[0] for f in rows})
    print(f"  {name}: {len(rows)} combos on {len(maps)} maps: {', '.join(maps)}")
print(f"\ncrash AFTER dump (artifacts present): {len(after)}")
for row in after:
    print(f"  {row[0]}/{row[1]}")
