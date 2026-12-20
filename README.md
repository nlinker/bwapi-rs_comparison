# bwapi-rs SDK library comparison

The project to compare behavior between C++ projects
- https://github.com/N00byEdge/BWEM-community/
- https://github.com/Cmccrave/BWEB/
- https://github.com/N00byEdge/FAP/

...And theirs Rust ports in the `sdk` branch of `bwapi-rs`
https://github.com/nlinker/bwapi-rs/tree/sdk

## The method

For BWEM + BWEB the `bwembot_cpp` is created, it is normal C++ AIModule
with the dependencies vendored, and it implements [DumpModule.cpp](bwembot_cpp/src/DumpModule.cpp)
so that once it is loaded into Starcraft, it dumps the following files:
```
bweb.protoss.txt   // if race=Protoss is specified in bwapi.ini
bweb.terran.txt    // if race=Terran is specified in bwapi.ini
bweb.zerg.txt      // if race=Zerg is specified in bwapi.ini 
map-overlay-area.png
map-overlay.png
meta.json
```
The files land in `maps/<map-name>/<bot>-<race>/`, one directory per
map, bot and race combination.

After that the Rust equivalent `testbot-rs` runs and dumps the same
files through its port, and the results are compared:

```
python parity_run.py                 # run all combos, N workers (testbot01 is the template worker)
python run_comparison.py --compare   # diff the text dumps against the bwembot_cpp reference
python png_diff.py                   # pixel-diff the overlay PNGs (encoders differ, pixels must not)
```

Both bots run headless through `bwh` (bwheadless-rs) as true single
player games with a `--max-frames` budget, several instances in
parallel. `meta.json` records exit code, frames and wall time per
combo, and a recorded clean finish is skipped, so an interrupted run
resumes where it stopped.
