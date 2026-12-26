#!/usr/bin/env bash
# Builds starcraft:single, the transport image of run_parity_linux.py.
#
# Default: the full chain from scratch - the sc-docker layers (wine,
# bwapi, java), the game layer from a StarCraft 1.16.1 install zip, and
# our headless --single layer on top. The first run downloads the game
# (davechurchill.ca Starcraft_1161.zip, the ICCUP install: its SNP
# patches break BWAPI - the retail SNP files vendored in docker/snp
# overlay them in the top layer); point STARCRAFT_ZIP at a local zip to
# skip the download. The sc-docker checkout at ../3rdparty/sc-docker is
# cloned on demand. The wine/bwapi/java layers need the internet (apt,
# winehq, vcrun2015, corretto).
#
# --shallow: starcraft:game already exists - build only the top layer,
# no internet needed. --no-cache: ignore the build cache everywhere
# (a stale cache from an old daemon state fails builds with
# "libc.so.6: Permission denied" under a RUN as a non-root image user).
#
# Other inputs:
#   bwh.exe - our bwheadless fork build, not committed: build it with
#     bwheadless-rs and pass BWH=path or keep the default next to this
#     script;
#   docker/snp/*.snp - retail SNP files, committed here.
#
#   BASE, TAG, SC_DOCKER, STARCRAFT_ZIP - overrides.

set -euo pipefail

cd "$(dirname "$0")"

BWH="${BWH:-bwh.exe}"
BASE="${BASE:-starcraft:game}"
TAG="${TAG:-starcraft:single}"
SC_DOCKER="${SC_DOCKER:-$(pwd)/../3rdparty/sc-docker}"
ZIP_URL="https://davechurchill.ca/starcraft/files/Starcraft_1161.zip"

SHALLOW=0
NOCACHE=0
for arg in "$@"; do
    case "$arg" in
        --shallow)  SHALLOW=1 ;;
        --no-cache) NOCACHE=1 ;;
        *) echo "usage: build_docker.sh [--shallow] [--no-cache]" >&2; exit 1 ;;
    esac
done
# Layers cached by an older daemon state can carry host-side permissions
# the current rootless daemon will not pass through: the first RUN as a
# non-root image user then dies with "libc.so.6: Permission denied".
# --no-cache sidesteps such a poisoned cache without pruning it for
# every other build; also the way to force a verifiably clean rebuild.
CACHE_FLAGS=()
((NOCACHE)) && CACHE_FLAGS=(--no-cache)

if [ ! -f "$BWH" ]; then
    echo "missing $BWH - build the bwheadless fork first (bwheadless-rs)" >&2
    exit 1
fi
for f in battle.snp standard.snp SNP_DirectIP.snp; do
    if [ ! -f "docker/snp/$f" ]; then
        echo "missing docker/snp/$f" >&2
        exit 1
    fi
done

if ((SHALLOW)); then
    docker image inspect "$BASE" > /dev/null 2>&1 \
        || { echo "missing base image $BASE - run without --shallow to build the chain" >&2; exit 1; }
else
    if [ ! -d "$SC_DOCKER" ]; then
        echo "cloning sc-docker into $SC_DOCKER"
        mkdir -p "$(dirname "$SC_DOCKER")"
        git clone --depth 1 https://github.com/basil-ladder/sc-docker "$SC_DOCKER"
    fi
    LOCAL="$SC_DOCKER/scbw/local_docker"
    if [ ! -f "$LOCAL/starcraft.zip" ]; then
        if [ -n "${STARCRAFT_ZIP:-}" ] && [ -f "$STARCRAFT_ZIP" ]; then
            cp "$STARCRAFT_ZIP" "$LOCAL/starcraft.zip"
        else
            echo "downloading the game from $ZIP_URL (set STARCRAFT_ZIP to use a local zip)"
            curl -fSL "$ZIP_URL" -o "$LOCAL/starcraft.zip"
        fi
    fi
    # game.dockerfile unzips as USER starcraft: files COPYed into the
    # layer keep their source mode, and a 600 zip or player file (cp -p,
    # a manual download) kills that RUN with Permission denied
    chmod 644 "$LOCAL/starcraft.zip" "$LOCAL"/player.*
    if command -v unzip > /dev/null; then
        unzip -tq "$LOCAL/starcraft.zip" > /dev/null
    fi

    # the chain of sc-docker (their build_images.sh): wine -> bwapi ->
    # play -> java, then the game layer over the unpacked zip. java
    # builds FROM starcraft:play, so play cannot be skipped.
    BUILD_ARGS="--build-arg BOT_UID=${BOT_UID:-2001} --build-arg STARCRAFT_UID=${STARCRAFT_UID:-$(id -u)}"
    (cd "$SC_DOCKER/docker" \
        && docker build ${CACHE_FLAGS[@]+"${CACHE_FLAGS[@]}"} $BUILD_ARGS -f dockerfiles/wine.dockerfile  -t starcraft:wine  . \
        && docker build ${CACHE_FLAGS[@]+"${CACHE_FLAGS[@]}"} $BUILD_ARGS -f dockerfiles/bwapi.dockerfile -t starcraft:bwapi . \
        && docker build ${CACHE_FLAGS[@]+"${CACHE_FLAGS[@]}"} $BUILD_ARGS -f dockerfiles/play.dockerfile  -t starcraft:play  . \
        && docker build ${CACHE_FLAGS[@]+"${CACHE_FLAGS[@]}"} $BUILD_ARGS -f dockerfiles/java.dockerfile  -t starcraft:java  .)
    (cd "$LOCAL" && docker build ${CACHE_FLAGS[@]+"${CACHE_FLAGS[@]}"} $BUILD_ARGS -f game.dockerfile -t "$BASE" .)
fi

CTX="$(mktemp -d)"
trap 'rm -rf "$CTX"' EXIT
cp docker/snp/battle.snp docker/snp/standard.snp docker/snp/SNP_DirectIP.snp "$CTX/"
cp "$BWH" "$CTX/bwh.exe"
cp docker/starcraft-single.dockerfile "$CTX/Dockerfile"

docker build ${CACHE_FLAGS[@]+"${CACHE_FLAGS[@]}"} --build-arg BASE="$BASE" -t "$TAG" "$CTX"
echo "OK: $TAG from $BASE"
