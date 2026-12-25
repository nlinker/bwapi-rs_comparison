#!/usr/bin/env bash

set -euo pipefail

export XWIN="$HOME/toolchains/xwin"

clang-22 --driver-mode=cl \
    --target=i686-pc-windows-msvc \
    -fuse-ld=lld \
    /nologo \
    /LD \
    /EHsc \
    /std:c++17 \
    /MT \
    /O2 \
    -I"$HOME/scai/comparison/bot_cpp/bwapi/include" \
    -imsvc "$XWIN/crt/include" \
    -imsvc "$XWIN/sdk/include/ucrt" \
    -imsvc "$XWIN/sdk/include/um" \
    -imsvc "$XWIN/sdk/include/shared" \
    minimal.cpp \
    /link \
    /machine:X86 \
    /out:minimal.dll \
    /libpath:"$XWIN/crt/lib/x86" \
    /libpath:"$XWIN/sdk/lib/ucrt/x86" \
    /libpath:"$XWIN/sdk/lib/um/x86" \
    "$HOME/scai/comparison/bot_cpp/bwapi/lib/BWAPILIB.lib"
