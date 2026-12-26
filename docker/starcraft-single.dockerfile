# starcraft:single - the headless --single image the parity gauntlet
# (run_parity_linux.py) runs every combo in. The game tree, wine and the
# registry keys come from the starcraft:game base (sc-docker chain).
# Two things the base gets wrong and this layer replaces:
#   - the game files of the base are the ICCUP install (davechurchill.ca
#     Starcraft_1161.zip): its SNP patches touch the game code BWAPI
#     walks into by hardcoded offsets, so the retail SNP files vendored
#     next to this dockerfile overlay them (lesson 71, docs/read/19);
#   - bwh.exe is our bwheadless fork: --single and --max-frames.
ARG BASE=starcraft:game
FROM ${BASE}

USER starcraft
WORKDIR /app

COPY --chown=starcraft:users battle.snp standard.snp SNP_DirectIP.snp /app/sc/
COPY --chown=starcraft:users bwh.exe /app/sc/bwh.exe
