from typing import Dict, NamedTuple

from BaseClasses import Item, ItemClassification

from .Data import (AREA_KEY_NAMES, COLLECTIBLE_UNLOCKS, PROGRESSIVE_GATE, KEY_ITEMS, MAINTENANCE_KEY, ALL_FILLERS, BASE_ID, FILLER_CHOICES, LATE_MONEY_FILLERS, CASE_GATE_ITEMS, COMBO_CARD_ITEMS, GAME_NAME, MOVE_ITEMS, RESERVED_COMBO_CARDS,
                   RESERVED_KEYS, RESERVED_UPGRADES, TRAP_ID_ORDER, TRAPS, UPGRADE_ITEMS, ZOMBREX_ITEM,
                   HEAVY_BOOTS_TRAP)


class DR2Item(Item):
    game = GAME_NAME


class ItemData(NamedTuple):
    code: int
    classification: ItemClassification


def _build() -> Dict[str, ItemData]:
    table: Dict[str, ItemData] = {}
    code = BASE_ID

    def add(name: str, classification: ItemClassification) -> None:
        nonlocal code
        table[name] = ItemData(code, classification)
        code += 1

    # Order here defines item ids: only ever append new groups at the end.
    for name in CASE_GATE_ITEMS.values():
        add(name, ItemClassification.progression)
    add(ZOMBREX_ITEM, ItemClassification.useful)
    for name in ALL_FILLERS:
        add(name, ItemClassification.filler)
    for name in TRAP_ID_ORDER:
        if name is None:
            code += 1                        # a dropped trap's id, left empty
        else:
            add(name, ItemClassification.trap)
    for name in COMBO_CARD_ITEMS:            # in the block that was kept free for them
        add(name, ItemClassification.useful)
    code += RESERVED_COMBO_CARDS - len(COMBO_CARD_ITEMS)                   # the rest of the cards' block
    for name in KEY_ITEMS:                                                # then the block kept for keys
        add(name, ItemClassification.progression if name == MAINTENANCE_KEY else ItemClassification.useful)
    code += RESERVED_KEYS - len(KEY_ITEMS)
    for name in UPGRADE_ITEMS:               # useful, not progression: no check needs them (decided 2026-11-24)
        add(name, ItemClassification.useful)
    for name in MOVE_ITEMS:                  # fighting moves share the upgrades' block
        add(name, ItemClassification.useful)
    for name in LATE_MONEY_FILLERS:          # so do the larger sums of money, added after the ids were fixed
        add(name, ItemClassification.filler)
    code += RESERVED_UPGRADES - len(UPGRADE_ITEMS) - len(MOVE_ITEMS) - len(LATE_MONEY_FILLERS)
    add(PROGRESSIVE_GATE, ItemClassification.progression)   # added 2026-12-13, after every block above
    for name in COLLECTIBLE_UNLOCKS.values():                # added in 1.1
        add(name, ItemClassification.progression)
    for name in AREA_KEY_NAMES:                              # added in 1.1, after the unlocks
        add(name, ItemClassification.progression)
    add(HEAVY_BOOTS_TRAP, ItemClassification.trap)           # added in 1.1
    # Event item used for the goal ("Victory") has no id.
    return table


item_table: Dict[str, ItemData] = _build()
item_name_to_id: Dict[str, int] = {name: data.code for name, data in item_table.items()}

item_name_groups = {
    "Case Gates": set(CASE_GATE_ITEMS.values()) | {PROGRESSIVE_GATE},
    "Traps": set(TRAPS) | {HEAVY_BOOTS_TRAP},
    "Filler": set(FILLER_CHOICES),
    "Upgrades": set(UPGRADE_ITEMS),
    "Combo Cards": set(COMBO_CARD_ITEMS),
    "Moves": set(MOVE_ITEMS),
    "Keys": set(KEY_ITEMS),
    "Unlocks": set(COLLECTIBLE_UNLOCKS.values()),
    "Area Keys": set(AREA_KEY_NAMES),
}
