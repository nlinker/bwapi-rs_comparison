#!/usr/bin/env bash

# Builds every project the Linux parity gauntlet needs: the C++ dumpers
# (bot_c, fap_c) with clang in the MSVC ABI, the Rust ones (bot_rs, bwh)
# with cargo-xwin. After this only `python3 run_parity_linux.py` is left
# to run. One-time toolchain setup: docs/read/25 (clang-22 + xwin splat
# at ~/toolchains/xwin, cargo-xwin, the rustup target for the pinned
# toolchain).

set -euo pipefail

cd "$(dirname "$0")"

# bwapi-rs: the vendored BWAPI tree the C++ bots compile against and
# the crates bot_rs links by path. A fresh clone skips its submodule
# (crates/bwapi/vendor/bwapi), a plain checkout dir is not enough
BWAPI_VENDOR="../bwapi-rs/crates/bwapi/vendor/bwapi/bwapi/BWAPILIB/Source"
if [ ! -d "$BWAPI_VENDOR" ]; then
    echo "ERROR: missing $BWAPI_VENDOR" >&2
    echo "  a bwapi-rs clone without its submodule - run" >&2
    echo "  git submodule update --init in ../bwapi-rs" >&2
    exit 1
fi
if [ ! -f "../bwheadless-rs/Cargo.toml" ]; then
    echo "ERROR: no bwheadless-rs checkout at ../bwheadless-rs" >&2
    exit 1
fi
if [ ! -d "$HOME/toolchains/xwin" ]; then
    echo "ERROR: no xwin splat at ~/toolchains/xwin" >&2
    echo "  cargo xwin --accept-license --arch x86 splat --output ~/toolchains/xwin" >&2
    exit 1
fi
command -v clang-22 > /dev/null \
    || { echo "ERROR: clang-22 missing - from the llvm apt repo" >&2
         echo "  (apt.llvm.org), then apt install clang-22 lld-22" >&2
         exit 1; }

RUSTUP="${RUSTUP:-$HOME/.cargo/bin/rustup}"
[ -x "$RUSTUP" ] || RUSTUP="$(command -v rustup || true)"
[ -n "$RUSTUP" ] || { echo "ERROR: rustup missing" >&2; exit 1; }

CARGO="${CARGO:-$HOME/.cargo/bin/cargo}"
[ -x "$CARGO" ] || CARGO="$(command -v cargo || true)"
[ -n "$CARGO" ] || { echo "ERROR: cargo missing" >&2; exit 1; }
"$CARGO" xwin --version > /dev/null 2>&1 \
    || { echo "ERROR: cargo-xwin missing - the cargo subcommand," >&2
         echo "  not the xwin splat tool. Install: cargo install cargo-xwin --locked" >&2
         exit 1; }

# rustup target for the toolchain a project pins (or the default)
target_add() {
    local channel
    channel="$(sed -n 's/^channel *= *"\(.*\)".*/\1/p' \
        "$1/rust-toolchain.toml" 2>/dev/null || true)"
    if [ -n "$channel" ]; then
        "$RUSTUP" target add --toolchain "$channel" i686-pc-windows-msvc
    else
        "$RUSTUP" target add i686-pc-windows-msvc
    fi
}

echo "[1/4] bot_c (clang i686-pc-windows-msvc)"
bash bot_c/build-clang.sh

echo "[2/4] fap_c (clang i686-pc-windows-msvc)"
bash fap_c/build-clang.sh

# the MSVC STL headers of the xwin cache demand Clang >= 19, and a bare
# "clang-cl" is PATH luck (the system one is 14): put llvm-22 first, so
# cargo-xwin's --cross-compiler clang-cl resolves to the right one
export PATH="/usr/lib/llvm-22/bin:${PATH}"

echo "[3/4] bot_rs (cargo xwin)"
(
    cd bot_rs
    target_add .
    # known benign warnings of the vendored BWAPI under the bwapi crate's
    # -WX: the typeNames comdat and the deprecated implicit copy ctor
    CXXFLAGS="-Wno-undefined-var-template -Wno-deprecated-copy-with-user-provided-copy" \
        "$CARGO" xwin build --target i686-pc-windows-msvc --release --xwin-arch x86
)

echo "[4/4] bwh (cargo xwin)"
(
    cd ../bwheadless-rs
    target_add .
    "$CARGO" xwin build --target i686-pc-windows-msvc --release --xwin-arch x86
)
cp ../bwheadless-rs/target/i686-pc-windows-msvc/release/bwh.exe bwh.exe

for f in bot_c/build-clang/bot_c.dll fap_c/build-clang/fap_c.dll \
         bot_rs/target/i686-pc-windows-msvc/release/bot_rs.dll bwh.exe \
         worker_template/bwapi-data/BWAPI.dll; do
    if [ ! -f "$f" ]; then
        echo "ERROR: missing $f" >&2
        exit 1
    fi
done

echo
echo "All built. Run: python3 run_parity_linux.py"
echo "Note: the docker image carries its own bwh.exe - rebuild it with"
echo "build_docker.sh if you changed the launcher."
