# starcraft:single - the headless --single image the parity gauntlet
# (run_parity_linux.py) runs every combo in. The game tree, wine and the
# registry keys come from the starcraft:game base (sc-docker chain).
# Three things the base gets wrong and this layer replaces:
#   - the game files of the base are the ICCUP install (davechurchill.ca
#     Starcraft_1161.zip): its SNP patches touch the game code BWAPI
#     walks into by hardcoded offsets, so the retail SNP files vendored
#     next to this dockerfile overlay them (lesson 71, docs/read/19);
#   - bwh.exe is our bwheadless fork: --single and --max-frames;
#   - the wine prefix is built by the starcraft user while the gauntlet
#     runs the container as root (lesson 68): wine >= 11 refuses a
#     foreign-owned prefix ("not owned by you"), so the prefix is
#     handed over to root here, once, at build time.
ARG BASE=starcraft:game
FROM ${BASE}

USER root
RUN chown -R root:root /home/starcraft/.wine

USER starcraft
WORKDIR /app

COPY --chown=starcraft:users battle.snp standard.snp SNP_DirectIP.snp /app/sc/
COPY --chown=starcraft:users bwh.exe /app/sc/bwh.exe
