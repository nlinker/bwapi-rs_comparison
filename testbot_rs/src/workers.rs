//! Mineral gathering and basic Zerg worker/supply production.

use bwapi::{Context, Unit, UnitType};

use crate::TestBot;

const MINERAL_DEPOT_RADIUS: i32 = 10 * 32;

pub fn update<'game>(cx: Context<'_, 'game>, bot: &TestBot<'game>) {
    let game = cx.game();
    let me = game.self_player().expect("the bot plays a match, not a replay");
    let mut minerals = me.minerals();
    let mut free_supply = me.supply_total() - me.supply_used();

    let overlord_pending = bot.own_units.iter(cx).any(|unit| {
        unit.exists()
            && ((unit.unit_type() == UnitType::ZERG_OVERLORD && !unit.is_completed())
                || (unit.unit_type() == UnitType::ZERG_EGG && unit.build_type() == UnitType::ZERG_OVERLORD))
    });
    let overlord_cost = UnitType::ZERG_OVERLORD.mineral_price();
    let supply_margin = UnitType::ZERG_OVERLORD.supply_provided() / 2;
    if free_supply <= supply_margin && !overlord_pending && minerals >= overlord_cost {
        if let Some(larva) = bot
            .own_units
            .iter(cx)
            .find(|unit| unit.exists() && unit.is_idle() && unit.unit_type() == UnitType::ZERG_LARVA)
        {
            if larva.morph(UnitType::ZERG_OVERLORD).is_ok() {
                minerals -= overlord_cost;
            }
        }
    }

    let drone_cost = UnitType::ZERG_DRONE.mineral_price();
    let drone_supply = UnitType::ZERG_DRONE.supply_required();
    for depot in bot.own_units.iter(cx).filter(|unit| {
        unit.exists() && unit.is_completed() && unit.unit_type().is_resource_depot() && !unit.is_training()
    }) {
        if minerals < drone_cost || free_supply < drone_supply {
            continue;
        }
        if depot.train(UnitType::ZERG_DRONE).is_ok() {
            minerals -= drone_cost;
            free_supply -= drone_supply;
        }
    }

    assign_idle_drones(cx, bot);
}

/// Newly created Drones are picked up here on the next frame and sent mining.
fn assign_idle_drones<'game>(cx: Context<'_, 'game>, bot: &TestBot<'game>) {
    let depots: Vec<_> = bot
        .own_units
        .iter(cx)
        .filter(|unit| unit.exists() && unit.is_completed() && unit.unit_type().is_resource_depot())
        .collect();
    let mut taken: Vec<Unit<'game>> = Vec::new();

    for drone in bot
        .own_units
        .iter(cx)
        .filter(|unit| unit.exists() && unit.is_idle() && unit.unit_type() == UnitType::ZERG_DRONE)
    {
        if drone.is_carrying_minerals() || drone.is_carrying_gas() {
            let _ = drone.return_cargo();
            continue;
        }

        let near_depot = |mineral: Unit<'game>| {
            mineral.exists()
                && depots
                    .iter()
                    .any(|depot| depot.distance_to_unit(mineral) < MINERAL_DEPOT_RADIUS)
        };
        let closest = bot
            .minerals
            .iter(cx)
            .filter(|&mineral| near_depot(mineral) && !taken.contains(&mineral))
            .min_by_key(|&mineral| drone.distance_to_unit(mineral))
            .or_else(|| {
                bot.minerals
                    .iter(cx)
                    .filter(|&mineral| near_depot(mineral))
                    .min_by_key(|&mineral| drone.distance_to_unit(mineral))
            });

        if let Some(mineral) = closest
            && drone.right_click_unit(mineral).is_ok()
        {
            taken.push(mineral);
        }
    }
}
