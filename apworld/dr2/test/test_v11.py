"""Added in 1.1: the Savior goal, the collectible unlocks and the gift basket price option."""
import unittest

from . import DR2TestBase
from ..Data import AREA_KEY_NAMES, COLLECTIBLE_UNLOCKS, PAWNSHOP_BOXES, RESCUED_EVENT, SAVIOR_SPARE, SURVIVOR_COUNT, _price_variants, basket_prices
from ..Locations import location_name_groups


class TestSaviorGoal(DR2TestBase):
    options = {"goal": "savior", "survivors_needed": 10, "include_survivors": False}

    def test_survivors_are_turned_on_and_counted(self):
        names = {loc.name for loc in self.multiworld.get_locations(self.player)}
        self.assertEqual(location_name_groups["Survivors"] - names, {"Rescue Madison Lainey"})   # forced on by the goal;
        # Madison is killed in the magicians' own introduction, so her check is never made
        events = [loc for loc in self.multiworld.get_locations(self.player) if loc.item and loc.item.name == RESCUED_EVENT]
        self.assertEqual(len(events), SURVIVOR_COUNT)
        self.assertIn("The Facts", names)                                          # a plain check with this goal
        self.assertNotIn("The Facts Complete", names)

    def test_logic_keeps_ten_rescues_spare(self):
        # Survivors can be lost for good, so logic wants ten more in reach than the goal asks for (10 here).
        state = self.multiworld.state.copy()
        self.assertFalse(self.multiworld.completion_condition[self.player](state))
        for _ in range(10 + SAVIOR_SPARE - 1):
            state.prog_items[self.player][RESCUED_EVENT] += 1
        self.assertFalse(self.multiworld.completion_condition[self.player](state))
        state.prog_items[self.player][RESCUED_EVENT] += 1
        self.assertTrue(self.multiworld.completion_condition[self.player](state))

    def test_slot_data(self):
        data = self.world.fill_slot_data()
        self.assertEqual((data["goal"], data["survivors_needed"]), (2, 10))


class TestCollectibleUnlocks(DR2TestBase):
    options = {"collectible_unlocks": True, "zombrex_poster_checks": 15}

    def test_each_category_waits_for_its_item(self):
        pool = [item.name for item in self.multiworld.itempool if item.player == self.player]
        for item in COLLECTIBLE_UNLOCKS.values():
            self.assertEqual(pool.count(item), 1, item)
        self.collect_all_but(list(COLLECTIBLE_UNLOCKS.values()))
        self.assertFalse(self.can_reach_location("Katey's Gift 1"))
        self.collect_by_name("Katey's Gift Gate")
        self.assertTrue(self.can_reach_location("Katey's Gift 1"))
        self.assertEqual(self.world.fill_slot_data()["collectible_unlocks"], COLLECTIBLE_UNLOCKS)


class TestCollectibleUnlocksOnlyForCategoriesInPlay(DR2TestBase):
    options = {"collectible_unlocks": True, "include_katey_gifts": False, "zombrex_poster_checks": 0}

    def test_no_unlock_for_a_category_that_is_off(self):
        pool = {item.name for item in self.multiworld.itempool if item.player == self.player}
        self.assertNotIn("Katey's Gift Gate", pool)
        self.assertNotIn("Zombrex Poster Gate", pool)
        self.assertIn("Movie Poster Gate", pool)


class TestCollectibleUnlocksOff(DR2TestBase):
    options = {"collectible_unlocks": False}

    def test_nothing_added(self):
        pool = {item.name for item in self.multiworld.itempool if item.player == self.player}
        self.assertFalse(pool & set(COLLECTIBLE_UNLOCKS.values()))
        self.assertEqual(self.world.fill_slot_data()["collectible_unlocks"], {})


class TestBasketPrices(DR2TestBase):
    options = {"gift_basket_prices": 25}

    def test_normal_is_unchanged_and_every_setting_stays_tellable(self):
        self.assertEqual(basket_prices(100), [row[-1] for row in PAWNSHOP_BOXES])
        for percent in range(10, 201, 5):
            prices = basket_prices(percent)
            variants = [v for p in prices for v in _price_variants(p)]
            for i, a in enumerate(variants):
                for b in variants[i + 1:]:
                    self.assertGreater(abs(a - b), 2, percent)   # the plugin accepts a price give or take $1
        self.assertEqual(self.world.fill_slot_data()["gift_basket_prices"], basket_prices(25))


class TestNewItemIds(DR2TestBase):
    def test_unlocks_come_after_every_older_item(self):
        from ..Items import item_name_to_id
        gate = item_name_to_id["Progressive Case Gate"]
        self.assertEqual([item_name_to_id[n] for n in COLLECTIBLE_UNLOCKS.values()], [gate + 1, gate + 2, gate + 3])


class TestPsychopathHunterGoal(DR2TestBase):
    options = {"goal": "psychopath_hunter", "psychopaths_needed": 3, "include_psychopaths": False}

    def test_psychopaths_are_turned_on_and_counted(self):
        from ..Data import DEFEATED_EVENT, PSYCHOPATHS
        events = [loc for loc in self.multiworld.get_locations(self.player) if loc.item and loc.item.name == DEFEATED_EVENT]
        self.assertEqual(len(events), len(PSYCHOPATHS) - 2)   # Ted and Bibi can be lost for good: never counted on
        gate = self.world.create_item("Progressive Case Gate")
        for name in ("Psychopath: Fresh Meat", "Psychopath: One Hit Wonder"):
            self.assertFalse(self.multiworld.get_location(name, self.player).item_rule(gate))
        state = self.multiworld.state.copy()
        state.prog_items[self.player][DEFEATED_EVENT] += 2
        self.assertFalse(self.multiworld.completion_condition[self.player](state))
        state.prog_items[self.player][DEFEATED_EVENT] += 1
        self.assertTrue(self.multiworld.completion_condition[self.player](state))
        self.assertEqual(self.world.fill_slot_data()["psychopaths_needed"], 3)


class TestAreaKeys(DR2TestBase):
    options = {"area_keys": True, "case_gate_items": False, "zombrex_poster_checks": 33, "zombrex_checks": 8,
               "collectible_unlocks": False}

    def test_keys_in_pool_and_gates_turned_on(self):
        from ..Data import AREA_KEY_NAMES
        pool = [item.name for item in self.multiworld.itempool if item.player == self.player]
        for key in AREA_KEY_NAMES:
            self.assertEqual(pool.count(key), 1, key)
        self.assertTrue(self.world.options.case_gate_items)
        self.assertTrue(self.world.fill_slot_data()["area_keys"])

    def test_checks_wait_for_their_area(self):
        self.collect_all_but(["Yucatan Casino Key"])
        self.assertFalse(self.can_reach_location("Movie Poster: Freedom Bear"))
        self.assertTrue(self.can_reach_location("Movie Poster: Tenderizers"))
        self.assertFalse(self.can_reach_location("Zombrex Poster Sprayed 33"))
        self.assertTrue(self.can_reach_location("Zombrex Poster Sprayed 19"))

    def test_baskets_wait_for_their_shop(self):
        self.collect_all_but(["Palisades Mall Key"])
        self.assertFalse(self.can_reach_location("Palisades Mall Pawnshop Gift Basket 1"))
        self.assertTrue(self.can_reach_location("Silver Strip Pawnshop Gift Basket 1"))

    def test_case_1_waits_for_its_early_keys(self):
        from ..Data import EARLY_AREA_KEYS
        self.assertEqual(dict(self.multiworld.local_early_items[self.player]), {k: 1 for k in EARLY_AREA_KEYS})
        self.collect_all_but(["South Plaza Key"])
        self.assertFalse(self.can_reach_region("Case 1"))

    def test_posters_wait_for_case_1(self):
        # Movie posters open after Case 1-1, and Case 1 waits for its keys: a poster must never hold one of them.
        self.collect_all_but(["South Plaza Key"])
        self.assertFalse(self.can_reach_location("Movie Poster: Tenderizers"))
        poster = self.multiworld.get_location("Movie Poster: Tenderizers", self.player)
        self.assertEqual(poster.parent_region.name, "Case 1")

    def test_areas_join_through_other_areas(self):
        from ..Data import open_areas
        # No street key: Slot Ranch -> Yucatan -> Palisades -> Atlantica still gets there.
        self.assertIn("atlantica", open_areas(["Slot Ranch Key", "Yucatan Casino Key", "Palisades Mall Key",
                                                "Atlantica Casino Key"]))
        self.assertNotIn("atlantica", open_areas(["Atlantica Casino Key"]))
        # Only ways open from the start: the Arena and South Plaza are reached from the street (the story keeps the
        # Arena's other doors hidden until Case 1-3), South Plaza only with all of Case 1's keys, and nothing is
        # reached through the Underground.
        self.assertNotIn("arena", open_areas(["Americana Casino Key"]))
        self.assertIn("arena", open_areas(["Fortune City Key"]))               # the Arena has no key of its own
        self.assertNotIn("south_plaza", open_areas(["Fortune City Key", "South Plaza Key"]))
        self.assertIn("south_plaza", open_areas(["Fortune City Key", "South Plaza Key", "Americana Casino Key"]))
        self.assertNotIn("yucatan", open_areas(["Underground Key", "Yucatan Casino Key"]))
        self.assertEqual(open_areas([]), {"safe_house", "royal_flush"})

    def test_cases_wait_for_their_keys(self):
        self.collect_all_but(["Slot Ranch Key"])
        self.assertTrue(self.can_reach_region("Case 2"))
        self.assertFalse(self.can_reach_region("Case 3"))


class TestAreaKeysWithFewEarlyChecks(DR2TestBase):
    # Nothing comes before Case 1 here, so its two keys are given at the start instead of placed early.
    options = {"area_keys": True, "collectible_unlocks": False, "kill_milestones": 0, "zombrex_checks": 0,
               "zombrex_poster_checks": 0, "include_katey_gifts": False, "level_checks": 0}

    def test_case_1_keys_given_at_start(self):
        from ..Data import EARLY_AREA_KEYS
        start = {item.name for item in self.multiworld.precollected_items[self.player]}
        pool = [item.name for item in self.multiworld.itempool if item.player == self.player]
        for key in EARLY_AREA_KEYS:
            self.assertIn(key, start)
            self.assertNotIn(key, pool)
        self.assertFalse(self.multiworld.local_early_items[self.player])
        self.assertTrue(self.can_reach_region("Case 1"))


class TestAreaKeysOff(DR2TestBase):
    def test_no_keys(self):
        from ..Data import AREA_KEY_NAMES
        pool = {item.name for item in self.multiworld.itempool if item.player == self.player}
        self.assertFalse(pool & set(AREA_KEY_NAMES))


class TestSaviorWithAreaKeys(DR2TestBase):
    options = {"goal": "savior", "area_keys": True, "survivors_needed": 20}

    def test_rescue_counts_only_where_the_survivor_can_be_reached(self):
        # Each "(Rescued)" event has the same rule as its survivor's check.
        self.collect_all_but(["Atlantica Casino Key"])
        for location in self.multiworld.get_locations(self.player):
            if location.name.endswith(" (Rescued)"):
                check = location.name[:-len(" (Rescued)")]
                self.assertEqual(self.can_reach_location(location.name), self.can_reach_location(check), check)


class TestGiftsWithAreaKeys(DR2TestBase):
    options = {"area_keys": True, "collectible_unlocks": False}

    def test_gifts_count_from_case_1_and_hold_no_key(self):
        key = self.world.create_item("South Plaza Key")
        self.assertFalse(self.multiworld.get_location("Katey's Gift 1", self.player).item_rule(key))
        self.assertEqual(self.multiworld.get_location("Katey's Gift 1", self.player).parent_region.name, "Case 1")


class TestHunterWithAreaKeysKeepsMissions(DR2TestBase):
    # A psychopath's mission could run out while his area is still locked: with area keys the goal keeps them all.
    options = {"goal": "psychopath_hunter", "area_keys": True, "survivors_never_expire": False}

    def test_never_expire_is_turned_on(self):
        self.assertTrue(self.world.options.survivors_never_expire)
        self.assertTrue(self.world.fill_slot_data()["survivors_never_expire"])


class TestSaviorWithAreaKeysKeepsMissions(DR2TestBase):
    options = {"goal": "savior", "area_keys": True, "survivors_never_expire": False}

    def test_never_expire_is_turned_on(self):
        self.assertTrue(self.world.options.survivors_never_expire)


class TestHunterWithoutAreaKeysKeepsTheChoice(DR2TestBase):
    options = {"goal": "psychopath_hunter", "survivors_never_expire": False}

    def test_never_expire_stays_off(self):
        self.assertFalse(self.world.options.survivors_never_expire)


class TestZombrexFinds(DR2TestBase):
    options = {"zombrex_checks": 8}

    def test_only_seven_and_late_ones_safe(self):
        self.assertEqual(self.world.options.zombrex_checks.value, 7)
        names = {loc.name for loc in self.multiworld.get_locations(self.player)}
        self.assertIn("Zombrex Found 7", names)
        self.assertNotIn("Zombrex Found 8", names)
        gate = self.world.create_item("Progressive Case Gate")
        self.assertFalse(self.multiworld.get_location("Zombrex Found 7", self.player).item_rule(gate))
        self.assertEqual(self.multiworld.get_location("Zombrex Found 6", self.player).parent_region.name, "Case 4")


class TestCase1NeedsTheStreets(DR2TestBase):
    options = {"area_keys": True}

    def test_case_1_waits_for_the_fortune_city_key(self):
        self.collect_all_but(["Fortune City Key"])
        self.assertFalse(self.can_reach_region("Case 1"))
        self.assertFalse(self.can_reach_location("Rescue Lenny Mooney"))   # found in the Yucatan, through the streets


class TestSeedFolderPerSlot(unittest.TestCase):
    """The plugin's folder for a multiworld is named after seed and slot; a 1.0 folder (seed alone) is renamed once."""

    def test_old_folder_is_taken_over_once(self):
        import os
        import tempfile
        import types
        try:
            from ..Client import DR2Context, SEEDS_DIR
        except ImportError:   # the client's own imports (kivy and friends) are not there in every test run
            self.skipTest("the client cannot be loaded here")
        with tempfile.TemporaryDirectory() as game:
            old = os.path.join(game, SEEDS_DIR, "SEED9")
            os.makedirs(old)
            open(os.path.join(old, "dr2_ap_state.txt"), "w").write("ap_index 12\n")
            ctx = types.SimpleNamespace(game_dir=game, room_seed="SEED9", slot=2)
            ctx.saves_key = lambda: DR2Context.saves_key(ctx)
            self.assertTrue(DR2Context.seed_folder_ready(ctx))
            self.assertEqual(DR2Context.seed_path(ctx, "dr2_ap_state.txt"), os.path.join(game, SEEDS_DIR, "SEED9_2", "dr2_ap_state.txt"))
            self.assertEqual(open(DR2Context.seed_path(ctx, "dr2_ap_state.txt")).read(), "ap_index 12\n")
            self.assertFalse(os.path.exists(old))
            # a second slot of the same multiworld gets a folder of its own, and the first one's is left alone
            other = types.SimpleNamespace(game_dir=game, room_seed="SEED9", slot=3)
            other.saves_key = lambda: DR2Context.saves_key(other)
            os.makedirs(old)
            self.assertTrue(DR2Context.seed_folder_ready(other))
            self.assertTrue(os.path.isdir(os.path.join(game, SEEDS_DIR, "SEED9_3")))
            self.assertTrue(os.path.isfile(os.path.join(game, SEEDS_DIR, "SEED9_2", "dr2_ap_state.txt")))


class TestClientSmallThings(unittest.TestCase):
    """Found in the fifth review: old deaths, a 1.0 multiworld's basket prices, and a second game folder."""

    def setUp(self):
        try:
            from .. import Client
        except ImportError:   # the client's own imports (kivy and friends) are not there in every test run
            self.skipTest("the client cannot be loaded here")
        self.Client = Client

    def test_only_a_fresh_death_is_sent_and_only_once(self):
        import asyncio
        import os
        import tempfile
        import time
        import types
        Client = self.Client
        with tempfile.TemporaryDirectory() as game:
            sent = []
            ctx = types.SimpleNamespace(tags={"DeathLink"}, player_names={1: "Chuck"}, slot=1)
            ctx.path = lambda name: os.path.join(game, name)

            async def send_death(text):
                sent.append(text)
            ctx.send_death = send_death
            deaths = os.path.join(game, Client.DEATHS_FILE)
            open(deaths, "w").write("died\ndied\ndied\n")        # three deaths while the server was away
            old = time.time() - 20 * 60
            os.utime(deaths, (old, old))
            asyncio.run(Client.DR2Context.send_deaths(ctx))
            self.assertEqual(sent, [])
            self.assertFalse(os.path.exists(deaths))
            open(deaths, "w").write("died\n")                    # one just now
            asyncio.run(Client.DR2Context.send_deaths(ctx))
            self.assertEqual(len(sent), 1)
            asyncio.run(Client.DR2Context.send_deaths(ctx))       # nothing new: nothing sent
            self.assertEqual(len(sent), 1)

    def test_a_1_0_multiworld_gets_the_normal_basket_prices(self):
        import types
        Client = self.Client
        ctx = types.SimpleNamespace(server=object(), slot=1, slot_data={"goal": 0})
        self.assertEqual(Client.DR2Context.wanted_prices(ctx), basket_prices())
        ctx.slot_data = {"goal": 0, "gift_basket_prices": basket_prices(50)}
        self.assertEqual(Client.DR2Context.wanted_prices(ctx), basket_prices(50))
        ctx.slot_data = {}                                        # not told yet: any prices do
        self.assertIsNone(Client.DR2Context.wanted_prices(ctx))
        ctx.slot_data, ctx.slot = {"goal": 0}, None               # not connected
        self.assertIsNone(Client.DR2Context.wanted_prices(ctx))

    def test_a_second_game_folder_has_its_old_seed_folder_renamed_too(self):
        import os
        import tempfile
        import types
        Client = self.Client
        with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
            ctx = types.SimpleNamespace(game_dir=first, room_seed="SEED9", slot=2)
            ctx.saves_key = lambda: Client.DR2Context.saves_key(ctx)
            self.assertTrue(Client.DR2Context.seed_folder_ready(ctx))
            os.makedirs(os.path.join(second, Client.SEEDS_DIR, "SEED9"))
            ctx.game_dir = second                                 # /gamedir to another copy of the game
            self.assertTrue(Client.DR2Context.seed_folder_ready(ctx))
            self.assertTrue(os.path.isdir(os.path.join(second, Client.SEEDS_DIR, "SEED9_2")))
            self.assertFalse(os.path.exists(os.path.join(second, Client.SEEDS_DIR, "SEED9")))


class TestAreaKeysWithExclusions(DR2TestBase):
    # With the first levels excluded nothing before Case 1 may hold a key (kills never do): its keys come at the start.
    options = {"area_keys": True, "exclude_locations": ["Reach Level 2", "Reach Level 3", "Reach Level 4",
               "Reach Level 5"]}

    def test_case_1_keys_given_at_start(self):
        from ..Data import EARLY_AREA_KEYS
        start = {item.name for item in self.multiworld.precollected_items[self.player]}
        self.assertTrue(set(EARLY_AREA_KEYS) <= start)



class TestKillChecksHoldNoAreaKeys(DR2TestBase):
    # Hundreds of kills while stuck in the first areas is not a fair ask: a kill check never holds an area key.
    options = {"area_keys": True, "kill_milestones": 6}

    def test_no_key_on_a_kill_check(self):
        key, gate = self.world.create_item("Palisades Mall Key"), self.world.create_item("Progressive Case Gate")
        for location in self.multiworld.get_locations(self.player):
            if location.name.startswith("Kill "):
                self.assertFalse(location.item_rule(key), location.name)
                self.assertTrue(location.item_rule(gate), location.name)
                self.assertNotIn(location.item.name if location.item else "", AREA_KEY_NAMES)

    def test_kill_checks_stop_at_1000(self):
        names = [location.name for location in self.multiworld.get_locations(self.player) if location.name.startswith("Kill ")]
        self.assertEqual(len(names), 6)
        self.assertEqual(sorted(names), sorted(f"Kill {n} Zombies" for n in (50, 100, 200, 400, 500, 666)))

    def test_case_1_keys_wait_on_the_first_levels(self):
        from ..Data import EARLY_AREA_KEYS
        start = {item.name for item in self.multiworld.precollected_items[self.player]}
        self.assertFalse(set(EARLY_AREA_KEYS) & start)
        for level in range(2, 6):
            self.assertEqual(self.multiworld.get_location(f"Reach Level {level}", self.player).parent_region.name,
                             self.multiworld.get_location("Zombrex Found 1", self.player).parent_region.name)


class TestHighLevelsHoldNoAreaKeys(DR2TestBase):
    options = {"area_keys": True, "level_checks": 25}

    def test_levels(self):
        key, gate = self.world.create_item("Palisades Mall Key"), self.world.create_item("Progressive Case Gate")
        for level in range(2, 26):
            location = self.multiworld.get_location(f"Reach Level {level}", self.player)
            self.assertEqual(location.item_rule(key), level <= 14, location.name)
            self.assertTrue(location.item_rule(gate), location.name)

