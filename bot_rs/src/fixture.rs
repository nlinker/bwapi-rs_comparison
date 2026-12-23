//! The input fixture of the port tests: what BWAPI reports of the map at the
//! start of a game, for the race played, in the format of
//! `crates/sdk/tests/fixture/mod.rs`. A run of each race merges into one
//! `input.txt` per map.

use std::fmt::Write as _;

use bwapi::Context;

/// Writes `fixture.txt` into the bot's bwapi-data folder.
pub fn dump(cx: Context<'_, '_>) {
    let game = cx.game();
    let me = game.self_player().expect("the bot plays a match, not a replay");
    let (width, height) = (game.map_width(), game.map_height());

    let mut out = String::new();
    // The group-qualified name of the map the harness runs (PARITY_MAP), or
    // what the game reports: the tests of BWEM-community look their maps up
    // by the qualified name.
    let map_file = std::env::var("PARITY_MAP")
        .unwrap_or_else(|_| String::from_utf8_lossy(&game.map_file_name().into_bytes()).into_owned());
    writeln!(out, "fixture 1").unwrap();
    writeln!(out, "map {map_file}").unwrap();
    let hash = game.map_hash().into_bytes();
    writeln!(out, "hash {}", String::from_utf8_lossy(&hash)).unwrap();
    writeln!(out, "size {width} {height}").unwrap();
    let starts: Vec<String> = game
        .start_locations()
        .iter()
        .map(|t| format!("{},{}", t.x, t.y))
        .collect();
    writeln!(out, "start_locations {}", starts.join(" ")).unwrap();

    write_grid(&mut out, "walkable", width * 4, height * 4, &mut |w, h| {
        i32::from(game.is_walkable(bwapi::WalkPosition::new(w, h)))
    });
    write_grid(&mut out, "buildable", width, height, &mut |x, y| {
        i32::from(game.is_buildable(bwapi::TilePosition::new(x, y)))
    });
    write_grid(&mut out, "ground_height", width, height, &mut |x, y| {
        game.ground_height(bwapi::TilePosition::new(x, y))
    });

    let enemy = game
        .enemies()
        .iter(cx)
        .next()
        .map_or_else(|| "-".to_owned(), |enemy| enemy.race().id().to_string());
    let at = me.start_location();
    writeln!(out, "start {} {},{} enemy {enemy}", me.race().id(), at.x, at.y).unwrap();

    // The game serves the neutrals from an unordered_set: their order and
    // their unit ids vary between runs, while the answers of the tests
    // depend on both. A canonical order by position with ids renumbered
    // from 1 makes the fixture reproducible.
    let mut neutrals: Vec<_> = game.static_neutral_units().iter(cx).collect();
    neutrals.sort_by_key(|unit| {
        let tile = unit.initial_tile_position();
        (tile.y, tile.x, unit.id())
    });
    writeln!(out, "neutrals {}", neutrals.len()).unwrap();
    for (i, unit) in neutrals.iter().enumerate() {
        let tile = unit.initial_tile_position();
        let position = unit.initial_position();
        // Only resource units carry a meaningful count; the network game
        // creation leaves the field as uninitialized heap for the rest,
        // so canonicalize it to zero the way a single player match has it.
        let type_ = unit.initial_type();
        let resources =
            i32::from(type_.is_mineral_field() || type_.id() == bwapi::UnitType::RESOURCE_VESPENE_GEYSER.id())
                * unit.initial_resources();
        writeln!(
            out,
            "{} {} {} {},{} {},{} {}",
            i + 1,
            unit.unit_type().id(),
            type_.id(),
            tile.x,
            tile.y,
            position.x,
            position.y,
            resources
        )
        .unwrap();
    }
    write_grid(&mut out, "creep", width, height, &mut |x, y| {
        i32::from(game.has_creep(bwapi::TilePosition::new(x, y)))
    });
    let depot = me.race().resource_depot().id();
    write_grid(
        &mut out,
        &format!("can_build_here {depot}"),
        width,
        height,
        &mut |x, y| i32::from(game.can_build_here(bwapi::TilePosition::new(x, y), me.race().resource_depot())),
    );

    std::fs::write(crate::paths::data_path("fixture.txt"), out).expect("write fixture.txt");
}

/// A grid as runs of values, `v` or `v*n`, whole repeated rows as `kx `.
fn write_grid(out: &mut String, name: &str, width: i32, height: i32, value: &mut dyn FnMut(i32, i32) -> i32) {
    writeln!(out, "{name} {width} {height}").unwrap();
    let mut row_strings: Vec<String> = Vec::new();
    for y in 0..height {
        let mut runs: Vec<String> = Vec::new();
        let mut x = 0;
        while x < width {
            let v = value(x, y);
            let mut n = 1;
            while x + n < width && value(x + n, y) == v {
                n += 1;
            }
            runs.push(if n == 1 { v.to_string() } else { format!("{v}*{n}") });
            x += n;
        }
        row_strings.push(runs.join(" "));
    }
    let mut y = 0;
    while y < height {
        let k = {
            let row = &row_strings[y as usize];
            let mut k = 1;
            while y + k < height && row_strings[(y + k) as usize] == *row {
                k += 1;
            }
            k
        };
        if k == 1 {
            writeln!(out, "{}", row_strings[y as usize]).unwrap();
        } else {
            writeln!(out, "{k}x {}", row_strings[y as usize]).unwrap();
        }
        y += k;
    }
}
