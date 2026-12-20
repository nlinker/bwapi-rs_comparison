#pragma once

#include <BWAPI.h>
#include <bwem.h>

// A dump-only bot: initializes BWEM and the pristine upstream BWEB v1.17,
// then writes bwapi-data/bweb.<race>.txt on the first frame, in the format
// of the bwapi-rs fixtures. testbot writes the same dump through the port:
// the two must agree line by line. With DRAW_MAP_OVERLAYS in the environment it
// also renders the map overlay PNGs, pixel-identical to testbot's.
class DumpModule : public BWAPI::AIModule
{
    bool dumped = false;

public:
    void onStart() override;
    void onFrame() override;

    void dump() const;
    void renderOverlays() const;
};
