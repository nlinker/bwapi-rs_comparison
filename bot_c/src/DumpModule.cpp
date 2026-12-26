#define _CRT_SECURE_NO_WARNINGS

#include "DumpModule.h"

#include "BWEB.h"

#include <objidl.h>
#if defined(PARITY_OVERLAYS)
#include <gdiplus.h>
#endif

#include <algorithm>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <set>
#include <string>
#include <vector>

#if defined(PARITY_OVERLAYS)
#pragma comment(lib, "gdiplus.lib")
#endif

using namespace BWEB;

void DumpModule::onStart()
{
    if (BWAPI::Broodwar->isReplay() || !BWAPI::Broodwar->self())
        return;

    auto & map = BWEM::Map::Instance();
    map.Initialize(BWAPI::BroodwarPtr);
    map.EnableAutomaticPathAnalysis();
    map.FindBasesForStartingLocations();

    // The layout of the own race, the preset wall and the blocks: the same
    // order the port runs in. Upstream BWEB null-derefs its stations on
    // degenerate maps: no starting main (no bases at all), no natural, a
    // station without a chokepoint (islands, resource-only maps). The port
    // skips the wall and the blocks in all these cases - skip both the
    // same way. The used and reserved grids are kept per stage, as the
    // snapshots of the port.
    const int gridW = BWAPI::Broodwar->mapWidth();
    const int gridH = BWAPI::Broodwar->mapHeight();
    auto snapshot = [gridW, gridH]() {
        std::vector<int> used(static_cast<size_t>(gridW) * gridH, 0);
        std::vector<int> reserved(static_cast<size_t>(gridW) * gridH, 0);
        for (int y = 0; y < gridH; ++y)
        for (int x = 0; x < gridW; ++x)
        {
            const BWAPI::TilePosition t(x, y);
            const BWAPI::UnitType type = Map::isUsed(t);
            // 0 stands for none: the id of UnitTypes::None is not 0
            used[y * gridW + x] = type == BWAPI::UnitTypes::None ? 0 : type.getID();
            reserved[y * gridW + x] = Map::isReserved(t) ? 1 : 0;
        }
        return std::make_pair(used, reserved);
    };

    Map::onStart();
    stages.push_back(snapshot());
    Stations::findStations();
    stages.push_back(snapshot());
    const BWEB::Station * natural = Stations::getStartingNatural();
    if (natural != nullptr && natural->getChokepoint() != nullptr)
    {
        const BWAPI::Race race = BWAPI::Broodwar->self()->getRace();
        if (race == BWAPI::Races::Terran)       Walls::createTerranWall();
        else if (race == BWAPI::Races::Protoss) Walls::createProtossWall();
        else                                    Walls::createZergWall();
    }
    stages.push_back(snapshot());
    const BWEB::Station * main = Stations::getStartingMain();
    if (main != nullptr && main->getChokepoint() != nullptr)
        Blocks::findBlocks();
    else
    {
        // Upstream dereferences the chokeless main here and crashes, but
        // its Blocks::initialize has reserved the surroundings of every
        // main station before that point. The port runs that far instead
        // of crashing: reproduce the reserves of Blocks::initialize.
        for (const auto & station : Stations::getStations())
            if (station.isMain())
                Map::addReserve(station.getBase()->Location()
                                    - BWAPI::TilePosition(1, 1), 6, 5);
    }

    BWAPI::Broodwar->setLocalSpeed(0);
    BWAPI::Broodwar->setFrameSkip(0);
}

void DumpModule::onFrame()
{
    if (!dumped && !BWAPI::Broodwar->isReplay())
    {
        dumped = true;
        dump();
#if defined(PARITY_OVERLAYS)
        const char * overlays = std::getenv("DRAW_MAP_OVERLAYS");
        if (overlays != nullptr && std::strcmp(overlays, "0") != 0)
            renderOverlays();
#endif
    }
}

void DumpModule::dump() const
{
    const BWAPI::Race race = BWAPI::Broodwar->self()->getRace();
    const char * raceName = race == BWAPI::Races::Terran ? "terran" :
                            race == BWAPI::Races::Protoss ? "protoss" : "zerg";
    std::ofstream out("bwapi-data/bweb." + std::string(raceName) + ".txt", std::ios::binary);

    auto tile = [](BWAPI::TilePosition t) {
        return std::to_string(t.x) + "," + std::to_string(t.y);
    };
    auto tiles = [&](const std::set<BWAPI::TilePosition> & ts) {
        std::string all;
        for (const auto & t : ts)
        {
            if (!all.empty()) all += " ";
            all += tile(t);
        }
        return all;
    };
    auto slot = [&](BWAPI::TilePosition t) { return t.isValid() ? tile(t) : std::string("-"); };
    auto angle = [](double value) {
        char buffer[64];
        snprintf(buffer, sizeof buffer, "%.9f", value);
        return std::string(buffer);
    };
    // The bits of the angle quantized through the printed 9-digit text:
    // the last-bit libm difference of the port's atan2 must not reach the
    // fixtures, and both sides print the same 9 digits, so the round trip
    // gives both the same double.
    auto angleBits = [](double value) {
        char buffer[64];
        snprintf(buffer, sizeof buffer, "%.9f", value);
        const double rounded = strtod(buffer, nullptr);
        unsigned long long bits;
        std::memcpy(&bits, &rounded, sizeof bits);
        snprintf(buffer, sizeof buffer, "%016llx", bits);
        return std::string(buffer);
    };

    // The hash of the fixture answers: FNV-1a over the little-endian bytes
    // of the values, with the prime the port spells 0x0100_0000_01b3.
    auto answerHash = [](const std::vector<long long> & values) {
        unsigned long long h = 0xcbf29ce484222325ULL;
        for (long long value : values)
            for (unsigned i = 0; i < 8; ++i)
            {
                h ^= static_cast<unsigned char>(value >> (i * 8));
                h *= 0x0100000001b3ULL;
            }
        char buffer[32];
        snprintf(buffer, sizeof buffer, "%016llx", h);
        return std::string(buffer);
    };
    auto gridLine = [&](std::ostream & out, const std::string & name,
                        const std::vector<long long> & values) {
        const auto count = static_cast<int>(std::count_if(
            values.begin(), values.end(), [](long long v) { return v != 0; }));
        out << name << " " << count << " " << answerHash(values) << "\n";
    };
    const int gridW = BWAPI::Broodwar->mapWidth();
    const int gridH = BWAPI::Broodwar->mapHeight();
    auto usedGrid = [gridW, gridH]() {
        std::vector<long long> values;
        values.reserve(static_cast<size_t>(gridW) * gridH);
        for (int y = 0; y < gridH; ++y)
        for (int x = 0; x < gridW; ++x)
        {
            const BWAPI::UnitType used = Map::isUsed(BWAPI::TilePosition(x, y));
            // the type id + 1 of the port answers, 0 for none
            values.push_back(used == BWAPI::UnitTypes::None ? 0 : used.getID() + 1);
        }
        return values;
    };
    auto reservedGrid = [gridW, gridH]() {
        std::vector<long long> values;
        values.reserve(static_cast<size_t>(gridW) * gridH);
        for (int y = 0; y < gridH; ++y)
        for (int x = 0; x < gridW; ++x)
            values.push_back(Map::isReserved(BWAPI::TilePosition(x, y)) ? 1 : 0);
        return values;
    };
    auto stageGrids = [&](const std::pair<std::vector<int>, std::vector<int>> & stage) {
        std::pair<std::vector<long long>, std::vector<long long>> values;
        values.first.reserve(stage.first.size());
        // the type ids of the snapshots turn into the values of the answers
        for (int id : stage.first) values.first.push_back(id == 0 ? 0 : id + 1);
        values.second.reserve(stage.second.size());
        for (int r : stage.second) values.second.push_back(r);
        return values;
    };
    static const BWAPI::UnitType placeTypes[] = {
        BWAPI::UnitTypes::Protoss_Pylon, BWAPI::UnitTypes::Terran_Supply_Depot,
        BWAPI::UnitTypes::Protoss_Gateway, BWAPI::UnitTypes::Zerg_Spawning_Pool,
        BWAPI::UnitTypes::Terran_Command_Center, BWAPI::UnitTypes::Zerg_Hatchery,
    };
    // The port's can_place: like Map::isPlaceable, except a resource depot
    // keeps away from the minerals and geysers of BWEM only - the units and
    // creep of canBuildHere are not checked there.
    auto clearOfResources = [](const BWAPI::TilePosition & lt) {
        auto nearby = [&](const BWAPI::TilePosition & tp, int left, int up) {
            return tp.x > lt.x - left && tp.y > lt.y - up
                && tp.x < lt.x + 7 && tp.y < lt.y + 6;
        };
        for (const auto & m : BWEM::Map::Instance().Minerals())
            if (nearby(m->TopLeft(), 5, 4)) return false;
        for (const auto & g : BWEM::Map::Instance().Geysers())
            if (nearby(g->TopLeft(), 7, 5)) return false;
        return true;
    };
    auto placeableLikePort = [&](BWAPI::UnitType type, BWAPI::TilePosition location) {
        if (type.requiresCreep())
            for (auto x = location.x; x < location.x + type.tileWidth(); ++x)
                if (!BWAPI::Broodwar->isBuildable(BWAPI::TilePosition(
                        x, location.y + type.tileHeight())))
                    return false;
        if (type.isResourceDepot() && !clearOfResources(location))
            return false;
        for (auto x = location.x; x < location.x + type.tileWidth(); ++x)
            for (auto y = location.y; y < location.y + type.tileHeight(); ++y)
            {
                const BWAPI::TilePosition tile(x, y);
                if (!tile.isValid()
                    || !BWAPI::Broodwar->isBuildable(tile)
                    || !BWAPI::Broodwar->isWalkable(BWAPI::WalkPosition(tile))
                    || Map::isUsed(tile) != BWAPI::UnitTypes::None)
                    return false;
            }
        return true;
    };

    out << "answers bweb 1\n";
    if (const char * parityMap = std::getenv("PARITY_MAP"))
        out << "map " << parityMap << "\n";
    else
        out << "map " << BWAPI::Broodwar->mapFileName() << "\n";
    out << "race " << race.getID() << "\n";

    // The grids of the fixture answers: the used and reserved tiles after
    // the blocks and at each stage before, then placement.
    gridLine(out, "used", usedGrid());
    gridLine(out, "reserved", reservedGrid());
    for (size_t stage = 0; stage < stages.size(); ++stage)
    {
        const auto grids = stageGrids(stages[stage]);
        gridLine(out, "used at stage " + std::to_string(stage), grids.first);
        gridLine(out, "reserved at stage " + std::to_string(stage), grids.second);
    }
    for (const BWAPI::UnitType type : placeTypes)
    {
        std::vector<long long> values;
        values.reserve(static_cast<size_t>(gridW) * gridH);
        for (int y = 0; y < gridH; ++y)
        for (int x = 0; x < gridW; ++x)
            values.push_back(placeableLikePort(type, BWAPI::TilePosition(x, y)) ? 1 : 0);
        gridLine(out, "placeable " + std::to_string(type.getID()), values);
    }

    // The walkability the searches run on, race independent: the two unit
    // types of the searches, as a side file for bot-vs-bot comparison (the
    // race dump keeps to what the fixture answers have).
    {
        std::ofstream walk("bwapi-data/walk.txt", std::ios::binary);
        const BWAPI::UnitType walkTypes[] = {
            BWAPI::UnitTypes::Zerg_Zergling, BWAPI::UnitTypes::Protoss_Dragoon,
        };
        for (const BWAPI::UnitType type : walkTypes)
        {
            std::vector<long long> values;
            values.reserve(static_cast<size_t>(gridW) * gridH);
            for (int y = 0; y < gridH; ++y)
            {
                std::string row;
                for (int x = 0; x < gridW; ++x)
                {
                    const bool walkableCell = Map::isWalkable(BWAPI::TilePosition(x, y), type);
                    values.push_back(walkableCell ? 1 : 0);
                    row.push_back(walkableCell ? '1' : '0');
                }
                walk << "row " << type.getID() << " " << y << " " << row << "\n";
            }
            gridLine(walk, "walkable " + std::to_string(type.getID()), values);
        }
    }

    const Station * mainStation = Stations::getStartingMain();
    const Station * naturalStation = Stations::getStartingNatural();
    out << "starting_main "
        << (mainStation ? tile(mainStation->getBase()->Location()) : std::string("-")) << "\n";
    out << "starting_natural "
        << (naturalStation ? tile(naturalStation->getBase()->Location()) : std::string("-")) << "\n";

    const auto & stations = Stations::getStations();
    out << "stations " << stations.size() << "\n";
    for (const auto & station : stations)
    {
        out << tile(station.getBase()->Location())
            << (station.isMain() ? " main" : "")
            << (station.isNatural() ? " natural" : "")
            << " choke "
            << (station.getChokepoint() ? std::to_string(station.getChokepoint()->Index()) : std::string("-"))
            << " centroid " << station.getResourceCentroid().x << "," << station.getResourceCentroid().y
            << " small " << slot(station.getSmallPosition())
            << " medium " << slot(station.getMediumPosition())
            << " angle " << angle(station.getDefenseAngle())
            << " defenses " << tiles(station.getDefenses())
            << " angle_bits " << angleBits(station.getDefenseAngle())
            << "\n";
    }

    // The choke log in the format of testbot's testbot-chokes.log: choke
    // geometry compared live against the port
    {
        std::ofstream chokes("bwapi-data/bwembot-chokes.log", std::ios::binary);
        std::set<int> seen;
        for (const auto & area : BWEM::Map::Instance().Areas())
            for (const auto choke : area.ChokePoints())
            {
                if (!seen.insert(choke->Index()).second) continue;
                std::string alt;
                for (const auto w : choke->Geometry())
                {
                    if (!alt.empty()) alt += ",";
                    alt += std::to_string(BWEM::Map::Instance().GetMiniTile(w, BWEM::utils::check_t::no_check).Altitude());
                }
                chokes << "choke #" << choke->Index()
                       << " areas " << choke->GetAreas().first << "," << choke->GetAreas().second
                       << " ends " << choke->Pos(choke->end1).x << "," << choke->Pos(choke->end1).y
                       << " " << choke->Pos(choke->end2).x << "," << choke->Pos(choke->end2).y
                       << " center " << choke->Center().x << "," << choke->Center().y
                       << " geom " << choke->Geometry().size()
                       << " alt " << alt << "\n";
            }
    }

    auto & blocks = Blocks::getBlocks();    out << "blocks " << blocks.size() << "\n";
    for (auto & block : blocks)
    {
        out << tile(block.getTilePosition())
            << " size " << block.width() << " " << block.height()
            << " center " << block.getCenter().x << "," << block.getCenter().y
            << (block.isProxy() ? " proxy" : "")
            << (block.isDefensive() ? " defensive" : "")
            << " small " << tiles(block.getSmallTiles())
            << " | medium " << tiles(block.getMediumTiles())
            << " | large " << tiles(block.getLargeTiles())
            << " | wide " << tiles(block.getWideTiles())
            << "\n";
    }

    auto & walls = Walls::getWalls();
    std::vector<Wall *> wallList;
    for (auto & [choke, wall] : walls)
        wallList.push_back(&wall);
    std::sort(wallList.begin(), wallList.end(), [](const Wall * a, const Wall * b) {
        return a->getChokePoint()->Index() < b->getChokePoint()->Index();
    });
    out << "walls " << wallList.size() << "\n";
    // getDefenseAngle is not const in v1.17
    for (auto * wall : wallList)
    {
        std::string defenseRows;
        for (const auto & [row, rowTiles] : wall->getAllDefenses())
        {
            if (rowTiles.empty()) continue;
            if (!defenseRows.empty()) defenseRows += " / ";
            defenseRows += std::to_string(row) + ": " + tiles(rowTiles);
        }
        out << "angle " << angle(wall->getDefenseAngle())
            << " small " << tiles(wall->getSmallTiles())
            << " | medium " << tiles(wall->getMediumTiles())
            << " | large " << tiles(wall->getLargeTiles())
            << " | openings " << tiles(wall->getOpenings())
            << " | defenses " << defenseRows
            << " | choke " << wall->getChokePoint()->Index()
            << " area " << wall->getArea()->Id()
            << " angle_bits " << angleBits(wall->getDefenseAngle())
            << "\n";
    }

    // The searches of the fixture answers: JPS over the units, between the
    // locations of the first eight bases, a small and a large unit.
    std::vector<BWAPI::TilePosition> pathTiles;
    for (const auto & area : BWEM::Map::Instance().Areas())
    for (const auto & base : area.Bases())
    {
        if (pathTiles.size() == 8) break;
        pathTiles.push_back(base.Location());
    }
    const BWAPI::UnitType pathTypes[] = {
        BWAPI::UnitTypes::Zerg_Zergling, BWAPI::UnitTypes::Protoss_Dragoon,
    };
    Pathfinding::clearCacheFully();
    std::map<std::tuple<int, int, size_t>, std::vector<long long>> searches;
    for (const BWAPI::UnitType type : pathTypes)
        for (size_t i = 0; i < pathTiles.size(); ++i)
            for (const auto & target : pathTiles)
            {
                Path path(pathTiles[i], target, type, true, false);
                path.generateJPS([&](const BWAPI::TilePosition & t) {
                    return path.unitWalkable(t);
                });
                auto & row = searches[{type.getID(), 3, i}];
                row.push_back(path.isReachable() ? 1 : 0);
                const double distance = path.getDistance();
                unsigned long long bits;
                std::memcpy(&bits, &distance, sizeof bits);
                row.push_back(static_cast<long long>(bits));
                row.push_back(static_cast<long long>(path.getTiles().size()));
                for (const auto & t : path.getTiles())
                {
                    row.push_back(t.x);
                    row.push_back(t.y);
                }
            }
    out << "searches\n";
    for (const auto & [key, values] : searches)
        out << std::get<0>(key) << " mode " << std::get<1>(key)
            << " from " << tile(pathTiles[std::get<2>(key)])
            << ": " << answerHash(values) << "\n";
}

// ---------------------------------------------------------------------------
// The overlay PNGs, one pixel per walk tile, in the protocol of the testbot
// render: the images must agree pixel by pixel, a validation of the BWEM
// port. The drawing code comes from Microwave's MapTools::renderMapOverlay;
// the natural and the third use the testbot algorithm ( Microwave picked
// them through InformationManager, which is what once made Benzene differ
// in 104 pixels of the base boxes ).
// PARITY_OVERLAYS switches the whole section off: the Linux cross build
// has no gdiplus and does not need the PNGs.
// ---------------------------------------------------------------------------
#if defined(PARITY_OVERLAYS)
namespace
{
    using OverlayCanvas = Gdiplus::Bitmap;

    void overlaySet(OverlayCanvas & canvas, int x, int y, Gdiplus::Color color)
    {
        if (x >= 0 && x < (int)canvas.GetWidth() && y >= 0 && y < (int)canvas.GetHeight())
            canvas.SetPixel(x, y, color.GetValue());
    }

    void overlayLine(OverlayCanvas & canvas, BWAPI::WalkPosition from, BWAPI::WalkPosition to, Gdiplus::Color color)
    {
        int dx = to.x - from.x, dy = to.y - from.y;
        int steps = std::max(std::abs(dx), std::abs(dy));
        for (int step = 0; step <= steps; ++step)
            overlaySet(canvas, from.x + dx * step / std::max(steps, 1), from.y + dy * step / std::max(steps, 1), color);
    }

    void overlayCircle(OverlayCanvas & canvas, BWAPI::WalkPosition center, int radius, Gdiplus::Color color, bool filled)
    {
        for (int dy = -radius - 1; dy <= radius + 1; ++dy)
            for (int dx = -radius - 1; dx <= radius + 1; ++dx)
            {
                int d2 = dx * dx + dy * dy;
                if (d2 <= radius * radius && (filled || d2 >= (radius - 1) * (radius - 1)))
                    overlaySet(canvas, center.x + dx, center.y + dy, color);
            }
    }

    void overlayBox(OverlayCanvas & canvas, int x, int y, int width, int height, Gdiplus::Color color)
    {
        for (int dx = 0; dx < width; ++dx)
        {
            overlaySet(canvas, x + dx, y, color);
            overlaySet(canvas, x + dx, y + height - 1, color);
        }
        for (int dy = 0; dy < height; ++dy)
        {
            overlaySet(canvas, x, y + dy, color);
            overlaySet(canvas, x + width - 1, y + dy, color);
        }
    }

    // A pastel color per area id: the multipliers are odd, so ids next to
    // each other stay distinct even after the grey mix.
    Gdiplus::Color overlayAreaColor(int id)
    {
        auto mix = [](int channel) { return (BYTE)(channel / 2 + 96); };
        return Gdiplus::Color(255, mix((id * 61) % 256), mix((id * 127) % 256), mix((id * 193) % 256));
    }

    // The natural and the third: the bases closest to home by ground,
    // excluding starting locations and each other. The same choice the
    // testbot render marks yellow and purple.
    struct Expansions
    {
        const BWEM::Base * natural = nullptr;
        const BWEM::Base * third = nullptr;
    };

    Expansions findExpansions(const BWEM::Map & map)
    {
        BWAPI::TilePosition home = BWAPI::Broodwar->self()->getStartLocation();
        BWAPI::Position from(home.x * 32 + 64, home.y * 32 + 48);
        std::vector<std::pair<int, const BWEM::Base *>> candidates;
        for (const auto & area : map.Areas())
            for (const auto & base : area.Bases())
            {
                if (base.Starting() || base.Location() == home) continue;
                int length = -1;
                map.GetPath(from, base.Center(), &length);
                if (length >= 0) candidates.emplace_back(length, &base);
            }
        std::stable_sort(candidates.begin(), candidates.end(),
                         [](const auto & a, const auto & b) { return a.first < b.first; });
        Expansions result;
        if (!candidates.empty()) result.natural = candidates.front().second;
        for (const auto & candidate : candidates)
            if (!result.natural || candidate.second->Location() != result.natural->Location())
            {
                result.third = candidate.second;
                break;
            }
        return result;
    }

    // The ground path between every pair of bases: a polyline through the
    // centers of the choke points on the route.
    void overlayBasePaths(OverlayCanvas & canvas, const BWEM::Map & map)
    {
        std::vector<const BWEM::Base *> bases;
        for (const auto & area : map.Areas())
            for (const auto & base : area.Bases())
                bases.push_back(&base);
        for (size_t i = 0; i < bases.size(); ++i)
            for (size_t j = i + 1; j < bases.size(); ++j)
            {
                BWAPI::Position from = bases[i]->Center(), to = bases[j]->Center();
                int length = -1;
                const BWEM::CPPath & path = map.GetPath(from, to, &length);
                if (length < 0) continue; // no ground route (islands)
                BWAPI::WalkPosition previous(from.x / 8, from.y / 8);
                for (const auto choke : path)
                {
                    overlayLine(canvas, previous, choke->Center(), Gdiplus::Color(255, 255, 0, 255));
                    previous = choke->Center();
                }
                overlayLine(canvas, previous, BWAPI::WalkPosition(to.x / 8, to.y / 8), Gdiplus::Color(255, 255, 0, 255));
            }
    }

    int GetPngEncoderClsid(CLSID * clsid)
    {
        int result = -1;
        UINT count = 0, size = 0;
        Gdiplus::GetImageEncodersSize(&count, &size);
        if (size == 0) return -1;
        auto encoders = (Gdiplus::ImageCodecInfo *)malloc(size);
        if (!encoders) return -1;
        Gdiplus::GetImageEncoders(count, size, encoders);
        for (UINT i = 0; i < count; ++i)
            if (wcscmp(encoders[i].MimeType, L"image/png") == 0) { *clsid = encoders[i].Clsid; result = i; }
        free(encoders);
        return result;
    }
}

void DumpModule::renderOverlays() const
{
    Gdiplus::GdiplusStartupInput gdiplusStart;
    ULONG_PTR gdiplusToken;
    if (Gdiplus::GdiplusStartup(&gdiplusToken, &gdiplusStart, nullptr) != Gdiplus::Ok) return;
    // The canvas lives in its own block: every GDI+ object must die before
    // GdiplusShutdown below, or the process crashes on exit.
    {
        const BWEM::Map & map = BWEM::Map::Instance();
        int width = BWAPI::Broodwar->mapWidth() * 4, height = BWAPI::Broodwar->mapHeight() * 4;
        CLSID pngClsid;
        if (GetPngEncoderClsid(&pngClsid) < 0) return;

        const Expansions expansions = findExpansions(map);
        OverlayCanvas canvas(width, height, PixelFormat32bppARGB);

        // The terrain: sea and lakes blue, the ground grey by its height level.
        for (int y = 0; y < height; ++y)
            for (int x = 0; x < width; ++x)
            {
                BWAPI::WalkPosition w(x, y);
                const BWEM::MiniTile & mini = map.GetMiniTile(w, BWEM::utils::check_t::no_check);
                Gdiplus::Color color(255, 25, 25, 25);
                if (mini.Sea()) color = Gdiplus::Color(255, 30, 50, 110);
                else if (mini.Lake()) color = Gdiplus::Color(255, 60, 90, 150);
                else if (mini.Walkable())
                {
                    // BWEM's tile height is the BWAPI one halved: 0, 1, 2.
                    int level = map.GetTile(BWAPI::TilePosition(w), BWEM::utils::check_t::no_check).GroundHeight();
                    BYTE grey = (BYTE)(90 + level * 40);
                    color = Gdiplus::Color(255, grey, grey, grey);
                }
                canvas.SetPixel(x, y, color.GetValue());
            }

        std::set<const BWEM::ChokePoint *> chokesDrawn;
        for (const auto & area : map.Areas())
        {
            for (const auto choke : area.ChokePoints())
            {
                if (!chokesDrawn.insert(choke).second) continue;
                overlayLine(canvas, choke->Pos(choke->end1), choke->Pos(choke->end2), Gdiplus::Color(255, 255, 140, 0));
                if (choke->Blocked()) overlayCircle(canvas, choke->Center(), 1, Gdiplus::Color(255, 255, 0, 0), false);
                if (choke->BlockingNeutral() && choke->BlockingNeutral()->Type().isMineralField())
                    overlayCircle(canvas, choke->Center(), 1, Gdiplus::Color(255, 0, 200, 200), true);
            }
            for (const auto & base : area.Bases())
            {
                Gdiplus::Color color(255, 0, 60, 255);
                if (&base == expansions.natural) color = Gdiplus::Color(255, 255, 255, 0);
                else if (&base == expansions.third) color = Gdiplus::Color(255, 160, 0, 255);
                overlayBox(canvas, base.Location().x * 4, base.Location().y * 4, 16, 12, color);
                for (const auto mineral : base.Minerals())
                    overlaySet(canvas, mineral->Pos().x / 8, mineral->Pos().y / 8, Gdiplus::Color(255, 0, 255, 255));
                for (const auto geyser : base.Geysers())
                    overlayBox(canvas, geyser->TopLeft().x * 4, geyser->TopLeft().y * 4,
                        geyser->Size().x * 4, geyser->Size().y * 4, Gdiplus::Color(255, 255, 140, 0));
            }
        }

        canvas.Save(L"bwapi-data/map-overlay.png", &pngClsid, nullptr);

        // The area map: every walkable mini tile colored by its area id, plus
        // the base paths.
        OverlayCanvas areaCanvas(width, height, PixelFormat32bppARGB);
        for (int y = 0; y < height; ++y)
            for (int x = 0; x < width; ++x)
            {
                BWAPI::WalkPosition w(x, y);
                const BWEM::MiniTile & mini = map.GetMiniTile(w, BWEM::utils::check_t::no_check);
                Gdiplus::Color color(255, 25, 25, 25);
                if (mini.Sea()) color = Gdiplus::Color(255, 30, 50, 110);
                else if (mini.Lake()) color = Gdiplus::Color(255, 60, 90, 150);
                else if (mini.AreaId() > 0) color = overlayAreaColor(mini.AreaId());
                areaCanvas.SetPixel(x, y, color.GetValue());
            }
        overlayBasePaths(areaCanvas, map);
        areaCanvas.Save(L"bwapi-data/map-overlay-area.png", &pngClsid, nullptr);
    }
    Gdiplus::GdiplusShutdown(gdiplusToken);
}
#endif
