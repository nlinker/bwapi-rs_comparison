#include "DumpModule.h"

#include <FAP.hpp>

#include <BWAPI.h>

#include <cstdio>
#include <cstring>
#include <fstream>
#include <vector>

// Deterministic scenarios through the pristine upstream FAP: the same seed,
// the same units, and the survivors they leave. The port in bwapi-rs replays
// the scenarios from the "in" lines and must produce the same "fu" and "out"
// lines. Unit data is the type id.
void DumpModule::onStart()
{
    using namespace BWAPI;

    // Combat types of all three races: medic and suicide units, the
    // attacker-count types (bunker, carrier, reaver) and static defense.
    const std::vector<UnitType> pool = {
        UnitTypes::Terran_Marine, UnitTypes::Terran_Medic, UnitTypes::Terran_Firebat,
        UnitTypes::Terran_Vulture, UnitTypes::Terran_Vulture_Spider_Mine,
        UnitTypes::Terran_Siege_Tank_Tank_Mode, UnitTypes::Terran_Siege_Tank_Siege_Mode,
        UnitTypes::Terran_Goliath, UnitTypes::Terran_Wraith, UnitTypes::Terran_Battlecruiser,
        UnitTypes::Terran_Bunker, UnitTypes::Terran_Missile_Turret,
        UnitTypes::Protoss_Zealot, UnitTypes::Protoss_Dragoon, UnitTypes::Protoss_Dark_Templar,
        UnitTypes::Protoss_Archon, UnitTypes::Protoss_Reaver, UnitTypes::Protoss_Carrier,
        UnitTypes::Protoss_Scout, UnitTypes::Protoss_Corsair, UnitTypes::Protoss_Photon_Cannon,
        UnitTypes::Zerg_Zergling, UnitTypes::Zerg_Hydralisk, UnitTypes::Zerg_Lurker,
        UnitTypes::Zerg_Mutalisk, UnitTypes::Zerg_Scourge, UnitTypes::Zerg_Ultralisk,
        UnitTypes::Zerg_Infested_Terran, UnitTypes::Zerg_Sunken_Colony, UnitTypes::Zerg_Spore_Colony
    };

    const int cx = Broodwar->mapWidth() * 16;
    const int cy = Broodwar->mapHeight() * 16;
    const int lo = 32;
    const int hiX = Broodwar->mapWidth() * 32 - 33;
    const int hiY = Broodwar->mapHeight() * 32 - 33;

    std::ofstream out("bwapi-data/fap.txt", std::ios::binary);
    out << "answers fap upstream 1\n";
    out << "map " << Broodwar->mapFileName() << "\n";

    unsigned seed = 0;
    auto lcg = [&]() { seed = seed * 1103515245u + 12345u; return (seed >> 16) & 0x7fff; };
    static const int frameChoices[] = { 24, 96, 96, 400 };

    FAP::FastAPproximation<int> fap;

    for (int s = 0; s < 64; ++s)
    {
        seed = 1000u + s;
        const int n[2] = { int(1 + lcg() % 8), int(1 + lcg() % 8) };
        const int frames = frameChoices[lcg() % 4];
        const bool splash = lcg() % 2 != 0;

        out << "scenario " << s << " frames " << frames << (splash ? " splash" : "") << "\n";

        fap.clear();
        struct Input { int side; UnitType type; int x, y, hp, sh, cd, elev, atk; };
        std::vector<Input> inputs;

        for (int side = 0; side < 2; ++side)
        {
            for (int i = 0; i < n[side]; ++i)
            {
                Input in;
                in.side = side;
                in.type = pool[lcg() % pool.size()];
                int x = cx + (int)(lcg() % 2801) - 1400;
                int y = cy + (int)(lcg() % 2801) - 1400;
                if (x < lo) x = lo; if (x > hiX) x = hiX;
                if (y < lo) y = lo; if (y > hiY) y = hiY;
                in.x = x;
                in.y = y;
                in.hp = in.type.maxHitPoints() ? 1 + lcg() % in.type.maxHitPoints() : 1;
                in.sh = in.type.maxShields() ? lcg() % (in.type.maxShields() + 1) : 0;
                in.cd = (int)(lcg() % 32);
                in.elev = Broodwar->getGroundHeight(TilePosition(Position(x, y)));
                in.atk = in.type == UnitTypes::Terran_Bunker ? (int)(lcg() % 5)
                       : in.type == UnitTypes::Protoss_Carrier ? (int)(lcg() % 9)
                       : 0;
                inputs.push_back(in);

                out << "in " << side << " " << in.type.getID()
                    << " " << in.x << " " << in.y
                    << " " << in.hp << " " << in.sh
                    << " " << in.cd << " " << in.elev << " " << in.atk << "\n";

                auto unit = FAP::makeUnit<int>()
                    .setUnitType(in.type)
                    .setHealth(in.hp)
                    .setShields(in.sh)
                    .setFlying(in.type.isFlyer())
                    .setElevation(in.elev)
                    .setAttackerCount(in.atk)
                    .setAttackCooldownRemaining(in.cd)
                    .setArmorUpgrades(0)
                    .setAttackUpgrades(0)
                    .setShieldUpgrades(0)
                    .setSpeedUpgrade(false)
                    .setAttackSpeedUpgrade(false)
                    .setStimmed(false)
                    .setRangeUpgrade(false)
                    .setPosition(Position(in.x, in.y))
                    .setData(in.type.getID());

                if (side == 0)
                    fap.addIfCombatUnitPlayer1(std::move(unit));
                else
                    fap.addIfCombatUnitPlayer2(std::move(unit));
            }
        }

        // What FAP built out of the inputs, in the order they were added.
        auto state = fap.getState();
        for (int side = 0; side < 2; ++side)
        {
            for (const auto & fu : *(side == 0 ? state.first : state.second))
            {
                unsigned speedBits = 0;
                memcpy(&speedBits, &fu.speed, sizeof speedBits);
                unsigned speedSquaredBits = 0;
                memcpy(&speedSquaredBits, &fu.speedSquared, sizeof speedSquaredBits);
                out << "fu " << side
                    << " " << fu.unitType.getID()
                    << " " << fu.x << " " << fu.y
                    << " " << fu.health << " " << fu.maxHealth
                    << " " << fu.armor
                    << " " << fu.shields << " " << fu.maxShields << " " << fu.shieldArmor
                    << " " << speedBits << " " << speedSquaredBits
                    << " " << (fu.flying ? 1 : 0) << " " << fu.elevation
                    << " " << fu.groundDamage << " " << fu.groundCooldown
                    << " " << fu.groundMaxRangeSquared << " " << fu.groundMinRangeSquared << " " << fu.groundDamageType.getID()
                    << " " << fu.airDamage << " " << fu.airCooldown
                    << " " << fu.airMaxRangeSquared << " " << fu.airMinRangeSquared << " " << fu.airDamageType.getID()
                    << " " << fu.unitSize.getID()
                    << " " << (fu.isOrganic ? 1 : 0)
                    << " " << fu.numAttackers << " " << fu.attackCooldownRemaining
                    << " " << fu.data
                    << "\n";
            }
        }

        if (splash)
            fap.simulate<true>(frames);
        else
            fap.simulate<false>(frames);

        for (int side = 0; side < 2; ++side)
        {
            for (const auto & fu : *(side == 0 ? state.first : state.second))
                out << "out " << side << " " << fu.data
                    << " " << fu.x << " " << fu.y
                    << " " << fu.health << " " << fu.shields << "\n";
        }
    }
}
