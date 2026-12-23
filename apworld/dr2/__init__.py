import logging
from typing import Any, Dict, List

from BaseClasses import CollectionState, ItemClassification, Region, Tutorial
from Options import OptionError
from worlds.AutoWorld import WebWorld, World
from worlds.LauncherComponents import Component, Type, components, icon_paths, launch_subprocess

from .Data import (GATE_COUNT, PROGRESSIVE_GATE, MAX_BOX_CHECKS, SAVIOR_SPARE, LAST_CHECKS, VEHICLE_KEYS, FILLER_CHOICES, AMBUSH_TRAP, FILLER_WEIGHTS, GAME_NAME, LAST_CASE,
                   NAKED_TRAP, THE_FACTS, WRONG_NUMBER_TRAP, ZOMBREX_IN_POOL,
                   ZOMBREX_ITEM, HEALTH_UPGRADE, INVENTORY_SLOT, ATTACK_UPGRADE, SPEED_UPGRADE, THROW_UPGRADE,
                   COMBO_CARD_ITEMS, MOVE_ITEMS, COLLECTIBLE_UNLOCKS, RESCUED_EVENT, DEFEATED_EVENT, basket_prices, HEAVY_BOOTS_TRAP,
                   AREA_KEYS, AREA_KEY_NAMES, EARLY_LEVELS, FIRST_LEVELS, AREAS, CASE_AREAS, EARLY_AREA_KEYS, FREE_ZOMBREX, LOSABLE_PSYCHOPATHS, NEVER_RESCUED, LOCATION_AREAS, MOVIE_POSTER_ZONES,
                   OPEN_ZOMBREX_FINDS, PAWNSHOP_BOXES, ZONE_AREAS, open_areas, sprays_in_reach)
from .Items import DR2Item, item_name_groups, item_name_to_id, item_table
from .Locations import psychopath_location, survivor_location, DR2Location, location_name_groups, location_name_to_id, location_table
from .Options import DR2Options, dr2_option_groups
from .TrackerData import LOCATION_ZONES

BOX_ZONES = {name: zone for zone, name, *_rest in PAWNSHOP_BOXES}   # a gift basket: its pawnshop's zone


def launch_client(*args: str) -> None:
    from .Client import launch
    launch_subprocess(launch, name="DR2Client", args=args)


def _client_icon() -> str:
    """The client's icon is icon.png beside this file. It is not kept in the repository, so it may be missing."""
    import pkgutil
    try:
        if pkgutil.get_data(__name__, "icon.png"):
            icon_paths["dr2_icon"] = f"ap:{__name__}/icon.png"
            return "dr2_icon"
    except Exception:
        pass
    return "icon"   # Archipelago's own


components.append(Component("Dead Rising 2 Client", func=launch_client, component_type=Type.CLIENT,
                            game_name=GAME_NAME, supports_uri=True, icon=_client_icon()))


class DR2Web(WebWorld):
    theme = "partyTime"
    setup_en = Tutorial(
        "Multiworld Setup Guide",
        "A guide to setting up Dead Rising 2 (PC, Steam) for Archipelago.",
        "English",
        "setup_en.md",
        "setup/en",
        ["DoctorSpechemen"],
    )
    tutorials = [setup_en]
    option_groups = dr2_option_groups


class DR2World(World):
    """
    Dead Rising 2: former motocross champion Chuck Greene has 72 hours to clear his name in zombie-overrun Fortune City
    and keep his daughter supplied with Zombrex. Cases, psychopaths, rescued survivors, Katey's gifts, movie posters,
    zombie kill milestones, level-ups and Zombrex finds are checks; cash, PP, Zombrex and traps arrive from other worlds.
    """
    game = GAME_NAME
    web = DR2Web()
    options_dataclass = DR2Options
    options: DR2Options
    topology_present = False

    item_name_to_id = item_name_to_id
    location_name_to_id = location_name_to_id
    item_name_groups = item_name_groups
    location_name_groups = location_name_groups

    required_client_version = (0, 5, 0)

    # ------------------------------------------------------------------ helpers

    def _location_enabled(self, data) -> bool:
        o = self.options
        cat = data.category
        if cat == "case":
            return True
        if cat == "psychopath":
            return bool(o.include_psychopaths)
        if cat == "survivor":
            return bool(o.include_survivors)
        if cat == "gift":
            return bool(o.include_katey_gifts)
        if cat == "poster":
            return bool(o.include_movie_posters)
        if cat == "kills":
            return data.index <= o.kill_milestones.value
        if cat == "level":
            return data.index <= o.level_checks.value
        if cat == "zombrex":
            return data.index <= o.zombrex_checks.value
        if cat == "spray":
            return data.index <= o.zombrex_poster_checks.value
        if cat == "box":
            return bool(o.pawnshop_gift_boxes)
        return False

    def _areas(self, state) -> frozenset:
        """The areas this player can reach with the area keys collected (every area without the option)."""
        player = self.player
        return open_areas(key for key in AREA_KEY_NAMES if state.has(key, player))

    def _gate_rule(self, case: int):
        """Reaching the stretch of the game that belongs to a case needs that case's gate item (the regions are chained,
        so the earlier gates are needed too) and, with area keys, every area the case's own missions use (its clock
        waits for those as well). No rule when neither applies."""
        player = self.player
        needed = case - 1 if self.options.case_gate_items and case >= 2 else 0
        areas = set(CASE_AREAS.get(case, [])) if self.options.area_keys else set()
        if not needed and not areas:
            return None
        return lambda state: (not needed or state.has(PROGRESSIVE_GATE, player, needed)) and \
            (not areas or areas <= self._areas(state))

    def _area_rule(self, name: str, data):
        """With area keys: the rule for reaching the area a check is in (counted checks: enough spots in reach)."""
        if not self.options.area_keys:
            return None
        zone = LOCATION_ZONES.get(name) or BOX_ZONES.get(name)
        if data.category == "poster":
            zone = MOVIE_POSTER_ZONES.get(name.split(": ", 1)[-1])
        needed = set(LOCATION_AREAS.get(name) or [ZONE_AREAS.get(zone)]) - {None, "safe_house", "royal_flush"}
        if needed:
            return lambda state: needed <= self._areas(state)
        if data.category == "spray":
            return lambda state, n=data.index: sprays_in_reach(self._areas(state)) > n
        if data.category == "zombrex" and data.index > OPEN_ZOMBREX_FINDS:
            return lambda state: len(self._areas(state)) == len(AREAS)
        return None

    # ------------------------------------------------------------------ generation

    def generate_early(self) -> None:
        o = self.options
        if o.goal == "savior" and not o.include_survivors:
            logging.warning(f"{self.player_name}: the Savior goal needs survivor checks, so they were turned on.")
            o.include_survivors.value = 1
        if o.goal == "psychopath_hunter" and not o.include_psychopaths:
            logging.warning(f"{self.player_name}: the Psychopath Hunter goal needs psychopath checks, so they were turned on.")
            o.include_psychopaths.value = 1
        if o.zombrex_checks.value > FREE_ZOMBREX:
            logging.warning(f"{self.player_name}: the game only has {FREE_ZOMBREX} Zombrex to find, so Zombrex Checks "
                            f"was lowered to {FREE_ZOMBREX}.")
            o.zombrex_checks.value = FREE_ZOMBREX
        if o.area_keys and not o.case_gate_items:
            logging.warning(f"{self.player_name}: Area Keys work through the case gates, so Case Gate Items were turned on.")
            o.case_gate_items.value = 1
        if o.area_keys and not o.survivors_never_expire and (o.goal == "savior" or o.goal == "psychopath_hunter"):
            # A mission the goal counts on could run out while its area is still locked.
            logging.warning(f"{self.player_name}: with Area Keys, this goal needs missions that wait for their keys, so "
                            f"Survivor Missions Never Expire was turned on.")
            o.survivors_never_expire.value = 1
        self.unlock_categories: Dict[str, str] = {}   # filled in create_regions: category -> its unlock item

    def create_regions(self) -> None:
        multiworld, player = self.multiworld, self.player

        menu = Region("Menu", player, multiworld)
        multiworld.regions.append(menu)

        # "Fortune City": checks that never wait for a case (kills, levels, Zombrex finds).
        city = Region("Fortune City", player, multiworld)
        multiworld.regions.append(city)
        menu.connect(city, "Menu -> Fortune City")

        # One region per case, each reached from the one before it: Case 1 -> Case 2 -> ... -> Case 7.
        case_regions: Dict[int, Region] = {}
        previous = menu
        for case in range(1, LAST_CASE + 1):
            region = Region(f"Case {case}", player, multiworld)
            multiworld.regions.append(region)
            case_regions[case] = region
            previous.connect(region, f"{previous.name} -> Case {case}", self._gate_rule(case))
            previous = region

        goal = self.options.goal.current_key
        unlocks_on = bool(self.options.collectible_unlocks)
        never_made = {survivor_location(name) for name in NEVER_RESCUED}   # Madison: the game never lets her be rescued
        losable = {psychopath_location(name) for name in LOSABLE_PSYCHOPATHS}
        for name, data in location_table.items():
            if not self._location_enabled(data) or name in never_made:
                continue
            if name == THE_FACTS and goal == "the_facts":
                continue   # The Facts is the goal itself (see below)
            # Movie posters only open after Case 1-1 (its "ComboIntro" ending starts them), so they belong to Case 1:
            # with area keys, Case 1 waits for its keys and a poster must never hold one. Katey's gifts are counted
            # from Case 1 too, with area keys: when the game starts taking them is not known for sure.
            band = data.band or (1 if data.category == "poster" or (data.category == "gift" and self.options.area_keys) else 0)
            if data.category == "level" and data.index + 1 <= FIRST_LEVELS:
                band = 0   # (index 1 is level 2) the first levels come in the prologue's morning, before Case 1
            parent = case_regions[band] if band else city
            location = DR2Location(player, name, data.code, parent)
            if data.category == "zombrex" and (data.index >= 7 or (data.index == 6 and not self.options.survivors_never_expire)):
                # The 7th needs Sven alive (Demand and Supply), the 6th the Postman's mission, which can run out.
                location.item_rule = lambda item: not item.advancement
            if data.category == "survivor":
                # A survivor can die, and then the check is gone for good; nothing a run needs may sit on one.
                location.item_rule = lambda item: not item.advancement
            if name in losable:
                # Ted, Snowflake and Lenny leave for good the moment Case 3-1 starts, and with case gates that is
                # the moment Case 3 Missions arrives: Ted's fight can be lost without the player doing anything.
                # Bibi's show (One Hit Wonder) hangs on helper missions that end at noon on the fourth day.
                location.item_rule = lambda item: not item.advancement
            if data.category == "psychopath" and not self.options.survivors_never_expire:
                # With missions expiring, a psychopath can be missed for good, the same as a survivor.
                location.item_rule = lambda item: not item.advancement
            if data.category == "kills":
                # Hundreds of kills while stuck in the first areas is not a fair ask: a kill check holds no area key.
                location.item_rule = lambda item: item.name not in AREA_KEY_NAMES
            if data.category == "level" and EARLY_LEVELS < data.index + 1 and data.index <= 25:   # (index 1 is level 2)
                # A long level grind while part of the map is still locked is not a fair ask: no area key past 14.
                location.item_rule = lambda item: item.name not in AREA_KEY_NAMES
            if data.category == "level" and data.index > 25:
                # The last levels are a long grind; nothing a run needs may wait behind them.
                location.item_rule = lambda item: not item.advancement
            if data.category == "box":
                # A gift basket can cost up to $447,000; nothing a run needs may wait behind that much money.
                location.item_rule = lambda item: not item.advancement
            if data.category == "gift" or name in LAST_CHECKS:
                # Katey takes gifts until Case 7 ends and no later (the game's GiftsForKatie runs out there), and
                # two gifts can be lost for a whole run: nothing a run needs may sit on a gift. And nothing needed
                # comes out of the checks that end Case 7, so no gift (or its gate) ever waits for one of those.
                location.item_rule = lambda item: not item.advancement
            area_rule = self._area_rule(name, data)
            unlock = COLLECTIBLE_UNLOCKS.get(data.category) if unlocks_on else None
            if unlock:
                # Logic waits for the unlock item; the client holds a check done earlier until the item arrives.
                self.unlock_categories[data.category] = unlock
            if unlock and area_rule:
                location.access_rule = lambda state, item=unlock, rule=area_rule: state.has(item, player) and rule(state)
            elif unlock:
                location.access_rule = lambda state, item=unlock: state.has(item, player)
            elif area_rule:
                location.access_rule = area_rule
            parent.locations.append(location)
            if data.category == "survivor" and goal == "savior":
                # The Savior goal counts rescues: each survivor also gives an event, in the same place.
                rescued = DR2Location(player, f"{name} (Rescued)", None, parent)
                rescued.access_rule = location.access_rule   # the same area rule as the check itself
                rescued.place_locked_item(DR2Item(RESCUED_EVENT, ItemClassification.progression, None, player))
                parent.locations.append(rescued)
            if data.category == "psychopath" and goal == "psychopath_hunter" and name not in losable:
                defeated = DR2Location(player, f"{name} (Defeated)", None, parent)
                defeated.access_rule = location.access_rule   # the same area rule as the check itself
                defeated.place_locked_item(DR2Item(DEFEATED_EVENT, ItemClassification.progression, None, player))
                parent.locations.append(defeated)

        if goal == "savior":
            # Survivors can be lost, so logic keeps SAVIOR_SPARE more in reach than the goal asks for.
            needed = self.options.survivors_needed.value + SAVIOR_SPARE
            multiworld.completion_condition[player] = lambda state: state.has(RESCUED_EVENT, player, needed)
            return
        if goal == "psychopath_hunter":
            needed = self.options.psychopaths_needed.value
            multiworld.completion_condition[player] = lambda state: state.has(DEFEATED_EVENT, player, needed)
            return
        # The Facts and Overtime end in the last case.
        last = case_regions[LAST_CASE]
        goal_name = "Overtime Complete" if goal == "overtime" else "The Facts Complete"
        goal_location = DR2Location(player, goal_name, None, last)
        if goal == "overtime" and self.options.area_keys:
            # Overtime sends Chuck all over the city.
            goal_location.access_rule = lambda state: len(self._areas(state)) == len(AREAS)
        last.locations.append(goal_location)
        goal_location.place_locked_item(DR2Item("Victory", ItemClassification.progression, None, player))
        multiworld.completion_condition[player] = lambda state: state.has("Victory", player)

    def create_item(self, name: str) -> DR2Item:
        data = item_table[name]
        return DR2Item(name, data.classification, data.code, self.player)

    def get_filler_item_name(self) -> str:
        weights = [FILLER_WEIGHTS[name] for name in FILLER_CHOICES]
        return self.random.choices(FILLER_CHOICES, weights)[0]

    def _trap_weights(self) -> Dict[str, int]:
        o = self.options
        return {NAKED_TRAP: o.naked_trap_weight.value, AMBUSH_TRAP: o.ambush_trap_weight.value,
                WRONG_NUMBER_TRAP: o.wrong_number_trap_weight.value,
                HEAVY_BOOTS_TRAP: o.heavy_boots_trap_weight.value}

    def _random_trap(self) -> str:
        weights = self._trap_weights()
        if sum(weights.values()) == 0:
            return self.get_filler_item_name()
        return self.random.choices(list(weights), list(weights.values()))[0]

    def _checks_before_case_1(self) -> int:
        """How many of this player's checks can be done with no items at all and may hold a key."""
        state = CollectionState(self.multiworld)
        key = self.create_item(EARLY_AREA_KEYS[0])
        excluded = self.options.exclude_locations.value   # these may not hold a key either
        return sum(1 for location in self.multiworld.get_locations(self.player)
                   if location.address is not None and location.name not in excluded and location.item_rule(key)
                   and location.can_reach(state))

    def create_items(self) -> None:
        multiworld, player = self.multiworld, self.player

        pool: List[DR2Item] = []
        if self.options.case_gate_items:
            pool += [self.create_item(PROGRESSIVE_GATE) for _ in range(GATE_COUNT)]
        pool += [self.create_item(ZOMBREX_ITEM) for _ in range(ZOMBREX_IN_POOL)]
        if True:   # always: the patched shops do not sell the vehicle keys (the old option is ignored)
            pool += [self.create_item(name) for name in VEHICLE_KEYS]
        pool += [self.create_item(name) for name in sorted(set(self.unlock_categories.values()))]
        if self.options.area_keys:
            # Case 1 waits for its keys, so they go early in the player's own world. With too few checks before
            # Case 1 (kills, the first Zombrex, ... turned off), the player starts with them instead.
            if self._checks_before_case_1() >= len(EARLY_AREA_KEYS):
                for name in EARLY_AREA_KEYS:
                    self.multiworld.local_early_items[self.player][name] = 1
            else:
                logging.warning(f"{self.player_name}: too few checks come before Case 1 for its keys, so they are "
                                f"given at the start.")
                for name in EARLY_AREA_KEYS:
                    multiworld.push_precollected(self.create_item(name))
            pool += [self.create_item(name) for name in AREA_KEY_NAMES
                     if name not in EARLY_AREA_KEYS or name in self.multiworld.local_early_items[self.player]]

        unfilled = len(multiworld.get_unfilled_locations(player))
        # Upgrades, one of each in turn, so that if there are too few checks for all of them the ones left out are
        # spread evenly across the five stats.
        o = self.options
        wanted = {HEALTH_UPGRADE: o.health_upgrades.value, INVENTORY_SLOT: o.inventory_slots.value,
                  ATTACK_UPGRADE: o.attack_upgrades.value, SPEED_UPGRADE: o.speed_upgrades.value,
                  THROW_UPGRADE: o.throw_upgrades.value}
        upgrades = [name for turn in range(max(wanted.values(), default=0)) for name, count in wanted.items() if turn < count]
        # Moves and combo cards, when asked for, come after the stat upgrades and are the first to be left out.
        if o.moves_as_items:
            upgrades += list(MOVE_ITEMS)
        if o.combo_cards_as_items:
            upgrades += list(COMBO_CARD_ITEMS)
        room = max(0, unfilled - len(pool))
        if len(upgrades) > room:
            logging.warning(f"{self.player_name}: only room for {room} of {len(upgrades)} upgrade, move and card items. "
                            f"Enable more check categories to fit them all.")
            upgrades = upgrades[:room]
        pool += [self.create_item(name) for name in upgrades]

        remaining = unfilled - len(pool)
        if remaining < 0:
            raise OptionError(f"{self.player_name}: {len(pool)} items but only {unfilled} locations. "
                              f"Enable more check categories.")

        trap_count = round(remaining * self.options.trap_percentage.value / 100)
        for _ in range(trap_count):
            pool.append(self.create_item(self._random_trap()))
        for _ in range(remaining - trap_count):
            pool.append(self.create_item(self.get_filler_item_name()))

        multiworld.itempool += pool

    def fill_slot_data(self) -> Dict[str, Any]:
        o = self.options
        return {
            "goal": o.goal.value,
            "survivors_needed": o.survivors_needed.value,
            "psychopaths_needed": o.psychopaths_needed.value,
            "area_keys": bool(o.area_keys),
            "collectible_unlocks": dict(self.unlock_categories),   # category -> item; the client holds those checks
            "gift_basket_prices": basket_prices(o.gift_basket_prices.value),
            "gift_basket_hints": bool(o.gift_basket_hints),
            "timer_mode": o.timer_mode.current_key,
            "case_gate_items": bool(o.case_gate_items),
            "second_clock": True,   # always: something to do while the clock waits at a gate
            "cases_never_expire": True,   # always (the old option is ignored)
            "survivors_never_expire": bool(o.survivors_never_expire),
            "include_psychopaths": bool(o.include_psychopaths),
            "include_survivors": bool(o.include_survivors),
            "include_katey_gifts": bool(o.include_katey_gifts),
            "include_movie_posters": bool(o.include_movie_posters),
            "kill_milestones": o.kill_milestones.value,
            "level_checks": o.level_checks.value,
            "zombrex_checks": o.zombrex_checks.value,
            "zombrex_poster_checks": o.zombrex_poster_checks.value,
            "pawnshop_gift_boxes": MAX_BOX_CHECKS if o.pawnshop_gift_boxes else 0,   # the plugin takes a count
            "level_up_stats": bool(o.level_up_stats),
            "combo_cards_as_items": bool(o.combo_cards_as_items),
            "moves_as_items": bool(o.moves_as_items),
            "death_link": bool(o.death_link),
            "trap_weights": self._trap_weights(),
        }
