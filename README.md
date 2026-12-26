# bwapi-rs SDK parity gauntlet

Byte-exact comparison of the BWAPI ports: the C++ originals (BWEM, BWEB,
FAP, vendored as the `bot_c` and `fap_c` dumpers) against their Rust
ports in the `sdk` branch of [bwapi-rs](https://github.com/nlinker/bwapi-rs/tree/sdk)
(`bot_rs`). Every bot plays headless single-player matches on every map
as every race through `bwh` (bwheadless-rs); the dumps are compared byte
to byte. Results land in `output_maps/<group>/<map>/<bot>-<race>/`,
resumable, a combo is done when its artifacts are complete.

## Windows

Dependencies: Windows SDK (`winget install Microsoft.WindowsSDK.10.0.22000`),
MSBuild (VS 2022), Rust with `rustup target add i686-pc-windows-msvc`,
the game at `../scbw`, checkouts at `../bwapi-rs` and `../bwheadless-rs`.

```
build_windows.bat                # bot_c, fap_c (MSVC) + bot_rs, bwh (cargo)
python run_parity_windows.py     # all combos -> output_maps/
python run_comparison.py         # diff bot_rs against the bot_c reference
python png_diff.py               # pixel-diff overlay PNGs (encoders differ)
```

## Linux

Dependencies: clang-22 + lld, an xwin splat at `~/toolchains/xwin`,
cargo-xwin (one-time setup in docs/read/25), docker, checkouts at
`../bwapi-rs` and `../bwheadless-rs`, maps under `../bwapi-rs/maps`.

```
bash build_linux.sh              # bot_c, fap_c (clang-xwin) + bot_rs, bwh (cargo-xwin)
bash build-docker.sh             # starcraft:single (once, or after a bwh change)
python3 run_parity_linux.py      # a container per combo -> ~/scai/output_maps_linux/
python3 compare_linux.py         # md5 against the Windows reference dumps
```

## The dumps

- `bot_c` ([DumpModule.cpp](bot_c/src/DumpModule.cpp)): `bweb.<race>.txt`
  (BWEM+BWEB answers), overlay PNGs, `walk.txt`
- `fap_c` ([DumpModule.cpp](fap_c/src/DumpModule.cpp)): `fap.txt`, 64
  deterministic FAP fights per map (`in`/`fu`/`out` lines) - the port
  replays them
- `bot_rs`: the same artifacts produced through the Rust port

## The fixtures of the sdk tests

A full `bot_rs` run also feeds the sdk test fixtures:

```
python merge_fixtures.py          # fixture.txt -> tests/data/*/input.txt
python make_fixtures.py bot_rs    # race dumps -> tests/data/*/bweb.<race>.txt
cd ../bwapi-rs && TEST_MAPS=all UPDATE_ANSWERS=1 cargo test -p bwapi-sdk
```
