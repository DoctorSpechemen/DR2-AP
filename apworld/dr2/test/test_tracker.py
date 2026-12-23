import json
import os
import tempfile
import time
import unittest
import urllib.request

from ..Data import CASE_GATE_ITEMS
from ..Locations import location_table
from ..Tracker import LIVE_FILE, TrackerServer, area_of, build_state, read_live, stats_of
from ..TrackerData import LEVEL_ZONES, LOCATION_ZONES, ZONES


class TestTrackerData(unittest.TestCase):
    def test_every_placed_check_is_a_real_location_in_a_real_zone(self):
        zone_ids = {zone_id for zone_id, _name, _x, _y in ZONES}
        for name, zone_id in LOCATION_ZONES.items():
            self.assertIn(name, location_table)
            self.assertIn(zone_id, zone_ids)
        self.assertTrue(set(LEVEL_ZONES.values()) <= zone_ids)

    def test_cases_psychopaths_and_survivors_all_have_a_place(self):
        for name, data in location_table.items():
            if data.category in ("case", "psychopath", "survivor"):
                self.assertIn(name, LOCATION_ZONES, name)

    def test_pins_are_on_the_map(self):
        for _zone_id, _name, x, y in ZONES:
            self.assertTrue(0 < x < 1 and 0 < y < 1)


class TestTrackerState(unittest.TestCase):
    def setUp(self):
        self.every = {data.code for data in location_table.values()}
        self.esther = location_table["Rescue Esther Alwin"]
        self.case2 = location_table["Case 2-1: Sign of Life"]

    def checks(self, state):
        return {check["name"]: check for zone in state["zones"] for check in zone["checks"]}

    def test_not_connected(self):
        state = build_state(set(), set(), [], {}, "", {})
        self.assertFalse(state["connected"])
        self.assertEqual(state["total"], 0)
        self.assertIsNone(state["stats"])
        self.assertIsNone(state["area"])
        json.dumps(state)

    def test_gates_hide_and_open(self):
        done = {self.esther.code}
        state = build_state(done, self.every - done, [], {"case_gate_items": True}, "Chuck", {})
        checks = self.checks(state)
        self.assertEqual(checks["Rescue Esther Alwin"]["state"], "done")
        self.assertNotIn("Case 2-1: Sign of Life", checks)          # cannot be done yet: not listed, only counted
        self.assertNotIn("Case 3-1: Boom Town", checks)
        self.assertEqual(checks["Case 1-4: Alliance"]["state"], "open")
        self.assertTrue(sum(zone["hidden"] for zone in state["zones"]) > 20)
        self.assertFalse([c for c in checks.values() if c["state"] not in ("open", "done")])
        state = build_state(done, self.every - done, [CASE_GATE_ITEMS[2]], {"case_gate_items": True}, "Chuck", {})
        self.assertEqual(self.checks(state)["Case 2-1: Sign of Life"]["state"], "open")
        self.assertNotIn("Case 3-1: Boom Town", self.checks(state))
        self.assertTrue(state["gates"][2])
        self.assertFalse(state["gates"][3])

    def test_movie_posters_have_places_and_wait_for_case_1_1(self):
        from ..Locations import location_table
        state = build_state(set(), self.every, [], {}, "Chuck", {"posters_open": "0"})
        self.assertNotIn("Movie Poster: Tenderizers", self.checks(state))
        royal = next(zone for zone in state["zones"] if zone["id"] == "royal_flush")
        self.assertTrue(royal["hidden"] >= 1)
        for live in ({"posters_open": "1"}, {}):                      # said to be open, or nothing known
            state = build_state(set(), self.every, [], {}, "Chuck", live)
            royal = next(zone for zone in state["zones"] if zone["id"] == "royal_flush")
            self.assertIn("Movie Poster: Tenderizers", [c["name"] for c in royal["checks"]])
        done = {location_table["Case 1-1: Big News"].code}             # a finished Case 1-1 settles it
        state = build_state(done, self.every - done, [], {}, "Chuck", {"posters_open": "0"})
        self.assertIn("Movie Poster: Tenderizers", self.checks(state))
        self.assertEqual(len([c for c in self.checks(state) if c.startswith("Movie Poster: ")]), 7)

    def test_counted_checks_have_places_too(self):
        state = build_state(set(), self.every, [], {}, "Chuck", {})
        zones = {zone["id"]: zone for zone in state["zones"]}
        self.assertTrue(any("Roy's Mart" in note for note in zones["royal_flush"]["notes"]))
        self.assertTrue(any(note.startswith("4 Zombrex posters to spray here") for note in zones["royal_flush"]["notes"]))
        self.assertEqual(zones["safe_house"]["notes"], [])
        from ..Locations import location_table
        sprays = {d.code for d in location_table.values() if d.category == "spray"}
        zombrex = {d.code for d in location_table.values() if d.category == "zombrex"}
        state = build_state(sprays | zombrex, self.every - sprays - zombrex, [], {}, "Chuck", {})   # all found: the lines go
        self.assertEqual(next(zone for zone in state["zones"] if zone["id"] == "royal_flush")["notes"], [])

    def test_what_each_missing_gate_holds_back(self):
        from ..Locations import location_table
        state = build_state(set(), self.every, [CASE_GATE_ITEMS[2]], {"case_gate_items": True}, "Chuck", {})
        rows = {row["case"]: row for row in state["gate_rows"]}
        self.assertTrue(rows[2]["got"]); self.assertEqual(rows[2]["waiting"], 0)
        self.assertEqual(state["next_gate"], 3)
        # each closed gate counts the checks of its own case
        for case in (3, 4, 5, 6):
            own = sum(1 for data in location_table.values() if data.code in self.every and data.band == case)
            self.assertEqual(rows[case]["waiting"], own)
        self.assertTrue(rows[3]["waiting"] > 0)
        # found checks stop counting, and with gates off nothing waits
        off = build_state(set(), self.every, [], {"case_gate_items": False}, "Chuck", {})
        self.assertEqual(off["next_gate"], None); self.assertEqual(sum(row["waiting"] for row in off["gate_rows"]), 0)

    def test_cards_and_moves_are_not_listed(self):
        state = build_state(set(), self.every, ["Move: DDT", "Combo Card: Molotov"], {}, "Chuck", {})
        self.assertNotIn("cards", state); self.assertNotIn("moves", state)

    def test_no_gates_means_nothing_locked(self):
        state = build_state(set(), self.every, [], {"case_gate_items": False}, "Chuck", {})
        self.assertTrue(all(check["state"] == "open" for check in self.checks(state).values()))

    def test_only_this_games_checks_and_counters(self):
        kills = {data.code for data in location_table.values() if data.category == "kills" and data.index <= 3}
        state = build_state({min(kills)}, (kills - {min(kills)}) | {self.esther.code}, [], {}, "Chuck", {})
        self.assertEqual(state["total"], 4)
        self.assertEqual(state["counters"], [{"label": "Kill milestones", "got": 1, "total": 3}])
        self.assertEqual(list(self.checks(state)), ["Rescue Esther Alwin"])

    def test_live_file(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(read_live(folder), {})
            with open(os.path.join(folder, LIVE_FILE), "w", encoding="utf-8") as f:
                f.write("health 7\nslots 6\nattack 3\nspeed 2\nthrow 2\narea LEVEL_FORTUNE_EXTERIOR\npos -300.5 20\n")
            live = read_live(folder)
            self.assertEqual(stats_of(live), {"health": 7, "slots": 6, "attack": 3, "speed": 2, "throw": 2})
            self.assertEqual(area_of(live), "platinum_strip")
            self.assertEqual(read_live(folder, now=time.time() + 60), {})   # stale: the game is closed
        self.assertEqual(area_of({"area": "LEVEL_ROYAL_FLUSH"}), "royal_flush")
        self.assertEqual(area_of({"area": "LEVEL_FOOD_BARN", "pos": "-50 -130"}), "slot_ranch")
        self.assertIsNone(area_of({"area": "LEVEL_MAIN_MENU"}))
        # with no level name, the nearest known place decides
        from ..Data import SPRAY_POSTER_PLACES
        for zone, x, _y, z in SPRAY_POSTER_PLACES:
            self.assertEqual(area_of({"pos": f"{x + 5} {z - 5}"}), zone)
        self.assertEqual(area_of({"pos": "9.1 23.7"}), "safe_house")
        self.assertIsNone(area_of({"pos": "9000 9000"}))

    def test_posters_sprayed_per_area(self):
        from ..Data import SPRAY_POSTER_PLACES
        royal = [i for i, place in enumerate(SPRAY_POSTER_PLACES) if place[0] == "royal_flush"]
        def notes(live):
            state = build_state(set(), self.every, [], {}, "Chuck", live)
            return next(zone for zone in state["zones"] if zone["id"] == "royal_flush")["notes"]
        self.assertTrue(any(n.startswith("4 Zombrex posters to spray here") for n in notes({})))            # nothing known
        self.assertTrue(any(n.startswith("0 of 4 Zombrex posters sprayed here") for n in notes({"sprayed": "-"})))
        two = ",".join(str(i) for i in royal[:2])
        self.assertTrue(any(n.startswith("2 of 4 Zombrex posters sprayed here") for n in notes({"sprayed": two})))
        everything = ",".join(str(i) for i in royal)
        self.assertFalse(any("Zombrex poster" in n for n in notes({"sprayed": everything})))               # all done: the line goes
        self.assertIsNone(stats_of({"health": "7"}))


class TestTrackerServer(unittest.TestCase):
    def test_serves_the_page_and_only_the_page(self):
        server = TrackerServer()
        self.assertTrue(server.start(preferred=18472))
        try:
            server.set_state({"connected": False})
            self.assertEqual(json.load(urllib.request.urlopen(server.url + "state.json")), {"connected": False})
            self.assertIn(b"Dead Rising 2 Tracker", urllib.request.urlopen(server.url).read())
            self.assertEqual(urllib.request.urlopen(server.url + "map.jpg").read()[:2], b"\xff\xd8")
            self.assertEqual(urllib.request.urlopen(server.url + "chuck.png").read()[:4], b"\x89PNG")
            for path in ("logo.png", "Client.py", "../Client.py", "tracker/index.html"):
                with self.assertRaises(urllib.error.HTTPError):
                    urllib.request.urlopen(server.url + path)
        finally:
            server.stop()


class TestLevelLine(unittest.TestCase):
    def test_level_name_places_chuck(self) -> None:
        from ..Tracker import area_of
        self.assertEqual(area_of({"level": "safehouse", "pos": "-205.0 38.0"}), "safe_house")
        self.assertEqual(area_of({"level": "royal_flush"}), "royal_flush")
        self.assertEqual(area_of({"level": "something_new"}), None)


class TestActivityFeed(unittest.TestCase):
    def test_entries_and_directions(self) -> None:
        from ..Tracker import FEED_LENGTH, build_state, feed_item_entry, feed_text_entry, item_kind
        self.assertEqual([item_kind(f) for f in (0, 1, 2, 4, 5)], ["filler", "progression", "useful", "trap", "progression"])
        got = feed_item_entry("Ann", "Chuck", "Case 2 Missions", "Ann's chest", 1, False, True, 1.0)
        sent = feed_item_entry("Chuck", "Ann", "Hookshot", "Case 1-1", 1, True, False, 2.0)
        own = feed_item_entry("Chuck", "Chuck", "$1,000", "Reach Level 2", 0, True, True, 3.0)
        other = feed_item_entry("Ann", "Bob", "Bow", "Bob's chest", 2, False, False, 4.0)
        self.assertEqual([got["dir"], sent["dir"], own["dir"], other["dir"]], ["in", "out", "self", "other"])
        feed = [got, sent, own, other, feed_text_entry("chat", "Ann: hi", 5.0)] * 30
        state = build_state(set(), set(), [], {}, "Chuck", {}, feed)
        self.assertEqual(len(state["feed"]), FEED_LENGTH)
        self.assertEqual(state["feed"][-1]["type"], "chat")   # the newest are the ones kept


class TestProgressiveGatesOnTracker(unittest.TestCase):
    def test_copies_open_cases_in_order(self):
        from ..Tracker import build_state
        state = build_state(set(), set(), ["Progressive Case Gate", "$1,000", "Progressive Case Gate"],
                            {"case_gate_items": True}, "Chuck", {})
        got = {row["case"]: row["got"] for row in state["gate_rows"]}
        self.assertEqual(got, {2: True, 3: True, 4: False, 5: False, 6: False, 7: False})
        old = build_state(set(), set(), ["Case 2 Missions"], {"case_gate_items": True}, "Chuck", {})
        self.assertTrue({row["case"]: row["got"] for row in old["gate_rows"]}[2])   # seeds from before still show


class TestTrackerShowsTheSeedsPrices(unittest.TestCase):
    def test_prices_from_slot_data(self):
        from ..Data import basket_prices, PAWNSHOP_BOXES
        from ..Locations import location_table
        from ..Tracker import build_state
        name = PAWNSHOP_BOXES[0][1]
        code = location_table[name].code
        cheap = basket_prices(25)
        state = build_state(set(), {code}, [], {"gift_basket_prices": cheap}, "Chuck", {})
        text = repr(state)
        self.assertIn(f"${cheap[0]:,}", text)
        self.assertNotIn(f"${PAWNSHOP_BOXES[0][-1]:,}", text)


class TestTrackerSaviorGoal(unittest.TestCase):
    def test_savior_shows_progress(self):
        from ..Locations import location_table
        from ..Tracker import build_state
        survivors = [d.code for d in location_table.values() if d.category == "survivor"][:3]
        state = build_state(set(survivors[:2]), {survivors[2]}, [], {"goal": 2, "survivors_needed": 30}, "Chuck", {})
        self.assertEqual(state["goal"], "Savior (2 of 30 rescued)")
        self.assertEqual(build_state(set(), set(), [], {"goal": 1}, "Chuck", {})["goal"], "Overtime")


class TestTrackerAreaKeys(unittest.TestCase):
    def test_locked_zone_counts_its_checks(self):
        from ..Locations import location_table
        from ..Tracker import build_state
        code = location_table["Rescue Jacob Skinner"].code   # in the Atlantica Casino
        state = build_state(set(), {code}, [], {"area_keys": True}, "Chuck", {})
        zone = next(z for z in state["zones"] if z["id"] == "atlantica")
        self.assertEqual(zone["checks"], [])
        self.assertEqual(zone["hidden"], 1)
        self.assertIn("Locked until the Atlantica Casino Key arrives", zone["notes"])
        state = build_state(set(), {code}, ["Atlantica Casino Key"], {"area_keys": True}, "Chuck", {})
        zone = next(z for z in state["zones"] if z["id"] == "atlantica")
        self.assertEqual(zone["checks"], [])                       # its key is in, but the streets are still locked
        self.assertIn("Locked: the way in is through an area that is still locked", zone["notes"])
        from ..Data import AREA_KEY_NAMES   # with every key, his zone and his case (Case 4) are open
        state = build_state(set(), {code}, list(AREA_KEY_NAMES), {"area_keys": True}, "Chuck", {})
        zone = next(z for z in state["zones"] if z["id"] == "atlantica")
        self.assertEqual(len(zone["checks"]), 1)
        self.assertIn({"name": "Fortune City Key", "have": True}, state["keys"])
        self.assertEqual(len(state["keys"]), 8)

    def test_check_reaching_past_its_zone(self):
        # Camille is listed in Royal Flush, but her mission is on the hotel roof: hidden until South Plaza opens.
        from ..Locations import location_table
        from ..Tracker import build_state
        code = location_table["Rescue Camille Payne"].code
        from ..Data import AREA_KEY_NAMES
        keys = [key for key in AREA_KEY_NAMES if key != "South Plaza Key"]
        state = build_state(set(), {code}, keys, {"area_keys": True}, "Chuck", {})
        names = [c["name"] for z in state["zones"] for c in z["checks"]]
        self.assertNotIn("Rescue Camille Payne", names)
        state = build_state(set(), {code}, list(AREA_KEY_NAMES), {"area_keys": True}, "Chuck", {})
        names = [c["name"] for z in state["zones"] for c in z["checks"]]
        self.assertIn("Rescue Camille Payne", names)

    def test_item_panel_lists_only_what_the_game_has(self):
        from ..Tracker import build_state
        state = build_state(set(), set(), ["Movie Poster Gate"], {"collectible_unlocks": {"poster": "Movie Poster Gate"}},
                            "Chuck", {})
        self.assertEqual(state["keys"], [])
        self.assertEqual(state["unlocks"], [{"name": "Movie Poster Gate", "have": True}])


class TestTrackerCollectibleGates(unittest.TestCase):
    def test_gated_checks_wait_for_their_gate(self):
        from ..Locations import location_table
        from ..Tracker import build_state
        poster = location_table["Movie Poster: Tenderizers"].code
        gift = location_table["Katey's Gift 1"].code
        slot = {"collectible_unlocks": {"poster": "Movie Poster Gate", "gift": "Katey's Gift Gate"}}
        state = build_state(set(), {poster, gift}, [], slot, "Chuck", {})
        zone = next(z for z in state["zones"] if z["id"] == "royal_flush")
        self.assertNotIn("Movie Poster: Tenderizers", [c["name"] for c in zone["checks"]])
        self.assertIn("Waiting for the Movie Poster Gate", zone["notes"])
        labels = [c["label"] for c in state["counters"]]
        self.assertIn("Katey's gifts (waiting for the Katey's Gift Gate)", labels)
        state = build_state(set(), {poster, gift}, ["Movie Poster Gate", "Katey's Gift Gate"], slot, "Chuck", {})
        zone = next(z for z in state["zones"] if z["id"] == "royal_flush")
        self.assertIn("Movie Poster: Tenderizers", [c["name"] for c in zone["checks"]])
        self.assertNotIn("Waiting for the Movie Poster Gate", zone["notes"])
        self.assertIn("Katey's gifts", [c["label"] for c in state["counters"]])

    def test_locked_area_shows_no_pickups(self):
        from ..Locations import location_table
        from ..Tracker import build_state
        missing = {data.code for name, data in location_table.items() if data.category in ("spray", "zombrex")}
        state = build_state(set(), missing, [], {"area_keys": True}, "Chuck", {})
        for zone in state["zones"]:
            if any(note.startswith("Locked") for note in zone["notes"]):
                self.assertFalse([n for n in zone["notes"] if "Zombrex" in n], zone["id"])


class TestTrackerCasesWaitForKeys(unittest.TestCase):
    def test_case_checks_hidden_until_its_areas_open(self):
        from ..Locations import location_table
        from ..Tracker import build_state
        case11 = location_table["Case 1-1: Big News"].code
        state = build_state(set(), {case11}, [], {"area_keys": True, "case_gate_items": True}, "Chuck", {})
        self.assertNotIn("Case 1-1: Big News", [c["name"] for z in state["zones"] for c in z["checks"]])
        self.assertEqual(state["key_waits"][0]["case"], 1)
        self.assertIn(state["key_waits"][0]["key"], ("South Plaza Key", "Americana Casino Key", "Fortune City Key"))
        state = build_state(set(), {case11}, ["South Plaza Key", "Americana Casino Key", "Fortune City Key"],
                            {"area_keys": True, "case_gate_items": True}, "Chuck", {})
        self.assertIn("Case 1-1: Big News", [c["name"] for z in state["zones"] for c in z["checks"]])
        self.assertNotIn(1, [w["case"] for w in state["key_waits"]])
        self.assertEqual(build_state(set(), {case11}, [], {}, "Chuck", {})["key_waits"], [])
