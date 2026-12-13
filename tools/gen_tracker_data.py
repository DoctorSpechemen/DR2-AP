"""Writes the world's TrackerData.py: which zone of the map each check belongs to.

Usage: python3 gen_tracker_data.py <your game's missions.txt, unpacked> <apworld/dr2/Data.py> <apworld/dr2/TrackerData.py>

The zone comes from the game's own mission data: where a survivor is met, or a mission's first waypoint. A handful
that the data does not give that way are listed in FIXES. Pin positions on the map picture are placed by eye.
Only needed again when checks are added; TrackerData.py is kept in the repository.
"""
import bisect
import importlib.util
import re
import sys

# zone id, name, pin position on the map picture in pixels of a 1600 x 1212 picture
ZONES = [("royal_flush", "Royal Flush Plaza", 640, 500), ("americana", "Americana Casino", 330, 640),
         ("slot_ranch", "Slot Ranch Casino", 900, 500), ("food_court", "Food Court", 1085, 290),
         ("yucatan", "Yucatan Casino", 1320, 230), ("silver_strip", "Silver Strip", 1030, 545),
         ("platinum_strip", "Platinum Strip", 480, 740), ("fortune_park", "Fortune Park", 830, 770),
         ("atlantica", "Atlantica Casino", 1075, 775), ("palisades", "Palisades Mall", 1385, 515),
         ("south_plaza", "South Plaza", 440, 965), ("arena", "Fortune City Arena", 160, 985),
         ("hotel", "Fortune City Hotel", 720, 880), ("safe_house", "Safe House", 407, 395),
         ("underground", "Underground", 1000, 655)]
MAP_SIZE = (1600, 1212)
LEVELS = {"ROYAL_FLUSH": "royal_flush", "AMERICANA_CASINO": "americana", "YUCATAN_CASINO": "yucatan",
          "ROOFTOP_YUCATAN": "yucatan", "PALISADES": "palisades", "ATLANTICA_CASINO": "atlantica",
          "SOUTH_PLAZA": "south_plaza", "ARENA_BACKSTAGE": "arena", "TKOT_BATTLE": "arena", "ROOFTOP_HOTEL": "hotel",
          "SAFEHOUSE": "safe_house", "ROOFTOP_SAFEHOUSE": "safe_house", "UNDERGROUND": "underground",
          "LABORATORY": "underground"}
# (level, x, z) for checks the mission data does not place the usual way
FIXES = {"Rescue Jack Ellis": ("PALISADES", 258.3, -194.6), "Rescue Trixie-Lynn Horton": ("ARENA_BACKSTAGE", -53.2, -10.1),
         "Rescue Cora Russel": ("PALISADES", 200.5, -120.8), "Rescue Woodrow Rutherford": ("FOOD_BARN", -16.6, -123.6),
         "Rescue Madison Lainey": ("ATLANTICA_CASINO", 19.0, 52.0), "Psychopath: Fresh Meat": ("YUCATAN_CASINO", 254.5, -305.3),
         "Case 1-1: Big News": ("SAFEHOUSE", 0, 0), "Case 6-3: Lean on Me": ("UNDERGROUND", 0, 0),
         "Case 6-4: Breach": ("SAFEHOUSE", 0, 0), "The Facts": ("ARENA_BACKSTAGE", 0, 0)}
HEADER = '''"""Where each check is, for the tracker page. Written by tools/gen_tracker_data.py from the game's own mission data;
the pin positions are placed by eye on the map picture (fractions of its width and height)."""

# zone id, name, pin x, pin y
ZONES = [
'''
LEVEL_ZONES = '''
# The game's level names, as the plugin reports them, to zone ids. The outdoor level covers three zones.
LEVEL_ZONES = {
    "LEVEL_ROYAL_FLUSH": "royal_flush", "LEVEL_AMERICANA_CASINO": "americana", "LEVEL_FOOD_BARN": "food_court",
    "LEVEL_YUCATAN_CASINO": "yucatan", "LEVEL_ROOFTOP_YUCATAN": "yucatan", "LEVEL_PALISADES": "palisades",
    "LEVEL_ATLANTICA_CASINO": "atlantica", "LEVEL_ROOFTOP_ATLANTICA": "atlantica", "LEVEL_SOUTH_PLAZA": "south_plaza",
    "LEVEL_ARENA_BACKSTAGE": "arena", "LEVEL_TKOT_BATTLE": "arena", "LEVEL_ROOFTOP_HOTEL": "hotel",
    "LEVEL_SAFEHOUSE": "safe_house", "LEVEL_ROOFTOP_SAFEHOUSE": "safe_house", "LEVEL_ROOFTOP_ROYAL": "royal_flush",
    "LEVEL_UNDERGROUND": "underground", "LEVEL_LABORATORY": "underground", "LEVEL_FORTUNE_EXTERIOR": "fortune_park",
}

# location name -> zone id. Checks not listed (kills, levels, Zombrex, gifts, posters) have no place on the map.
LOCATION_ZONES = {
'''
WAYPOINT = re.compile(r'MissionWaypoint = "([A-Z_0-9]+),(-?[\d.]+),(-?[\d.]+),(-?[\d.]+)"')


def zone_of(level: str, x: float, z: float) -> str:
    if level == "FORTUNE_EXTERIOR":   # one outdoor level, three zones (same rule as Tracker.exterior_zone)
        if x < -110:
            return "platinum_strip"
        return "silver_strip" if x > -20 and z < -20 else "fortune_park"
    if level == "FOOD_BARN":          # the Food Court's level also holds the Slot Ranch Casino, to its south
        return "slot_ranch" if z > -150 else "food_court"
    return LEVELS[level]


def waypoint(match):
    return match.group(1).replace("LEVEL_", ""), float(match.group(2)), float(match.group(4))


def main(missions_path: str, data_path: str, out_path: str) -> None:
    spec = importlib.util.spec_from_file_location("dr2_data", data_path)
    d = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(d)
    text = open(missions_path, errors="replace").read()

    heads = [(m.start(), m.group(1)) for m in re.finditer(r"^cMissionDefinition (\S+)\n\{", text, re.M)]
    blocks = {name: text[pos:(heads[i + 1][0] if i + 1 < len(heads) else len(text))] for i, (pos, name) in enumerate(heads)}

    joins = {}   # where a survivor is met
    for m in re.finditer(r"cMissionObjectiveNPCJoin \S+\s*\{([^}]*)\}", text):
        npc, where = re.search(r'NPCName = "(\w+)"', m.group(1)), WAYPOINT.search(m.group(1))
        if npc and where:
            joins.setdefault(npc.group(1), waypoint(where))
    levels = [(m.start(), m.group(1)) for m in re.finditer(r'cMissionLevelReady \S+\s*\{\s*LevelName = "LEVEL_([A-Z0-9_]+)"', text)]
    starts = [pos for pos, _level in levels]
    spawns = {}  # or where the game puts them
    for m in re.finditer(r"cMissionSpawnNPC \S+\s*\{([^}]*)\}", text):
        npc = re.search(r'NPCName = "(\w+)"', m.group(1))
        point = re.search(r'SpawnPoint = "(-?[\d.]+),(-?[\d.]+),(-?[\d.]+)"', m.group(1))
        i = bisect.bisect(starts, m.start()) - 1
        if npc and point and i >= 0 and m.start() - starts[i] < 20000:
            spawns.setdefault(npc.group(1), (levels[i][1], float(point.group(1)), float(point.group(3))))

    def first_waypoint(mission: str):
        found = WAYPOINT.search(blocks.get(mission, ""))
        return waypoint(found) if found else None

    places = {}
    for internal, full_name, _mission, _start in d.SURVIVORS:
        places[d.survivor_location(full_name)] = joins.get(internal) or spawns.get(internal)
    for title, _text_id, _start in d.PSYCHOPATHS:
        places[d.psychopath_location(title)] = first_waypoint(d.PSYCHOPATH_MISSIONS[title])
    for name, _text_id, _case in d.CASES:
        places[name] = first_waypoint(d.CASE_MISSIONS[name])
    places.update(FIXES)
    missing = [name for name, place in places.items() if place is None]
    assert not missing, f"no place found for {missing}: add them to FIXES"

    zones = {name: zone_of(*place) for name, place in places.items()}
    out = [HEADER.rstrip("\n")]
    out += [f'    ("{zone_id}", "{name}", {x / MAP_SIZE[0]:.4f}, {y / MAP_SIZE[1]:.4f}),' for zone_id, name, x, y in ZONES]
    out.append("]")
    out.append(LEVEL_ZONES.rstrip("\n"))
    out += [f'    {name!r}: "{zones[name]}",' for name in sorted(zones, key=lambda name: (zones[name], name))]
    out += ["}", ""]
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    print(f"wrote {out_path}: {len(zones)} checks in {len(set(zones.values()))} zones")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
