#pragma once

#include <BWAPI.h>

// The upstream FAP (N00byEdge/FAP, ac3c005) dump bot: on start it runs
// deterministic scenarios through FAP and writes them, the units FAP built
// and the survivors to bwapi-data/fap.txt, for the port to replay.
class DumpModule : public BWAPI::AIModule
{
public:
    void onStart() override;
    void onFrame() override {}
    void onEnd(bool isWinner) override { (void)isWinner; }
    void onSendText(std::string text) override { (void)text; }
    void onReceiveText(BWAPI::Player player, std::string text) override { (void)player; (void)text; }
    void onPlayerLeft(BWAPI::Player player) override { (void)player; }
    void onNukeDetect(BWAPI::Position target) override { (void)target; }
    void onUnitDiscover(BWAPI::Unit unit) override { (void)unit; }
    void onUnitEvade(BWAPI::Unit unit) override { (void)unit; }
    void onUnitShow(BWAPI::Unit unit) override { (void)unit; }
    void onUnitHide(BWAPI::Unit unit) override { (void)unit; }
    void onUnitCreate(BWAPI::Unit unit) override { (void)unit; }
    void onUnitDestroy(BWAPI::Unit unit) override { (void)unit; }
    void onUnitMorph(BWAPI::Unit unit) override { (void)unit; }
    void onUnitRenegade(BWAPI::Unit unit) override { (void)unit; }
    void onSaveGame(std::string gameName) override { (void)gameName; }
    void onUnitComplete(BWAPI::Unit unit) override { (void)unit; }
};
