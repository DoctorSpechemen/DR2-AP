from typing import Dict, NamedTuple

from BaseClasses import Location

from .Data import (MAX_KATEY_GIFTS, PAWNSHOP_BOXES, BASE_ID, CASES, GAME_NAME, KATEY_GIFTS, KILL_MILESTONES, MAX_LEVEL, MAX_ZOMBREX_CHECKS, MOVIE_POSTERS,
                   PSYCHOPATHS, RESERVED_PAWNSHOP_LOCATIONS, SURVIVORS, THE_FACTS, LAST_CASE, band_of, gift_location,
                   kill_location, level_location, poster_location, psychopath_location, survivor_location,
                   zombrex_location, MAX_SPRAY_CHECKS, spray_location)


class DR2Location(Location):
    game = GAME_NAME


class LocData(NamedTuple):
    code: int
    category: str   # case, psychopath, survivor, kills, level, zombrex, gift, poster, spray, box
    band: int       # the case whose gate item opens it (1 = open from the start, 0 = never gated)
    index: int = 0  # 1-based position inside its group (used by "up to N" options)


def _build() -> Dict[str, LocData]:
    table: Dict[str, LocData] = {}
    code = BASE_ID

    def add(name: str, category: str, band: int, index: int = 0) -> None:
        nonlocal code
        table[name] = LocData(code, category, band, index)
        code += 1

    # Order here defines location ids: only ever append new groups at the end.
    for name, _text_id, case in CASES:
        add(name, "case", case)
    add(THE_FACTS, "case", LAST_CASE)
    for title, _text_id, start in PSYCHOPATHS:
        add(psychopath_location(title), "psychopath", band_of(start))
    for _internal, full_name, _mission, start in SURVIVORS:
        add(survivor_location(full_name), "survivor", band_of(start))
    for i, kills in enumerate(KILL_MILESTONES, start=1):
        add(kill_location(kills), "kills", 0, i)
    for level in range(2, MAX_LEVEL + 1):
        # Levels need PP, and PP comes from what a stretch of the game offers: five levels to each case's stretch,
        # so an early case's gate item never waits behind a late level. (Past the 25th they hold nothing needed.)
        add(level_location(level), "level", min(LAST_CASE, 1 + (level - 2) // 5), level - 1)
    # The first four can be had during Case 1 (Roy's Mart and the hidden ones at Slot Ranch, Americana and Yucatan).
    # The rest lie in the Underground or are handed over by people met in later cases, so logic waits for those cases.
    for i in range(1, MAX_ZOMBREX_CHECKS + 1):
        # The game has seven free doses (no pawnshop sells one here): five open early, the 6th is the Postman's
        # (Case 4) and the 7th Sven's (Case 5, if he lives). "Zombrex Found 8" keeps its id but is never used.
        add(zombrex_location(i), "zombrex", {5: 2, 6: 4, 7: 5, 8: 5}.get(i, 0), i)
    # Pawnshop gift boxes use the ids that were kept free for the pawnshops; the rest of them stay free.
    for i, (_zone, name, _prop, _item, _price) in enumerate(PAWNSHOP_BOXES, 1):
        add(name, "box", 0, i)
    code += RESERVED_PAWNSHOP_LOCATIONS - len(PAWNSHOP_BOXES)
    for number in range(1, len(KATEY_GIFTS) + 1):
        add(gift_location(number), "gift", 0, number)
    for _event, name in MOVIE_POSTERS:
        add(poster_location(name), "poster", 0)
    # 35 posters hang in the city. Two are backstage at the arena and one can only be reached during Case 3-2, so
    # 32 can be sprayed from the start; logic keeps the last one for Case 3.
    for i in range(1, MAX_SPRAY_CHECKS + 1):
        add(spray_location(i), "spray", 3 if i > 32 else 0, i)
    for number in range(len(KATEY_GIFTS) + 1, MAX_KATEY_GIFTS + 1):   # gifts added after the ids above were fixed
        add(gift_location(number), "gift", 0, number)
    return table


location_table: Dict[str, LocData] = _build()
location_name_to_id: Dict[str, int] = {name: data.code for name, data in location_table.items()}

_GROUP_NAMES = {"case": "Cases", "psychopath": "Psychopaths", "survivor": "Survivors", "kills": "Kill Milestones",
                "level": "Levels", "zombrex": "Zombrex", "gift": "Katey's Gifts", "poster": "Movie Posters",
                "spray": "Zombrex Posters", "box": "Pawnshop Gift Baskets"}
location_name_groups: Dict[str, set] = {}
for _name, _data in location_table.items():
    location_name_groups.setdefault(_GROUP_NAMES[_data.category], set()).add(_name)
