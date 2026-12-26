#!/usr/bin/env bash
# Builds starcraft:single, the transport image of run_parity_linux.py.
#
# Inputs:
#   docker/snp/*.snp - retail SNP files, committed here (the base image
#     carries the ICCUP install whose SNP patches break BWAPI, lesson 71
#     in docs/read/19);
#   bwh.exe - our bwheadless fork build, not committed: build it with
#     bwheadless-rs and pass BWH=path or keep the default next to this
#     script;
#   the starcraft:game base image - wine + the game tree + the registry
#     keys, from the sc-docker chain (3rdparty/sc-docker).
#
#   BASE, TAG - override the base image and the resulting tag.

set -euo pipefail

cd "$(dirname "$0")"

BWH="${BWH:-bwh.exe}"
BASE="${BASE:-starcraft:game}"
TAG="${TAG:-starcraft:single}"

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

if ! docker image inspect "$BASE" > /dev/null 2>&1; then
    echo "missing base image $BASE - see docs/read/25 for its build" >&2
    exit 1
fi

CTX="$(mktemp -d)"
trap 'rm -rf "$CTX"' EXIT
cp docker/snp/battle.snp docker/snp/standard.snp docker/snp/SNP_DirectIP.snp "$CTX/"
cp "$BWH" "$CTX/bwh.exe"
cp docker/starcraft-single.dockerfile "$CTX/Dockerfile"

docker build --build-arg BASE="$BASE" -t "$TAG" "$CTX"
echo "OK: $TAG from $BASE"
