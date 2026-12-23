import os
import unittest
from . import DR2TestBase
from ..Data import CASE_GATE_ITEMS


class TestDefaults(DR2TestBase):
    """Default options: The Facts goal, case gates on."""


class TestOvertimeEverything(DR2TestBase):
    options = {"goal": "overtime", "case_gate_items": True, "kill_milestones": 6, "level_checks": 25, "zombrex_checks": 8,
               "trap_percentage": 100}

    def test_the_facts_is_a_check_that_holds_nothing_needed(self) -> None:
        needed = self.world.create_item("Progressive Case Gate")
        self.assertFalse(self.multiworld.get_location("The Facts", self.player).item_rule(needed))


class TestMinimal(DR2TestBase):
    options = {"include_psychopaths": False, "include_survivors": False, "kill_milestones": 0, "level_checks": 0,
               "zombrex_checks": 0, "include_katey_gifts": False, "include_movie_posters": False,
               "case_gate_items": True}


class TestCaseGates(DR2TestBase):
    options = {"case_gate_items": True}

    def test_each_copy_opens_the_next_case(self):
        from ..Data import GATE_COUNT, PROGRESSIVE_GATE
        gates = [item for item in self.multiworld.itempool if item.player == self.player and item.name == PROGRESSIVE_GATE]
        self.assertEqual(len(gates), GATE_COUNT)                                  # six copies, no named gates
        self.assertFalse([i for i in self.multiworld.itempool if i.player == self.player and i.name in CASE_GATE_ITEMS.values()])
        self.collect_all_but([PROGRESSIVE_GATE])
        self.assertTrue(self.can_reach_location("Case 1-4: Alliance"))
        self.assertTrue(self.can_reach_location("Rescue Esther Alwin"))          # Case 1 stretch of the clock
        self.assertFalse(self.can_reach_location("Case 2-1: Sign of Life"))
        self.assertFalse(self.can_reach_location("Rescue Sven Blaaborg"))        # opens during Case 2
        self.collect(gates[0])                                                    # any copy opens Case 2
        self.assertTrue(self.can_reach_location("Case 2-2: Ticket to Ride"))
        self.assertFalse(self.can_reach_location("Case 3-1: Boom Town"))
        self.collect(gates[1])
        self.assertTrue(self.can_reach_location("Case 3-2: Run for the Money"))
        self.assertFalse(self.can_reach_location("Case 4-1: The Source"))
        self.assertFalse(self.can_reach_location("The Facts Complete"))
        for gate in gates[2:]:
            self.collect(gate)
        self.assertTrue(self.can_reach_location("The Facts Complete"))

    def test_counted_checks_never_wait_for_a_case(self):
        self.collect_all_but(list(CASE_GATE_ITEMS.values()))
        self.assertTrue(self.can_reach_location("Kill 666 Zombies"))
        self.assertTrue(self.can_reach_location("Reach Level 5"))
        self.assertTrue(self.can_reach_location("Zombrex Found 1"))


class TestNoGates(DR2TestBase):
    options = {"case_gate_items": False}

    def test_no_gate_items_in_pool(self):
        names = {item.name for item in self.multiworld.itempool}
        self.assertFalse(names & set(CASE_GATE_ITEMS.values()))
        self.assertTrue(self.can_reach_location("Case 7-3: What Lies Beneath"))


class TestClassification(DR2TestBase):
    def test_progression_list_matches_the_item_table(self):
        from BaseClasses import ItemClassification
        from ..Data import PROGRESSION_ITEMS, UPGRADE_ITEMS
        from ..Items import item_table
        marked = {name for name, data in item_table.items() if data.classification == ItemClassification.progression}
        self.assertEqual(marked, set(PROGRESSION_ITEMS))
        self.assertFalse(set(UPGRADE_ITEMS) & marked)   # stat upgrades are useful, not progression
        self.assertTrue(all(item_table[name].classification == ItemClassification.useful for name in UPGRADE_ITEMS))


class TestUpgradesFitSmallGames(DR2TestBase):
    """With very few checks there is not room for every upgrade; generation still works and spreads what fits."""
    options = {"include_psychopaths": False, "include_survivors": False, "kill_milestones": 1, "level_checks": 5,
               "zombrex_checks": 0, "zombrex_poster_checks": 0, "case_gate_items": False}

    def test_generates_and_fills_every_location(self):
        from ..Data import UPGRADE_ITEMS
        pool = [item.name for item in self.multiworld.itempool]
        self.assertEqual(len(pool), len(self.multiworld.get_locations(self.player)) - 1)   # the goal holds its own event
        upgrades = [name for name in pool if name in UPGRADE_ITEMS]
        self.assertTrue(upgrades)
        counts = [upgrades.count(name) for name in UPGRADE_ITEMS]
        self.assertGreaterEqual(min(counts), 1)   # some of each, not all of one


class TestLevelUpStatsOption(DR2TestBase):
    options = {"level_up_stats": True}

    def test_slot_data_says_so(self):
        self.assertTrue(self.world.fill_slot_data()["level_up_stats"])


class TestItemIdsNeverMove(DR2TestBase):
    def test_ids_that_were_already_given_out_are_unchanged(self):
        from ..Data import BASE_ID
        from ..Items import item_name_to_id
        # Fixed when these items first shipped; a change here would break every existing multiworld.
        self.assertEqual(item_name_to_id["Case 2 Missions"], BASE_ID)
        first_upgrade = item_name_to_id["Health Upgrade"]
        self.assertEqual(item_name_to_id["Inventory Slot"], first_upgrade + 1)
        self.assertEqual(item_name_to_id["Attack Upgrade"], first_upgrade + 2)
        self.assertEqual(first_upgrade - item_name_to_id["Combo Card: Drill Bucket"], 80)   # the block kept for cards and keys
        self.assertEqual(len(set(item_name_to_id.values())), len(item_name_to_id))


class TestCardsAndMovesAsItems(DR2TestBase):
    options = {"combo_cards_as_items": True, "moves_as_items": True}

    def test_every_card_and_move_is_in_the_pool_once(self):
        from ..Data import COMBO_CARD_ITEMS, MOVE_ITEMS
        pool = [item.name for item in self.multiworld.itempool]
        for name in list(COMBO_CARD_ITEMS) + list(MOVE_ITEMS):
            self.assertEqual(pool.count(name), 1, name)
        self.assertEqual(len(COMBO_CARD_ITEMS), 50)
        self.assertEqual(len(MOVE_ITEMS), 15)


class TestCardsAndMovesOffByDefault(DR2TestBase):
    def test_none_in_the_pool(self):
        from ..Data import COMBO_CARD_ITEMS, MOVE_ITEMS
        pool = {item.name for item in self.multiworld.itempool}
        self.assertFalse(pool & (set(COMBO_CARD_ITEMS) | set(MOVE_ITEMS)))



class TestLargerMoney(DR2TestBase):
    def test_larger_sums_are_fillers_with_ids_after_the_moves(self) -> None:
        from ..Items import item_table
        from BaseClasses import ItemClassification
        last_move = max(item_table[name].code for name in item_table if name.startswith("Move: "))
        for offset, name in enumerate(("$30,000", "$60,000", "$90,000"), start=1):
            self.assertEqual(item_table[name].classification, ItemClassification.filler)
            self.assertEqual(item_table[name].code, last_move + offset)
        self.assertEqual(self.world.item_name_groups["Filler"] >= {"$30,000", "$60,000", "$90,000"}, True)


class TestNothingNeededSitsOnASurvivor(DR2TestBase):
    options = {"case_gate_items": True, "kill_milestones": 3, "level_checks": 5}

    def test_survivor_checks_never_hold_progression(self) -> None:
        survivors = [loc for loc in self.multiworld.get_locations(self.player) if loc.name.startswith("Rescue ")]
        self.assertTrue(len(survivors) > 30)
        needed, spare = self.world.create_item("Case 2 Missions"), self.world.create_item("$1,000")
        for loc in survivors:
            self.assertFalse(loc.item_rule(needed), f"{loc.name} would take an item a run needs")
            self.assertTrue(loc.item_rule(spare))

    def test_the_checks_that_end_case_7_never_hold_progression(self) -> None:
        # Katey's gifts end with Case 7, so nothing a gift waits for (its gate, a key) may come out of those checks.
        needed, spare = self.world.create_item("Case 2 Missions"), self.world.create_item("$1,000")
        loc = self.multiworld.get_location("Case 7-3: What Lies Beneath", self.player)
        self.assertFalse(loc.item_rule(needed)); self.assertTrue(loc.item_rule(spare))
        self.assertTrue(self.multiworld.get_location("Case 7-2: The Only Lead", self.player).item_rule(needed))

    def test_gifts_never_hold_progression(self) -> None:
        # Katey stops taking gifts when Case 7 ends, so a gift given too late is gone for good.
        needed, spare = self.world.create_item("Case 2 Missions"), self.world.create_item("$1,000")
        for number in range(1, 12):
            loc = self.multiworld.get_location(f"Katey's Gift {number}", self.player)
            self.assertFalse(loc.item_rule(needed), loc.name)
            self.assertTrue(loc.item_rule(spare))


    def test_gift_boxes_never_hold_progression(self) -> None:
        from ..Data import PAWNSHOP_BOXES
        needed, spare = self.world.create_item("Case 2 Missions"), self.world.create_item("$1,000")
        self.assertEqual(len(PAWNSHOP_BOXES), 20)
        self.assertEqual(len({price for *_rest, price in PAWNSHOP_BOXES}), 20)
        for _zone, name, _prop, _item, price in PAWNSHOP_BOXES:
            self.assertTrue(24000 <= price <= 447000)
            loc = self.multiworld.get_location(name, self.player)
            self.assertFalse(loc.item_rule(needed), name)
            self.assertTrue(loc.item_rule(spare))



class TestEveryLevel(DR2TestBase):
    options = {"level_checks": 49}

    def test_all_levels_and_late_ones_hold_nothing_needed(self) -> None:
        needed = self.world.create_item("Case 2 Missions")
        for level in range(2, 51):
            loc = self.multiworld.get_location(f"Reach Level {level}", self.player)
            self.assertEqual(loc.item_rule(needed), level <= 26, loc.name)


class TestDroppedTrapsAreGone(DR2TestBase):
    options = {"trap_percentage": 100}

    def test_never_placed(self) -> None:
        names = {item.name for item in self.multiworld.itempool}
        self.assertFalse(names & {"Butterfingers Trap", "Sickness Trap"})


class TestFillerIsCashAndPP(DR2TestBase):
    def test_both_kinds_are_placed(self) -> None:
        names = [self.world.get_filler_item_name() for _ in range(400)]
        self.assertTrue(any(name.endswith(" PP") for name in names))
        self.assertTrue(any(name.startswith("$") for name in names))
        self.assertIn("$90,000", names)


class TestBetaDefaults(DR2TestBase):
    def test_defaults(self) -> None:
        o = self.world.options
        self.assertTrue(o.case_gate_items); self.assertTrue(self.world.fill_slot_data()["second_clock"])
        self.assertEqual(o.kill_milestones.value, 6); self.assertEqual(o.zombrex_poster_checks.value, 15)
        names = {loc.name for loc in self.multiworld.get_locations(self.player)}
        self.assertIn("Kill 666 Zombies", names); self.assertNotIn("Kill 1,500 Zombies", names)
        self.assertIn("Katey's Gift 11", names); self.assertIn("Zombrex Poster Sprayed 15", names)
        self.assertNotIn("Zombrex Poster Sprayed 16", names)

    def test_the_eleventh_gift_has_the_last_location_id(self) -> None:
        from ..Locations import location_name_to_id
        self.assertEqual(location_name_to_id["Katey's Gift 11"], max(location_name_to_id.values()))


class TestVehicleKeys(DR2TestBase):
    def test_three_keys_in_the_pool_and_no_maintenance_key_yet(self) -> None:
        names = [item.name for item in self.multiworld.itempool]
        for key in ("Sports Car Key", "SUV Key", "Chopper Key"):
            self.assertEqual(names.count(key), 1)
        self.assertNotIn("Maintenance Room Key", names)

    def test_keys_sit_in_the_block_kept_for_them(self) -> None:
        from ..Items import item_name_to_id
        from ..Data import RESERVED_COMBO_CARDS
        first_card = min(code for name, code in item_name_to_id.items() if name.startswith("Combo Card: "))
        self.assertEqual(item_name_to_id["Sports Car Key"], first_card + RESERVED_COMBO_CARDS)
        self.assertLess(item_name_to_id["Maintenance Room Key"], item_name_to_id["Health Upgrade"])


class TestOldOptionsIgnored(DR2TestBase):
    options = {"survivors_never_expire": False}

    def test_keys_still_placed_and_cases_still_kept(self) -> None:
        keys = [item.name for item in self.multiworld.itempool if item.name in ("Sports Car Key", "SUV Key", "Chopper Key")]
        self.assertEqual(len(keys), 3)
        self.assertTrue(self.world.fill_slot_data()["cases_never_expire"])

    def test_psychopaths_hold_nothing_needed_when_missions_expire(self) -> None:
        needed = self.world.create_item("Case 2 Missions")
        psychos = [loc for loc in self.multiworld.get_locations(self.player) if loc.address and "psychopath" ==
                   __import__("worlds.dr2.Locations", fromlist=["location_table"]).location_table[loc.name].category]
        self.assertTrue(psychos)
        self.assertFalse(any(loc.item_rule(needed) for loc in psychos))


class TestGiftBoxesOff(DR2TestBase):
    options = {"pawnshop_gift_boxes": False}

    def test_no_box_checks(self) -> None:
        names = [loc.name for loc in self.multiworld.get_locations(self.player)]
        self.assertFalse([n for n in names if "Gift Basket" in n])
        self.assertEqual(self.world.fill_slot_data()["pawnshop_gift_boxes"], 0)


class TestGiftBoxesOldNumber(DR2TestBase):
    options = {"pawnshop_gift_boxes": 20}   # an older YAML's number still means "on"

    def test_all_box_checks(self) -> None:
        names = [loc.name for loc in self.multiworld.get_locations(self.player)]
        self.assertEqual(len([n for n in names if "Gift Basket" in n]), 20)
        self.assertEqual(self.world.fill_slot_data()["pawnshop_gift_boxes"], 20)


class TestTedNeverHoldsProgression(DR2TestBase):
    def test_fresh_meat_and_level_default(self) -> None:
        needed, spare = self.world.create_item("Case 2 Missions"), self.world.create_item("$1,000")
        ted = self.multiworld.get_location("Psychopath: Fresh Meat", self.player)
        self.assertFalse(ted.item_rule(needed))
        self.assertTrue(ted.item_rule(spare))
        other = self.multiworld.get_location("Psychopath: Meet the Contestants", self.player)
        self.assertTrue(other.item_rule(needed))   # other psychopaths may still hold what a run needs
        levels = [loc for loc in self.multiworld.get_locations(self.player) if loc.name.startswith("Reach Level ")]
        self.assertEqual(len(levels), 20)


class TestReleaseFiles(unittest.TestCase):
    """The sample YAML and the manifest that ship with a release (a YAML that asks for an Archipelago version that
    is not out yet stops everyone from generating)."""
    root = os.path.join(os.path.dirname(__file__), "..", "..", "..")

    def test_sample_yaml_uses_only_real_options_at_their_defaults(self) -> None:
        import yaml
        from ..Options import DR2Options
        path = os.path.join(self.root, "release", "Dead Rising 2.yaml")
        if not os.path.isfile(path):
            self.skipTest("no release folder next to the apworld")
        with open(path, encoding="utf-8") as f:
            data = yaml.safe_load(f)
        self.assertNotIn("requires", data)                           # never lock players to one Archipelago version
        options = data["Dead Rising 2"]
        hints = DR2Options.type_hints
        self.assertFalse(set(options) - set(hints))                  # every key is an option the world has
        for key, value in options.items():
            option = hints[key]
            self.assertEqual(option.from_any(value).value, option.from_any(option.default).value, key)
        missing = {key for key in hints if key not in ("progression_balancing", "accessibility", "local_items",
                   "non_local_items", "start_inventory", "start_hints", "start_location_hints", "exclude_locations",
                   "priority_locations", "item_links", "start_inventory_from_pool", "plando_items")} - set(options)
        self.assertFalse(missing)                                    # and every game option is listed

    def test_manifest_asks_for_no_newer_archipelago_than_this_one(self) -> None:
        import json
        from Utils import tuplize_version, __version__
        with open(os.path.join(os.path.dirname(__file__), "..", "archipelago.json"), encoding="utf-8") as f:
            manifest = json.load(f)
        self.assertLessEqual(tuplize_version(manifest["minimum_ap_version"]), tuplize_version(__version__))
        self.assertRegex(manifest["world_version"], r"^\d+\.\d+\.\d+$")    # "major.minor.build", as Archipelago needs


class TestDroppedTrapIdsStayEmpty(DR2TestBase):
    def test_old_ids_do_not_move(self) -> None:
        from ..Items import item_name_to_id
        from ..Data import COMBO_CARD_ITEMS
        self.assertNotIn("Butterfingers Trap", item_name_to_id)
        self.assertNotIn("Sickness Trap", item_name_to_id)
        naked = item_name_to_id["Naked Trap"]
        self.assertEqual(item_name_to_id["Ambush Trap"], naked + 2)
        self.assertEqual(item_name_to_id["Wrong Number Trap"], naked + 3)
        self.assertEqual(item_name_to_id[next(iter(COMBO_CARD_ITEMS))], naked + 5)
