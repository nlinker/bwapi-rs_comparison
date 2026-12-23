//! The BWEM map analysis and its overlay.

use std::{
    collections::{BTreeMap, HashSet},
    fs::File,
    io::BufWriter,
    path::Path,
};

use bwapi::{Color, Context, Position, Race, TextSize, TilePosition, UnitType, WalkPosition};
use bwapi_sdk::{
    adapter, bweb,
    bwem::{Base, BaseId, Map, NeutralKind, Node},
};

/// Analyzes the map once at the match start.
pub fn analyze(cx: Context<'_, '_>) -> Map {
    let input = bwapi_sdk::adapter::map_input(cx);
    let mut map = Map::initialize(&input).expect("the map analysis never fails on a real game");
    // Not part of `initialize`: BWEB's stations need the starting bases.
    map.find_bases_for_starting_locations();
    map
}

/// Renders the whole map with its overlay into `bwapi-data/map-overlay.png`,
/// one pixel per walk tile: the terrain as a minimap, the choke lines, the
/// bases. A validation artifact - the same render runs in Microwave, the
/// images must agree pixel by pixel.
pub fn render_png(map: &Map, expansions: &Expansions) {
    let (width, height) = (map.size().x * 4, map.size().y * 4);
    let mut canvas = Canvas::new(width, height);

    // The terrain: sea and lakes blue, the ground grey by its height level.
    for y in 0..height {
        for x in 0..width {
            let walk = WalkPosition::new(x, y);
            let pixel = match map.mini_tile(walk) {
                Some(mini) if mini.is_sea() => [30, 50, 110, 255],
                Some(mini) if mini.is_lake() => [60, 90, 150, 255],
                Some(mini) if mini.is_walkable() => {
                    let height_level = map.tile(walk.into()).map_or(0, |tile| tile.ground_height()).clamp(0, 4);
                    let grey = 90 + height_level as u8 * 40;
                    [grey, grey, grey, 255]
                }
                _ => [25, 25, 25, 255],
            };
            canvas.set(x, y, pixel);
        }
    }

    let mut drawn: HashSet<u32> = HashSet::new();
    for area in map.areas() {
        for choke in area.choke_points() {
            if !drawn.insert(choke.id().index()) {
                continue;
            }
            let end1 = choke.node(Node::End1);
            let end2 = choke.node(Node::End2);
            canvas.line(end1, end2, [255, 140, 0, 255]);
            let center = choke.center();
            if choke.is_blocked() {
                canvas.circle(center, 1, [255, 0, 0, 255], false);
            }
            if choke
                .blocking_neutral()
                .is_some_and(|neutral| neutral.kind() == NeutralKind::Mineral)
            {
                canvas.circle(center, 1, [0, 200, 200, 255], true);
            }
        }
        for base in area.bases() {
            let spot = base.location();
            let color = if expansions.natural == Some(base.id()) {
                [255, 255, 0, 255]
            } else if expansions.third == Some(base.id()) {
                [160, 0, 255, 255]
            } else {
                [0, 60, 255, 255]
            };
            canvas.box_outline(spot.x * 4, spot.y * 4, 16, 12, color);
            for mineral in base.minerals() {
                let position = mineral.position();
                canvas.set(position.x / 8, position.y / 8, [0, 255, 255, 255]);
            }
            for geyser in base.geysers() {
                let top_left = geyser.top_left();
                let size = geyser.size();
                canvas.box_outline(
                    top_left.x * 4,
                    top_left.y * 4,
                    size.x * 4,
                    size.y * 4,
                    [255, 140, 0, 255],
                );
            }
        }
    }

    canvas.write_png(&crate::paths::data_path("map-overlay.png"));
}

/// Renders the areas into `bwapi-data/map-overlay-area.png`: every walkable
/// mini tile colored by its area id. A validation artifact like
/// `map-overlay.png`.
pub fn render_area_png(map: &Map) {
    let (width, height) = (map.size().x * 4, map.size().y * 4);
    let mut canvas = Canvas::new(width, height);

    for y in 0..height {
        for x in 0..width {
            let walk = WalkPosition::new(x, y);
            let pixel = match map.mini_tile(walk) {
                Some(mini) if mini.is_sea() => [30, 50, 110, 255],
                Some(mini) if mini.is_lake() => [60, 90, 150, 255],
                Some(mini) => match mini.area_id() {
                    id if id > 0 => area_color(id),
                    _ => [25, 25, 25, 255],
                },
                None => [25, 25, 25, 255],
            };
            canvas.set(x, y, pixel);
        }
    }

    draw_base_paths(map, &mut canvas);

    canvas.write_png(&crate::paths::data_path("map-overlay-area.png"));
}

/// The ground path between every pair of bases: a polyline through the
/// centers of the choke points on the route.
fn draw_base_paths(map: &Map, canvas: &mut Canvas) {
    let bases: Vec<Position> = map
        .areas()
        .flat_map(|area| area.bases())
        .map(|base| base.center())
        .collect();
    for (index, &from) in bases.iter().enumerate() {
        for &to in &bases[index + 1..] {
            if let Some(path) = map.choke_point_path(from, to) {
                let mut previous = to_walk(from);
                for choke in path.iter() {
                    canvas.line(previous, choke.center(), [255, 0, 255, 255]);
                    previous = choke.center();
                }
                canvas.line(previous, to_walk(to), [255, 0, 255, 255]);
            }
        }
    }
}

/// A pastel color per area id: the multipliers are odd, so ids next to each
/// other stay distinct even after the grey mix.
fn area_color(id: i16) -> [u8; 4] {
    let id = id as u32;
    let mix = |channel: u32| (channel / 2 + 96) as u8;
    [mix((id * 61) % 256), mix((id * 127) % 256), mix((id * 193) % 256), 255]
}

/// The walk tile a pixel position falls into.
fn to_walk(position: Position) -> WalkPosition {
    WalkPosition::new(position.x / 8, position.y / 8)
}

/// A tiny RGBA image with the primitives the overlay needs.
struct Canvas {
    width: i32,
    height: i32,
    pixels: Vec<[u8; 4]>,
}

impl Canvas {
    fn new(width: i32, height: i32) -> Self {
        Canvas { width, height, pixels: vec![[0, 0, 0, 255]; (width * height) as usize] }
    }

    fn set(&mut self, x: i32, y: i32, pixel: [u8; 4]) {
        if (0..self.width).contains(&x) && (0..self.height).contains(&y) {
            self.pixels[(y * self.width + x) as usize] = pixel;
        }
    }

    /// A straight line between two walk positions, Bresenham.
    fn line(&mut self, from: WalkPosition, to: WalkPosition, pixel: [u8; 4]) {
        let (x0, y0, x1, y1) = (from.x, from.y, to.x, to.y);
        let (dx, dy) = (x1 - x0, y1 - y0);
        let steps = dx.abs().max(dy.abs());
        for step in 0..=steps {
            let x = x0 + dx * step / steps.max(1);
            let y = y0 + dy * step / steps.max(1);
            self.set(x, y, pixel);
        }
    }

    /// A circle around a walk position, filled or an outline.
    fn circle(&mut self, center: WalkPosition, radius: i32, pixel: [u8; 4], filled: bool) {
        let r2 = radius * radius;
        for dy in -radius - 1..=radius + 1 {
            for dx in -radius - 1..=radius + 1 {
                let d2 = dx * dx + dy * dy;
                if d2 <= r2 && (filled || d2 >= (radius - 1) * (radius - 1)) {
                    self.set(center.x + dx, center.y + dy, pixel);
                }
            }
        }
    }

    /// A one pixel outline of a rectangle.
    fn box_outline(&mut self, x: i32, y: i32, width: i32, height: i32, pixel: [u8; 4]) {
        for dx in 0..width {
            self.set(x + dx, y, pixel);
            self.set(x + dx, y + height - 1, pixel);
        }
        for dy in 0..height {
            self.set(x, y + dy, pixel);
            self.set(x + width - 1, y + dy, pixel);
        }
    }

    fn write_png(&self, path: &Path) {
        let Ok(file) = File::create(path) else {
            return;
        };
        let mut writer = png::Encoder::new(BufWriter::new(file), self.width as u32, self.height as u32);
        writer.set_color(png::ColorType::Rgba);
        writer.set_depth(png::BitDepth::Eight);
        let Ok(mut writer) = writer.write_header() else {
            return;
        };
        let raw: Vec<u8> = self.pixels.iter().flat_map(|p| p.iter().copied()).collect();
        let _ = writer.write_image_data(&raw);
    }
}

/// Dumps the BWEB stations, walls and blocks into
/// `bwapi-data/bweb.<race>.txt`, in the format of the bwapi-rs fixtures.
/// Microwave writes the same dump in C++: the two must agree line by line.
/// The wall is the preset of `WallSpec::natural`, the blocks are found after
/// it, exactly as the Microwave dump does.
/// Bits of the angle round-tripped through the printed 9 digits: the text
/// matches the C++ side, and the last libm bit must not reach the fixtures.
fn angle_bits(value: f64) -> u64 {
    format!("{value:.9}").parse::<f64>().unwrap().to_bits()
}

pub fn dump_bweb(cx: Context<'_, '_>, map: &Map) {
    let game = cx.game();
    let me = game.self_player().expect("the bot plays a match, not a replay");
    let race = me.race();
    let race_name = match race {
        Race::TERRAN => "terran",
        Race::PROTOSS => "protoss",
        _ => "zerg",
    };

    let input = adapter::map_input(cx);
    let mut layout = bweb::Layout::new(map, &input);
    let after_start = layout.clone();
    let stations = bweb::Stations::analyze(map, &mut layout, me.start_location(), race);
    let after_stations = layout.clone();
    let enemy = game.enemy().map_or(Race::NONE, |enemy| enemy.race());
    let mut walls = bweb::Walls::new(map);
    if let Ok(spec) = bweb::WallSpec::natural(race, enemy, map, &stations) {
        let state = adapter::start_state(cx);
        let _ = walls.build(map, &mut layout, &stations, &state, &spec);
    }
    let after_wall = layout.clone();
    let state = adapter::start_state(cx);
    let blocks = bweb::Blocks::find(map, &mut layout, &stations, race, &state);
    let snapshots = [&after_start, &after_stations, &after_wall, &layout];

    let tile = |t: TilePosition| format!("{},{}", t.x, t.y);
    fn tiles(list: impl IntoIterator<Item = TilePosition>) -> String {
        let mut sorted: Vec<TilePosition> = list.into_iter().collect();
        sorted.sort();
        sorted.dedup();
        sorted
            .iter()
            .map(|t| format!("{},{}", t.x, t.y))
            .collect::<Vec<_>>()
            .join(" ")
    }
    // The C++ dump's slot() checks TilePosition::isValid: a ComSat slot
    // can stick out past the map edge on small maps (Volcanis) and must
    // print as absent
    let map_size = map.size();
    let slot = |t: Option<TilePosition>| match t {
        Some(t)
            if t.x >= 0 && t.y >= 0 && t.x < map_size.x && t.y < map_size.y =>
        {
            tile(t)
        }
        _ => "-".to_owned(),
    };
    let location =
        |station: Option<&bweb::Station>| station.map_or("-".to_owned(), |s| tile(map.base(s.base()).location()));

    let mut text = String::new();
    text.push_str("answers bweb 1\n");
    let map_name = std::env::var("PARITY_MAP").unwrap_or_else(|_| {
        let map_file = game.map_file_name().into_bytes();
        String::from_utf8_lossy(&map_file).into_owned()
    });
    text.push_str(&format!("map {map_name}\n"));
    text.push_str(&format!("race {}\n", race.id()));

    // The grids of the fixture answers: the used and reserved tiles after
    // the blocks and at each stage before, then placement.
    let grid_line = |text: &mut String, name: &str, set: &dyn Fn(TilePosition) -> i64| {
        let values: Vec<i64> = (0..map_size.y)
            .flat_map(|y| (0..map_size.x).map(move |x| TilePosition::new(x, y)))
            .map(set)
            .collect();
        let count = values.iter().filter(|&&v| v != 0).count();
        text.push_str(&format!(
            "{name} {count} {}\n",
            answer_hash(values.into_iter())
        ));
    };
    let used_line = |text: &mut String, name: &str, snapshot: &bweb::Layout| {
        grid_line(text, name, &|t| {
            i64::from(snapshot.used_by(t, 1, 1).map_or(-1, UnitType::id) + 1)
        });
    };
    let reserved_line = |text: &mut String, name: &str, snapshot: &bweb::Layout| {
        grid_line(text, name, &|t| i64::from(snapshot.is_reserved(t, 1, 1)));
    };
    used_line(&mut text, "used", snapshots[3]);
    reserved_line(&mut text, "reserved", snapshots[3]);
    for (stage, snapshot) in snapshots[..3].iter().enumerate() {
        used_line(&mut text, &format!("used at stage {stage}"), snapshot);
        reserved_line(&mut text, &format!("reserved at stage {stage}"), snapshot);
    }
    for ty in PLACE_TYPES {
        grid_line(&mut text, &format!("placeable {}", ty.id()), &|t| {
            i64::from(layout.can_place(map, ty, t))
        });
    }

    text.push_str(&format!("starting_main {}\n", location(stations.own_main())));
    text.push_str(&format!("starting_natural {}\n", location(stations.own_natural())));

    let station_list: Vec<&bweb::Station> = stations.iter().collect();
    text.push_str(&format!("stations {}\n", station_list.len()));
    for station in station_list {
        let base = map.base(station.base());
        let centroid = station.resource_centroid();
        text.push_str(&format!(
            "{}{}{} choke {} centroid {},{} small {} medium {} \
             angle {:.9} defenses {} angle_bits {:016x}\n",
            tile(base.location()),
            if station.is_main() { " main" } else { "" },
            if station.is_natural() { " natural" } else { "" },
            station
                .choke_point()
                .map_or("-".to_owned(), |cp| cp.index().to_string()),
            centroid.x,
            centroid.y,
            slot(station.small_slot()),
            slot(station.medium_slot()),
            station.defense_angle(),
            tiles(station.defenses().iter().copied()),
            angle_bits(station.defense_angle()),
        ));
    }

    let block_list: Vec<&bweb::Block> = blocks.iter().collect();
    text.push_str(&format!("blocks {}\n", block_list.len()));
    for block in block_list {
        let center = block.center();
        text.push_str(&format!(
            "{} size {} {} center {},{}{}{} small {} | medium {} | large {} | wide {}\n",
            tile(block.tile()),
            block.width(),
            block.height(),
            center.x,
            center.y,
            if block.is_proxy() { " proxy" } else { "" },
            if block.is_defensive() { " defensive" } else { "" },
            tiles(block.small_tiles().iter().copied()),
            tiles(block.medium_tiles().iter().copied()),
            tiles(block.large_tiles().iter().copied()),
            tiles(block.wide_tiles().iter().copied()),
        ));
    }

    let mut wall_list: Vec<&bweb::Wall> = walls.iter().collect();
    wall_list.sort_by_key(|wall| wall.choke_point().index());
    text.push_str(&format!("walls {}\n", wall_list.len()));
    for wall in wall_list {
        let defenses: Vec<String> = (0..=3)
            .filter(|row| !wall.defenses(*row).is_empty())
            .map(|row| format!("{row}: {}", tiles(wall.defenses(row).iter().copied())))
            .collect();
        text.push_str(&format!(
            "angle {:.9} small {} | medium {} | large {} | openings {} | defenses {} | \
             choke {} area {} angle_bits {:016x}\n",
            wall.defense_angle(),
            tiles(wall.small_tiles().iter().copied()),
            tiles(wall.medium_tiles().iter().copied()),
            tiles(wall.large_tiles().iter().copied()),
            tiles(wall.openings().iter().copied()),
            defenses.join(" / "),
            wall.choke_point().index(),
            wall.area().get(),
            angle_bits(wall.defense_angle()),
        ));
    }
    // The searches of the fixture answers: JPS over the units, between the
    // locations of the first eight bases, a small and a large unit.
    let path_tiles: Vec<TilePosition> = map
        .areas()
        .flat_map(|a| a.bases())
        .take(8)
        .map(|b| b.location())
        .collect();
    let mut pathfinding = bweb::Pathfinding::new(&layout);
    let mut searches: BTreeMap<(i32, i32, usize), Vec<i64>> = BTreeMap::new();
    for ty in [UnitType::ZERG_ZERGLING, UnitType::PROTOSS_DRAGOON] {
        for (i, &source) in path_tiles.iter().enumerate() {
            for &target in &path_tiles {
                let mut path = bweb::Path::new(source, target, ty);
                path.jps(&mut pathfinding, &layout, |p, t| {
                    p.is_unit_walkable(&layout, t)
                });
                let row = searches.entry((ty.id(), 3, i)).or_default();
                row.push(i64::from(path.is_reachable()));
                row.push(path.distance().to_bits() as i64);
                row.push(path.tiles().len() as i64);
                row.extend(
                    path.tiles()
                        .iter()
                        .flat_map(|&t| [i64::from(t.x), i64::from(t.y)]),
                );
            }
        }
    }
    text.push_str("searches\n");
    for ((ty, mode, i), values) in searches {
        text.push_str(&format!(
            "{ty} mode {mode} from {}: {}\n",
            tile(path_tiles[i]),
            answer_hash(values.into_iter())
        ));
    }
    // The walkability the searches run on, race independent: the two unit
    // types of the searches, as a side file for bot-vs-bot comparison (the
    // race dump keeps to what the fixture answers have).
    let mut walk = String::new();
    for ty in [UnitType::ZERG_ZERGLING, UnitType::PROTOSS_DRAGOON] {
        for y in 0..map_size.y {
            let row: String = (0..map_size.x)
                .map(|x| {
                    if layout.is_walkable(TilePosition::new(x, y), ty) {
                        '1'
                    } else {
                        '0'
                    }
                })
                .collect();
            walk.push_str(&format!("row {} {y} {row}\n", ty.id()));
        }
        grid_line(&mut walk, &format!("walkable {}", ty.id()), &|t| {
            i64::from(layout.is_walkable(t, ty))
        });
    }
    let _ = std::fs::write(crate::paths::data_path("walk.txt"), walk);

    let _ = std::fs::write(crate::paths::data_path(&format!("bweb.{race_name}.txt")), text);
}

/// The FNV-1a hash of the fixture answers, over the little-endian bytes of
/// the values.
fn answer_hash(values: impl IntoIterator<Item = i64>) -> String {
    let mut hash: u64 = 0xcbf2_9ce4_8422_2325;
    for value in values {
        for byte in value.to_le_bytes() {
            hash ^= u64::from(byte);
            hash = hash.wrapping_mul(0x0100_0000_01b3);
        }
    }
    format!("{hash:016x}")
}

/// The placement types of the fixture answers: sizes 2x2 to 4x3, on creep,
/// and two resource depots.
const PLACE_TYPES: [UnitType; 6] = [
    UnitType::PROTOSS_PYLON,
    UnitType::TERRAN_SUPPLY_DEPOT,
    UnitType::PROTOSS_GATEWAY,
    UnitType::ZERG_SPAWNING_POOL,
    UnitType::TERRAN_COMMAND_CENTER,
    UnitType::ZERG_HATCHERY,
];

/// Debug dump of every choke point, once per match: the ends, the center
/// and the altitudes of the frontier, in frontier order. For diffing
/// against the C++ BWEM of Microwave.
pub fn dump_choke_points(map: &Map) {
    let mut seen: Vec<u32> = Vec::new();
    let mut text = String::new();
    for area in map.areas() {
        for choke in area.choke_points() {
            if seen.contains(&choke.id().index()) {
                continue;
            }
            seen.push(choke.id().index());
            let (a, b) = choke.areas();
            let end1 = choke.node(Node::End1);
            let end2 = choke.node(Node::End2);
            let altitudes: Vec<i32> = choke
                .geometry()
                .iter()
                .map(|w| i32::from(map.mini_tile(*w).map_or(0, |mini| mini.altitude())))
                .collect();
            text.push_str(&format!(
                "choke #{} areas {},{} ends {},{} {},{} center {},{} geom {} alt {}\n",
                choke.id().index(),
                a.id().get(),
                b.id().get(),
                end1.x,
                end1.y,
                end2.x,
                end2.y,
                choke.center().x,
                choke.center().y,
                choke.geometry().len(),
                altitudes.iter().map(|a| a.to_string()).collect::<Vec<_>>().join(","),
            ));
        }
    }
    let _ = std::fs::write(crate::paths::data_path("testbot-chokes.log"), text);
}

/// The own expansions, found once at the match start.
pub struct Expansions {
    pub natural: Option<BaseId>,
    pub third: Option<BaseId>,
}

/// The natural and the third: the bases closest to home by ground,
/// excluding starting locations and each other.
pub fn expansions(map: &Map, home: TilePosition) -> Expansions {
    let from = Position::new(home.x * 32 + 64, home.y * 32 + 48);
    let mut candidates: Vec<(i32, Base<'_>)> = map
        .areas()
        .flat_map(|area| area.bases())
        .filter(|base| !base.is_starting() && base.location() != home)
        .filter_map(|base| {
            map.choke_point_path(from, base.center())
                .and_then(|path| path.length())
                .map(|distance| (distance, base))
        })
        .collect();
    candidates.sort_by_key(|&(distance, _)| distance);
    let natural = candidates.first().map(|&(_, base)| base);
    let third = candidates
        .iter()
        .find(|&&(_, base)| Some(base.location()) != natural.map(|base| base.location()))
        .map(|&(_, base)| base);
    Expansions { natural: natural.map(|base| base.id()), third: third.map(|base| base.id()) }
}

/// Draws the walkable ground: a green dot per walkable mini tile, a grey
/// box per neutral building, and its walk border with an orange dot where
/// a medium unit fits.
pub fn draw_walkable_areas(cx: Context<'_, '_>, map: &Map) {
    let game = cx.game();
    for x in 0..game.map_width() * 4 {
        for y in 0..game.map_height() * 4 {
            let walk = WalkPosition::new(x, y);
            if passable(map, walk) {
                let corner = Position::from(walk);
                game.draw_box_map(
                    Position::new(corner.x + 4, corner.y + 4),
                    Position::new(corner.x + 5, corner.y + 5),
                    Color::GREEN,
                );
            }
        }
    }

    for unit in game.static_neutral_units().iter(cx) {
        let unit_type = unit.initial_type();
        if (unit_type == UnitType::ZERG_EGG || unit_type.is_building()) && !unit_type.is_resource_container() {
            let tile = unit.initial_tile_position();
            let size = unit_type.tile_size();
            let (x, y) = (tile.x * 32, tile.y * 32);
            game.draw_box_map(
                Position::new(x, y),
                Position::new(x + size.x * 32, y + size.y * 32),
                Color::GREY,
            );

            for walk in outer_mini_tile_border(tile, size) {
                if !passable(map, walk) || !wide_enough(map, walk) {
                    continue;
                }
                let corner = Position::from(walk);
                game.draw_box_map(corner, Position::new(corner.x + 8, corner.y + 8), Color::GREY);
                game.draw_box_map(
                    Position::new(corner.x + 4, corner.y + 4),
                    Position::new(corner.x + 5, corner.y + 5),
                    Color::ORANGE,
                );
            }
        }
    }
}

/// A walkable mini tile with no neutral on its tile.
fn passable(map: &Map, walk: WalkPosition) -> bool {
    map.mini_tile(walk).is_some_and(|mini| mini.is_walkable())
        && map.tile(walk.into()).is_some_and(|tile| tile.neutral().is_none())
}

/// Whether a medium unit fits through: one diagonal pair of neighbours
/// is passable in both legs.
fn wide_enough(map: &Map, walk: WalkPosition) -> bool {
    [(1, 1), (1, -1), (-1, 1), (-1, -1)].into_iter().any(|(dx, dy)| {
        passable(map, WalkPosition::new(walk.x + dx, walk.y))
            && passable(map, WalkPosition::new(walk.x + dx, walk.y + dy))
    })
}

/// The ring of walk positions one mini tile outside the tile rectangle.
fn outer_mini_tile_border(top_left: TilePosition, size: TilePosition) -> Vec<WalkPosition> {
    let (left, top) = (top_left.x * 4 - 1, top_left.y * 4 - 1);
    let (right, bottom) = ((top_left.x + size.x) * 4, (top_left.y + size.y) * 4);
    (top..=bottom)
        .flat_map(|y| (left..=right).map(move |x| WalkPosition::new(x, y)))
        .filter(|walk| walk.x == left || walk.x == right || walk.y == top || walk.y == bottom)
        .collect()
}

/// Draws every choke point: an orange line, a red circle when blocked, a
/// teal one when blocked by minerals, the width at the center.
pub fn draw_choke_points(cx: Context<'_, '_>, map: &Map) {
    let game = cx.game();
    for area in map.areas() {
        for choke in area.choke_points() {
            game.draw_line_map(
                choke.node(Node::End1).into(),
                choke.node(Node::End2).into(),
                Color::ORANGE,
            );

            let center: Position = choke.center().into();
            if choke.is_blocked() {
                game.draw_circle_map(center, 10, Color::RED);
            }
            if choke
                .blocking_neutral()
                .is_some_and(|neutral| neutral.kind() == NeutralKind::Mineral)
            {
                game.draw_circle_map_with(center, 8, Color::TEAL, true);
            }

            let width = choke.width().to_string();
            let text_length = width.len() as i32 * 5;
            game.draw_text_map(Position::new(center.x - text_length / 2, center.y - 6), &width);
        }
    }
}

/// Draws every base: a blue box, a cyan circle per mineral, an orange
/// box per geyser, a big `2` or `3` on the own natural and third.
pub fn draw_bases(cx: Context<'_, '_>, map: &Map, expansions: &Expansions) {
    let game = cx.game();
    for area in map.areas() {
        for base in area.bases() {
            let spot = base.location();
            let (x, y) = (spot.x * 32, spot.y * 32);
            game.draw_box_map(Position::new(x, y), Position::new(x + 4 * 32, y + 3 * 32), Color::BLUE);

            for mineral in base.minerals() {
                game.draw_circle_map(mineral.position(), 30, Color::CYAN);
            }
            for geyser in base.geysers() {
                let top_left = geyser.top_left();
                let size = geyser.size();
                game.draw_box_map(
                    Position::new(top_left.x * 32, top_left.y * 32),
                    Position::new((top_left.x + size.x) * 32, (top_left.y + size.y) * 32),
                    Color::ORANGE,
                );
            }

            let label = if expansions.natural == Some(base.id()) {
                Some("2")
            } else if expansions.third == Some(base.id()) {
                Some("3")
            } else {
                None
            };
            if let Some(label) = label {
                game.set_text_size_with(TextSize::Large);
                game.draw_text_map(base.center(), label);
                game.set_text_size_with(TextSize::Default);
            }
        }
    }
}
