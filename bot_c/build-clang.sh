#!/usr/bin/env bash

# bot_c is built with Clang targeting the Microsoft C++ ABI.
# Target: i686-pc-windows-msvc
#
# All C++ sources, including BWAPI, BWEM and BWEB, must be
# compiled with this toolchain. Do not mix MinGW-built objects.

set -euo pipefail

# --------------------------------------------------------------------
# Configuration
# --------------------------------------------------------------------

VENDOR="$HOME/scai/bwapi-rs/crates/bwapi/vendor/bwapi"
XWIN="$HOME/toolchains/xwin"

CLANG="clang-22"
TARGET="i686-pc-windows-msvc"

OUT="build-clang"
JOBS=12

cd "$(dirname "$0")"

# --------------------------------------------------------------------
# Include paths
# --------------------------------------------------------------------

INCLUDES=(
    -Ibwapi/include
    -IBWEM/include
    -IBWEM/src
    -IBWEB
    -Isrc
)

MSVC_INCLUDES=(
    -imsvc "$XWIN/crt/include"
    -imsvc "$XWIN/sdk/include/ucrt"
    -imsvc "$XWIN/sdk/include/um"
    -imsvc "$XWIN/sdk/include/shared"
)

# --------------------------------------------------------------------
# Compiler flags
# --------------------------------------------------------------------

CXXFLAGS=(
    /nologo
    /c
    /EHsc
    /std:c++17
    /MT
    /O2

    /DBUILD_DEBUG=0
    /DNOMINMAX
    /DPARITY_OVERLAYS
    /DWIN32
    /D_WIN32_WINNT=0x0501
    /DNTDDI_VERSION=0x05010300

    /FIcfloat
    /FIcstring
)

# --------------------------------------------------------------------
# Source files
# --------------------------------------------------------------------

shopt -s nullglob

SOURCES=(
    "$VENDOR"/bwapi/BWAPILIB/Source/*.cpp
    "$VENDOR"/bwapi/BWAPILIB/UnitCommand.cpp
    BWEM/src/*.cpp
    BWEB/*.cpp
    src/*.cpp
)

if ((${#SOURCES[@]} == 0)); then
    echo "ERROR: no source files found"
    exit 1
fi

# --------------------------------------------------------------------
# Prepare output directory
# --------------------------------------------------------------------

rm -rf "$OUT"
mkdir -p "$OUT/obj"

: > "$OUT/errors.log"
: > "$OUT/link.log"

export OUT

# --------------------------------------------------------------------
# Compile one source file
# --------------------------------------------------------------------

compile_one() {
    local source="$1"
    local index="$2"

    local name
    name="$(basename "${source%.cpp}")"

    local object
    object="$OUT/obj/${index}_${name}.obj"

    "$CLANG" \
        --driver-mode=cl \
        --target="$TARGET" \
        "${CXXFLAGS[@]}" \
        "${INCLUDES[@]}" \
        "${MSVC_INCLUDES[@]}" \
        "$source" \
        "/Fo$object" \
        2>> "$OUT/errors.log"
}


# --------------------------------------------------------------------
# Parallel compilation
# --------------------------------------------------------------------

echo "Compiling ${#SOURCES[@]} source files..."
echo "Compiler: $CLANG"
echo "Target:   $TARGET"
echo "Jobs:     $JOBS"

pids=()
compile_failed=0

for i in "${!SOURCES[@]}"; do
    compile_one "${SOURCES[$i]}" "$i" &
    pids+=("$!")

    if ((${#pids[@]} >= JOBS)); then
        if ! wait "${pids[0]}"; then
            compile_failed=1
        fi

        pids=("${pids[@]:1}")
    fi
done

# Wait for remaining compilation jobs.

for pid in "${pids[@]}"; do
    if ! wait "$pid"; then
        compile_failed=1
    fi
done

if ((compile_failed)); then
    echo "COMPILE_ERRORS"
    tail -80 "$OUT/errors.log"
    exit 1
fi

echo "Compilation successful."

# --------------------------------------------------------------------
# Link DLL
# --------------------------------------------------------------------

echo "Linking..."

if ! "$CLANG" \
    --driver-mode=cl \
    --target="$TARGET" \
    -fuse-ld=lld \
    /nologo \
    /LD \
    /MT \
    "$OUT"/obj/*.obj \
    /link \
    /MACHINE:X86 \
    gdiplus.lib \
    /OUT:"$OUT/bot_c.dll" \
    /LIBPATH:"$XWIN/crt/lib/x86" \
    /LIBPATH:"$XWIN/sdk/lib/ucrt/x86" \
    /LIBPATH:"$XWIN/sdk/lib/um/x86" \
    2> "$OUT/link.log"
then
    echo "LINK_ERRORS"
    tail -80 "$OUT/link.log"
    exit 1
fi

echo "OK: $OUT/bot_c.dll"
