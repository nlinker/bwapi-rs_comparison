# bwapi-rs SDK library comparison

The project to compare behavior between C++ projects
- https://github.com/N00byEdge/BWEM-community/
- https://github.com/Cmccrave/BWEB/
- https://github.com/N00byEdge/FAP/

...And theirs Rust ports in the `sdk` branch of `bwapi-rs`
https://github.com/nlinker/bwapi-rs/tree/sdk


## Build bots

The one-shot scripts build everything the gauntlet needs - bot_c, fap_c
(C++), bot_rs and the bwh launcher (Rust) - after which only the parity
run is left:

```
build_windows.bat     # Windows: MSVC + cargo, i686-pc-windows-msvc
bash build_linux.sh   # Linux: clang-xwin + cargo-xwin (docs/read/25)
```

Both check the `../bwapi-rs` checkout (the vendored BWAPI tree the C++
bots compile against, the crates bot_rs links by path) first and verify
every artifact at the end.

### Windows

Global build dependencies:
- For C++ `winget install Microsoft.WindowsSDK.10.0.22000`
- For Rust: `rustup target add i686-pc-windows-msvc`

To build bot_c.dll run the following (powershell) command, or change to cmd syntax. Correct the paths for your case
```ps
& "C:\Program Files\Microsoft Visual Studio\2022\Community\Msbuild\Current\Bin\MSBuild.exe" `
  D:\scai\comparison\bot_c\bot_c.vcxproj `
  /p:Configuration=Release /p:Platform=Win32 /m /nologo
```

To build bot_rs.dll run the following command
```ps
cd D:\scai\comparison\bot_rs
cargo build --release --target i686-pc-windows-msvc
```

### Linux

Example for Ubuntu, at first you need to install MinGW (it is needed 0.5Gb space):
```sh
sudo apt install g++-mingw-w64-i686 binutils-mingw-w64-i686
```

To build bot_c.dll under Linux
```sh
TODO
``` 

To build bot_rs.dll under Linux
```sh
TODO
```


## The method

For BWEM + BWEB the `bot_c` is created, it is normal C++ AIModule
with the dependencies vendored, and it implements [DumpModule.cpp](bot_c/src/DumpModule.cpp)
so that once it is loaded into Starcraft, it dumps the following files:
```
bweb.protoss.txt   // if race=Protoss is specified in bwapi.ini
bweb.terran.txt    // if race=Terran is specified in bwapi.ini
bweb.zerg.txt      // if race=Zerg is specified in bwapi.ini 
map-overlay-area.png
map-overlay.png
meta.json
```
The files land in `output_maps/<group>/<map-name>/<bot>-<race>/`, mirroring the
layout of the sdk test fixtures, one directory per map, bot and race
combination.

After that the Rust equivalent `bot_rs` runs and dumps the same
files through its port, and the results are compared:

```
python run_parity_windows.py                 # run all combos, N workers (worker_template copies)
python run_comparison.py             # diff the collected dumps of bot_rs against the bot_c reference
python png_diff.py                   # pixel-diff the overlay PNGs (encoders differ, pixels must not)
```

Both bots run headless through `bwh` (bwheadless-rs) as true single
player games with a `--max-frames` budget, several instances in
parallel. `meta.json` records exit code, frames and wall time per
combo, and a recorded clean finish is skipped, so an interrupted run
resumes where it stopped.

## The fixtures of the sdk tests

`bot_rs` also writes `fixture.txt` (what BWAPI reports of the map at the
start, for its race, in the format of `crates/sdk/tests/fixture/mod.rs`)
and `walk.txt` (the walkability grids the searches run on, as a side
comparison artifact). A full run of all races then feeds the sdk test
fixtures:

```sh
python merge_fixtures.py          # output_maps/*/bot_rs-*/fixture.txt -> tests/data/*/input.txt
python make_fixtures.py bot_rs   # the race dumps -> tests/data/*/bweb.<race>.txt

cd ../bwapi-rs
TEST_MAPS=all UPDATE_ANSWERS=1 cargo test -p bwapi-sdk   # rewrite the answers
```
