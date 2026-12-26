#pragma once

#include <BWAPI.h>
#include <bwem.h>

#include <utility>
#include <vector>

// A dump-only bot: initializes BWEM and the pristine upstream BWEB v1.17,
// then writes bwapi-data/bweb.<race>.txt on the first frame, in the format
// of the bwapi-rs fixtures. testbot writes the same dump through the port:
// the two must agree line by line. With DRAW_MAP_OVERLAYS in the environment it
// also renders the map overlay PNGs, pixel-identical to testbot's.
class DumpModule : public BWAPI::AIModule
{
    bool dumped = false;

    // The used and reserved tile grids after onStart, the stations, the
    // wall and the blocks, as the snapshots of the port.
    std::vector<std::pair<std::vector<int>, std::vector<int>>> stages;

public:
    void onStart() override;
    void onFrame() override;

    void dump() const;
#if defined(PARITY_OVERLAYS)
    void renderOverlays() const;
#endif
};
