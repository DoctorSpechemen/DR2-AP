"""The tracker page: a small web page the client serves on this computer only, showing the map, Chuck's items and stats,
and which checks are left where. Open it with /tracker in the client.

The client builds the page's data once a second (build_state) and a tiny web server hands it out with the page itself.
The server listens on 127.0.0.1 only and serves a fixed list of files, nothing from disk by name.
"""
import json
import os
import pkgutil
import threading
import time
import typing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .Data import (AREA_KEYS, AREA_KEY_NAMES, CASE_AREAS, CASE_GATE_ITEMS, COLLECTIBLE_UNLOCKS, PROGRESSIVE_GATE, PAWNSHOP_BOXES,
                   SPRAY_POSTER_PLACES, ZONE_AREAS, LOCATION_AREAS, open_areas)
from .Locations import location_table
from .TrackerData import LEVEL_ZONES, LOCATION_ZONES, ZONES

LIVE_FILE = "dr2_ap_live.txt"      # written by the plugin every couple of seconds while the game is being played
LIVE_MAX_AGE = 15.0                # seconds; older than this and the game is taken to be closed or in a menu
DEFAULT_PORT = 8472
STEAM_APP_ID = "45740"
COUNTERS = [("kills", "Kill milestones"), ("level", "Levels reached"), ("zombrex", "Zombrex found"),
            ("gift", "Katey's gifts"), ("spray", "Zombrex posters sprayed"), ("poster", "Movie posters"),
            ("box", "Pawnshop gift baskets")]
STAT_KEYS = ("health", "slots", "attack", "speed", "throw")
GOAL_NAMES = {0: "The Facts", 1: "Overtime", 2: "Savior", 3: "Psychopath Hunter"}
PAGE_FILES = {"/": ("tracker/index.html", "text/html; charset=utf-8"),
              "/index.html": ("tracker/index.html", "text/html; charset=utf-8"),
              "/map.jpg": ("tracker/map.jpg", "image/jpeg"),
              "/chuck.png": ("tracker/chuck.png", "image/png")}
# Things that are counted, not named, still have places. From the game's own level and mission files:
# where a dose of Zombrex lies. (Where the Zombrex posters hang is in Data.SPRAY_POSTER_PLACES.)
ZOMBREX_SPOTS = {"royal_flush": "Roy's Mart pharmacy", "slot_ranch": "hidden", "americana": "hidden", "yucatan": "hidden",
                 "underground": "hidden"}
# Where each movie poster hangs. They cannot be used until Case 1-1 has begun.
POSTER_ZONES = {"Movie Poster: Paddlesaw": "silver_strip", "Movie Poster: Laser Sword": "platinum_strip",
                "Movie Poster: Holy Arms": "atlantica", "Movie Poster: Tenderizers": "royal_flush",
                "Movie Poster: Freedom Bear": "yucatan", "Movie Poster: Blambow": "food_court",
                "Movie Poster: Snowball Cannon": "palisades"}
FIRST_CASE = "Case 1-1: Big News"
PACKAGE = __name__.rsplit(".", 1)[0]


def read_live(game_dir: str, now: typing.Optional[float] = None) -> typing.Dict[str, str]:
    """The plugin's live file as a dict, or {} when it is missing or stale."""
    path = os.path.join(game_dir, LIVE_FILE)
    try:
        if (now if now is not None else time.time()) - os.path.getmtime(path) > LIVE_MAX_AGE:
            return {}
        with open(path, encoding="utf-8") as f:
            return dict(line.strip().split(" ", 1) for line in f if " " in line.strip())
    except (OSError, ValueError):
        return {}


def exterior_zone(x: float, z: float) -> str:
    """The outdoor level covers three zones; this splits it by Chuck's position (same rule as tools/gen_tracker_data.py)."""
    if x < -110:
        return "platinum_strip"
    if x > -20 and z < -20:
        return "silver_strip"
    return "fortune_park"


# Places whose zone is known, for telling where Chuck is from his position alone: the 35 Zombrex posters, and the
# safe house (where a new game begins). The game's levels share one set of coordinates (no two posters in different
# levels are closer than 27 units), so the nearest known place is a fair guess. It is a guess: the Underground has no
# known place and shows as whatever is above it.
KNOWN_PLACES = [(zone, x, z) for zone, x, _y, z in SPRAY_POSTER_PLACES] + [("safe_house", 9.0, 24.0)]
NEAR_ENOUGH = 150.0


# The plugin's "level" line is what the level's own file names start with ("safehouse", "royal_flush"). Seen in
# game so far: those two. The rest are matched by the word a level's files are expected to carry; a level that
# matches nothing here falls back to where Chuck stands.
BOX_ZONES = {name: zone for zone, name, _prop, _item, _price in PAWNSHOP_BOXES}
BOX_PRICES = {name: price for _zone, name, _prop, _item, price in PAWNSHOP_BOXES}
LEVEL_WORDS = [("safehouse", "safe_house"), ("royal", "royal_flush"), ("americana", "americana"), ("yucatan", "yucatan"),
               ("atlantica", "atlantica"), ("palisades", "palisades"), ("south_plaza", "south_plaza"), ("arena", "arena"),
               ("underground", "underground"), ("hotel", "hotel")]


# Levels that hold more than one zone, by the plugin's name for them: where Chuck stands picks the zone.
NAMED_LEVELS = {"fortune": "LEVEL_FORTUNE_EXTERIOR", "slot_ranch": "LEVEL_FOOD_BARN"}


def area_of(live: typing.Dict[str, str]) -> typing.Optional[str]:
    named = live.get("level", "")
    for word, zone_id in LEVEL_WORDS:
        if named.startswith(word):
            return zone_id
    level = live.get("area", "") or NAMED_LEVELS.get(named, "")
    zone = LEVEL_ZONES.get(level)
    try:
        x, z = (float(v) for v in live.get("pos", "").split())
    except ValueError:
        return zone
    if not level:          # the plugin knows where Chuck stands but not which level that is
        distance, nearest = min(((px - x) ** 2 + (pz - z) ** 2, name) for name, px, pz in KNOWN_PLACES)
        return nearest if distance <= NEAR_ENOUGH ** 2 else None
    if level == "LEVEL_FORTUNE_EXTERIOR":
        return exterior_zone(x, z)
    if level == "LEVEL_FOOD_BARN":
        return "slot_ranch" if z > -150 else "food_court"
    return zone


def stats_of(live: typing.Dict[str, str]) -> typing.Optional[typing.Dict[str, int]]:
    try:
        return {key: int(live[key]) for key in STAT_KEYS}
    except (KeyError, ValueError):
        return None


def build_state(done: typing.Set[int], missing: typing.Set[int], item_names: typing.List[str],
                slot_data: typing.Dict[str, typing.Any], slot_name: str, live: typing.Dict[str, str],
                feed: typing.Sequence[dict] = ()) -> dict:
    """Everything the page shows. done/missing are location ids; item_names are the items received so far."""
    every = done | missing
    connected = bool(every)
    gates_on = bool(slot_data.get("case_gate_items", False))
    copies = sum(1 for name in item_names if name == PROGRESSIVE_GATE)   # each copy opens the next case
    gates = {case: name in item_names or copies >= case - 1 for case, name in CASE_GATE_ITEMS.items()}
    # Area keys (an option): a zone out of reach is locked; its checks are counted, not listed. Out of reach means
    # its own key has not arrived, or the only ways in go through areas that are still locked.
    keys_on = bool(slot_data.get("area_keys", False))
    reach = open_areas(key for key in AREA_KEY_NAMES if key in item_names) if keys_on else None
    case_open = {case: (not gates_on or case < 2 or gates[case]) and (not keys_on or set(CASE_AREAS.get(case, [])) <= reach)
                 for case in range(1, max(CASE_AREAS) + 1)}
    locked_zones: typing.Dict[str, str] = {}
    for zone, area in ZONE_AREAS.items():
        if keys_on and area not in reach:
            key = AREA_KEYS[area][0] if area in AREA_KEYS else None
            locked_zones[zone] = f"Locked until the {key} arrives" if key and key not in item_names \
                else "Locked: the way in is through an area that is still locked"
    # The key and gate items this game has, for the item panel.
    keys = [{"name": key, "have": key in item_names} for key in AREA_KEY_NAMES] if keys_on else []
    unlocks = [{"name": name, "have": name in item_names}
               for category, name in COLLECTIBLE_UNLOCKS.items() if category in (slot_data.get("collectible_unlocks") or {})]
    # Collectible gates (an option): checks of a kind whose gate has not arrived are counted, not listed.
    gate_missing = {category: name for category, name in (slot_data.get("collectible_unlocks") or {}).items()
                    if name not in item_names}

    # Movie posters open once Case 1-1 has begun: the plugin says so in its live file ("posters_open"); without
    # that line (no game running, or an older plugin) they count as open, and a finished Case 1-1 settles it.
    first_case = location_table.get(FIRST_CASE)
    posters_open = live.get("posters_open", "1") != "0" or (first_case is not None and first_case.code in done)

    checks: typing.Dict[str, list] = {zone_id: [] for zone_id, _name, _x, _y in ZONES}
    hidden = {zone_id: 0 for zone_id, _name, _x, _y in ZONES}
    gated: typing.Dict[str, typing.Set[str]] = {zone_id: set() for zone_id, _name, _x, _y in ZONES}
    tallies = {category: [0, 0] for category, _label in COUNTERS}
    prices = dict(BOX_PRICES)   # this multiworld's prices (Gift Basket Price %), when it sends them
    seed_prices = slot_data.get("gift_basket_prices")
    if isinstance(seed_prices, list) and len(seed_prices) == len(PAWNSHOP_BOXES):
        prices = {row[1]: int(price) for row, price in zip(PAWNSHOP_BOXES, seed_prices)}
    for name, data in location_table.items():
        if data.code not in every:
            continue
        if data.category in tallies:
            tallies[data.category][1] += 1
            tallies[data.category][0] += data.code in done
        zone_id = LOCATION_ZONES.get(name) or POSTER_ZONES.get(name) or BOX_ZONES.get(name)
        if zone_id is None:
            continue
        shown = f"{name} (${prices[name]:,})" if name in prices else name   # a gift basket is listed with its price
        if data.code in done:
            checks[zone_id].append({"name": shown, "state": "done", "kind": data.category})
            continue
        # What cannot be done yet is not listed, only counted: a later case's checks while its gate item is
        # missing, and movie posters before Case 1-1.
        # A case is open once its gate item is in and, with area keys, every area its missions use can be reached
        # (the game holds its clock until then). Movie posters belong to Case 1, and so do gifts with area keys.
        band = data.band or (1 if data.category == "poster" or (data.category == "gift" and keys_on) else 0)
        needed = [case for case in range(1, band + 1) if not case_open[case]]
        own_areas = set(LOCATION_AREAS.get(name, []))   # a check whose mission reaches past its zone (the Paynes' feud)
        area_locked = keys_on and not own_areas <= reach
        if data.category in gate_missing and not (needed or area_locked or zone_id in locked_zones):
            hidden[zone_id] += 1
            gated[zone_id].add(gate_missing[data.category])
        elif needed or area_locked or zone_id in locked_zones or (data.category == "poster" and not posters_open):
            hidden[zone_id] += 1
        else:
            checks[zone_id].append({"name": shown, "state": "open", "kind": data.category})

    # Counted checks that have a place: a line per zone, for as long as that kind still has checks to give.
    # "sprayed 3,17" in the live file lists the posters done, by their index in SPRAY_POSTER_PLACES ("-" for none).
    sprayed = None
    if "sprayed" in live:
        sprayed = {int(part) for part in live["sprayed"].split(",") if part.strip().isdigit()}
    notes: typing.Dict[str, list] = {zone_id: [] for zone_id, _name, _x, _y in ZONES}
    for zone_id, text in locked_zones.items():
        notes[zone_id].append(text)
    spray_got, spray_total = tallies["spray"]
    zombrex_got, zombrex_total = tallies["zombrex"]
    for zone_id, gate_names in gated.items():
        for gate_name in sorted(gate_names):
            notes[zone_id].append(f"Waiting for the {gate_name}")
    for zone_id in notes:
        if zone_id in locked_zones:   # nothing to pick up or spray in a locked area
            continue
        if zone_id in ZOMBREX_SPOTS and zombrex_got < zombrex_total:
            place = ZOMBREX_SPOTS[zone_id]
            notes[zone_id].append("Zombrex pickup here" + (f" ({place})" if place != "hidden" else " (hidden in the area)"))
        here = [index for index, place in enumerate(SPRAY_POSTER_PLACES) if place[0] == zone_id]
        if here and spray_got < spray_total and "spray" in gate_missing:
            notes[zone_id].append(f"Zombrex posters here: waiting for the {gate_missing['spray']}")
        elif here and spray_got < spray_total:
            count = len(here)
            if sprayed is None:       # the plugin has not said which ones are done (no game, or an older plugin)
                notes[zone_id].append(f"{count} Zombrex poster{'s' if count != 1 else ''} to spray here"
                                      f" ({spray_got} of {spray_total} sprayed so far)")
            elif len(sprayed & set(here)) < count:
                notes[zone_id].append(f"{len(sprayed & set(here))} of {count} Zombrex poster{'s' if count != 1 else ''}"
                                      f" sprayed here ({spray_got} of {spray_total} in all)")

    # What each missing gate item is holding back: the checks not yet found that belong to that case's own stretch
    # of the game (all kinds of check, including those with no place on the map), and the next gate the clock
    # will stop at. A later case's checks also need the earlier gates, but are counted under their own case.
    waiting = {case: 0 for case in CASE_GATE_ITEMS}
    if gates_on:
        for name, data in location_table.items():
            if data.code in missing and data.band in waiting and not gates[data.band]:
                waiting[data.band] += 1
    gate_rows = [{"case": case, "item": f"Case {case}", "got": gates[case], "waiting": waiting[case]} for case in CASE_GATE_ITEMS]
    next_gate = next((row["case"] for row in gate_rows if not row["got"]), None) if gates_on else None
    # With area keys a case also waits until it can reach its areas: the key each such case is still waiting for.
    key_waits = []
    for case in sorted(CASE_AREAS) if keys_on else ():
        blocked = [area for area in CASE_AREAS[case] if area not in reach]
        if blocked and (case < 2 or not gates_on or gates[case]):
            wanted = next((AREA_KEYS[area][0] for area in blocked if area in AREA_KEYS and AREA_KEYS[area][0] not in item_names), None)
            key_waits.append({"case": case, "key": wanted or "a key that opens the way"})

    return {
        "gate_rows": gate_rows,
        "next_gate": next_gate,
        "key_waits": key_waits,
        "connected": connected,
        "slot": slot_name,
        "checked": len(done & every),
        "total": len(every),
        "goal": goal_text(slot_data, done, live),
        "timer": str(slot_data.get("timer_mode", "vanilla")),
        "gates_on": gates_on,
        "gates": gates,
        "keys": keys,
        "unlocks": unlocks,
        "stats": stats_of(live),
        "area": area_of(live),
        "counters": [{"label": label + (f" (waiting for the {gate_missing[category]})" if category in gate_missing else ""),
                      "got": tallies[category][0], "total": tallies[category][1]}
                     for category, label in COUNTERS if tallies[category][1]],
        "zones": [{"id": zone_id, "name": name, "x": x, "y": y, "checks": checks[zone_id], "notes": notes[zone_id],
                   "hidden": hidden[zone_id]} for zone_id, name, x, y in ZONES],
        "feed": list(feed)[-FEED_LENGTH:],
    }


def goal_text(slot_data: typing.Dict[str, typing.Any], done: typing.Set[int], live: typing.Dict[str, str] = None) -> str:
    """The goal's name, and for the counted goals how far along it is."""
    goal = slot_data.get("goal", 0)

    def count(category: str) -> int:
        return sum(1 for data in location_table.values() if data.category == category and data.code in done)

    if goal == 2:
        return f"Savior ({count('survivor')} of {slot_data.get('survivors_needed', 40)} rescued)"
    if goal == 3:
        return f"Psychopath Hunter ({count('psychopath')} of {slot_data.get('psychopaths_needed', 8)} beaten)"
    return GOAL_NAMES.get(goal, "The Facts")


def find_logo(game_dir: str) -> typing.Optional[str]:
    """The game's logo from the player's own Steam artwork cache, if it is there (the page falls back to text)."""
    roots = [os.path.normpath(os.path.join(game_dir, "..", "..", "..")), r"C:\Program Files (x86)\Steam"]
    for root in roots:
        for relative in (os.path.join("appcache", "librarycache", STEAM_APP_ID, "logo.png"),
                         os.path.join("appcache", "librarycache", STEAM_APP_ID + "_logo.png")):
            path = os.path.join(root, relative)
            if os.path.isfile(path):
                return path
    return None


class TrackerServer:
    def __init__(self) -> None:
        self.state_json = b"{}"
        self.logo_path: typing.Optional[str] = None
        self.port = 0
        self._httpd: typing.Optional[ThreadingHTTPServer] = None

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/"

    def set_state(self, state: dict) -> None:
        self.state_json = json.dumps(state, separators=(",", ":")).encode("utf-8")

    def start(self, preferred: int = DEFAULT_PORT) -> bool:
        """Starts the server on the first free port from `preferred`; False if none could be opened."""
        if self._httpd is not None:
            return True
        tracker = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:   # noqa: N802 (the base class's name)
                path = self.path.split("?", 1)[0]
                body: typing.Optional[bytes] = None
                kind = "application/octet-stream"
                if path == "/state.json":
                    body, kind = tracker.state_json, "application/json"
                elif path == "/logo.png" and tracker.logo_path:
                    try:
                        with open(tracker.logo_path, "rb") as f:
                            body, kind = f.read(), "image/png"
                    except OSError:
                        body = None
                elif path in PAGE_FILES:
                    name, kind = PAGE_FILES[path]
                    try:
                        body = pkgutil.get_data(PACKAGE, name)
                    except OSError:
                        body = None
                if body is None:
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
                # Pictures may be kept by the browser for an hour; the page itself and its data never, so a new
                # version of the apworld shows at once (seen 2026-11-24: an old page stayed until Ctrl+F5).
                self.send_header("Cache-Control", "max-age=3600" if kind.startswith("image/") else "no-store")
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format: str, *args: typing.Any) -> None:   # keep the client's text window quiet
                pass

        for port in list(range(preferred, preferred + 10)) + [0]:
            try:
                self._httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
                break
            except OSError:
                continue
        if self._httpd is None:
            return False
        self._httpd.daemon_threads = True
        self.port = self._httpd.server_address[1]
        threading.Thread(target=self._httpd.serve_forever, name="DR2 tracker", daemon=True).start()
        return True

    def stop(self) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None


# ---------------------------------------------------------------------- activity feed

FEED_LENGTH = 100   # the newest entries kept for the page

# Archipelago's item flags: 1 progression, 2 useful, 4 trap (NetUtils.ItemClassification).
def item_kind(flags: int) -> str:
    if flags & 1:
        return "progression"
    if flags & 2:
        return "useful"
    if flags & 4:
        return "trap"
    return "filler"


def feed_item_entry(finder: str, receiver: str, item: str, location: str, flags: int, mine_found: bool,
                    mine_received: bool, when: float) -> dict:
    """One item that moved in the multiworld. `mine_*` say whether this player found it or gets it."""
    if mine_found and mine_received:
        direction = "self"     # found in your own world, for you
    elif mine_received:
        direction = "in"
    elif mine_found:
        direction = "out"
    else:
        direction = "other"
    return {"type": "item", "dir": direction, "finder": finder, "receiver": receiver, "item": item,
            "location": location, "kind": item_kind(flags), "t": when}


def feed_text_entry(kind: str, text: str, when: float, mine: bool = False) -> dict:
    """A chat line, a hint, a server notice ("join", "goal", "deathlink"...)."""
    return {"type": kind, "text": text, "mine": mine, "t": when}
