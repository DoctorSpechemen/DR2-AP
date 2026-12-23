from dataclasses import dataclass

from Options import (Accessibility, Choice, DeathLink, DefaultOnToggle, OptionGroup, PerGameCommonOptions, ProgressionBalancing,
                     Range, Toggle)

from .Data import (DEFAULT_KILL_MILESTONES, MAX_KILL_CHECKS, MAX_LEVEL_CHECKS, DEFAULT_LEVEL_CHECKS, DEFAULT_ZOMBREX_CHECKS,
                   MAX_ZOMBREX_CHECKS, MAX_SPRAY_CHECKS, DEFAULT_SPRAY_CHECKS,
                   HEALTH_UPGRADE, INVENTORY_SLOT, ATTACK_UPGRADE, SPEED_UPGRADE, THROW_UPGRADE, UPGRADE_POOL,
                   MAX_SAVIOR_COUNT, DEFAULT_SAVIOR_COUNT,
                   MAX_HUNTER_COUNT, DEFAULT_HUNTER_COUNT)


class Goal(Choice):
    """What completes your game.

    The Facts: finish the story up to and including The Facts.
    Overtime: also finish Overtime.
    Savior: rescue as many survivors as Survivors Needed says. Survivor checks are always on with this goal.
    Psychopath Hunter: beat as many psychopaths as Psychopaths Needed says. Psychopath checks are always on."""
    display_name = "Goal"
    option_the_facts = 0
    option_overtime = 1
    option_savior = 2
    option_psychopath_hunter = 3
    default = 0


class SurvivorsNeeded(Range):
    """Only for the Savior goal: how many survivors you must bring back to the safe house. The city has 64, but
    some will die or leave, so at most 54 can be asked for."""
    display_name = "Survivors Needed"
    range_start = 1
    range_end = MAX_SAVIOR_COUNT
    default = DEFAULT_SAVIOR_COUNT


class PsychopathsNeeded(Range):
    """Only for the Psychopath Hunter goal: how many psychopaths you must beat (of 11; Ted and Bibi can be
    lost for good, so at most 9 can be asked for)."""
    display_name = "Psychopaths Needed"
    range_start = 1
    range_end = MAX_HUNTER_COUNT
    default = DEFAULT_HUNTER_COUNT


class TimerMode(Choice):
    """How the 72-hour clock runs.

    Vanilla: the clock runs as normal.
    Slowed: the clock runs at half speed."""
    display_name = "Timer"
    option_vanilla = 0
    option_slowed = 1
    default = 0


class CaseGateItems(DefaultOnToggle):
    """Adds six "Progressive Case Gate" items, found anywhere in the multiworld. Each one opens the next case
    (Case 2, then 3, up to 7). The clock stops just before a case that is not open yet and starts again when the
    next gate arrives. Case 1 and Zombrex are never gated."""
    display_name = "Case Gate Items"


class SurvivorsNeverExpire(DefaultOnToggle):
    """On: survivor and psychopath missions never time out (survivors can still die). New ones come up as you
    finish the ones you have.
    Off: missions expire as in the normal game, and psychopaths never hold an item a run needs.
    WARNING: with this off, missed missions can only be redone by loading a save.
    Always on for the Savior and Psychopath Hunter goals with Area Keys."""
    display_name = "Survivor Missions Never Expire"


class IncludePsychopaths(DefaultOnToggle):
    """Finishing a psychopath's mission is a check."""
    display_name = "Include Psychopaths"


class IncludeSurvivors(DefaultOnToggle):
    """Bringing a survivor back to the safe house is a check, once per survivor."""
    display_name = "Include Survivors"


class IncludeKateyGifts(DefaultOnToggle):
    """Each of the eleven gifts you give Katey is a check, in any order."""
    display_name = "Include Katey's Gifts"


class IncludeMoviePosters(DefaultOnToggle):
    """Examining each of the seven movie posters that teach a combo card is a check. Chuck still learns the card."""
    display_name = "Include Movie Posters"


class KillMilestones(Range):
    """Zombie kill checks, at 50, 100, 200, 400, 500 and 666 kills. This is how many of them are in the game; 0 turns
    them off. They never hold an area key."""
    display_name = "Kill Milestone Checks"
    range_start = 0
    range_end = MAX_KILL_CHECKS
    default = DEFAULT_KILL_MILESTONES


class LevelChecks(Range):
    """Level-up checks, starting at level 2 (up to 49, which means reaching level 50). 0 turns them off.
    Past level 14 they never hold an area key, and past the 25th they never hold an item a run needs.
    WARNING: one playthrough usually ends in the 30s, so checks past about level 35 may never be reached."""
    display_name = "Level-Up Checks"
    range_start = 0
    range_end = MAX_LEVEL_CHECKS
    default = DEFAULT_LEVEL_CHECKS


class ZombrexChecks(Range):
    """Checks for the first Zombrex doses you pick up in the world or are handed by the game. Zombrex bought in a
    pawnshop does not count. The game has 7 (8 counts as 7). 0 turns them off."""
    display_name = "Zombrex Checks"
    range_start = 0
    range_end = MAX_ZOMBREX_CHECKS
    default = DEFAULT_ZOMBREX_CHECKS


class ZombrexPosterChecks(Range):
    """Checks for the first Zombrex posters you spray with spray paint, in any order. The city has 33.
    0 turns them off."""
    display_name = "Zombrex Poster Checks"
    range_start = 0
    range_end = MAX_SPRAY_CHECKS
    default = DEFAULT_SPRAY_CHECKS


class AreaKeys(Toggle):
    """The streets (Fortune Park, Silver Strip, Platinum Strip), South Plaza, Americana Casino, Palisades Mall,
    Atlantica Casino, Yucatan Casino, Slot Ranch (with the Food Court) and the Underground stay locked until their key
    arrives. A case waits until it can reach its areas, like for its gate; Case 1's three keys (the streets, South Plaza
    and Americana) are always early in your own world. Turns Case Gate Items on."""
    display_name = "Area Keys"


class CollectibleUnlocks(DefaultOnToggle):
    """Katey's gifts, movie posters and Zombrex posters each get a gate item. Anything found early counts once its gate
    arrives."""
    display_name = "Collectible Unlocks"


class PawnshopGiftBoxes(DefaultOnToggle):
    """The four pawnshops sell twenty gift baskets (five each, $24,000 to $447,000) in place of their usual stock.
    On: buying a basket the first time is a check. Baskets never hold an item a run needs.
    Off: the baskets are still sold, but each one is just the weapon it is named after."""
    display_name = "Pawnshop Gift Baskets"


class GiftBasketPrices(Range):
    """The gift baskets' prices, in percent of normal ($24,000 to $447,000 at 100)."""
    display_name = "Gift Basket Price %"
    range_start = 10
    range_end = 200
    default = 100


class GiftBasketHints(DefaultOnToggle):
    """Walking into a pawnshop hints what its five gift baskets hold, like the shops in other games."""
    display_name = "Gift Basket Hints"


class LevelUpStats(Toggle):
    """Off: levelling up no longer raises Chuck's stats; they come only from the upgrade items below.
    On: levelling up raises his stats as normal, and upgrade items add to that.
    For a vanilla-feeling run, turn this on and set the five upgrade counts below to 0."""
    display_name = "Stats From Levelling Up"


class HealthUpgrades(Range):
    """How many Health Upgrades are in the item pool. Each adds one block to Chuck's health bar and refills his
    health, up to the game's limit of 12 blocks. A new game starts with 4."""
    display_name = "Health Upgrades"
    range_start = 0
    range_end = UPGRADE_POOL[HEALTH_UPGRADE][0]
    default = UPGRADE_POOL[HEALTH_UPGRADE][1]


class InventorySlots(Range):
    """How many Inventory Slots are in the item pool. Each adds one slot, up to the game's limit of 12.
    A new game starts with 4."""
    display_name = "Inventory Slots"
    range_start = 0
    range_end = UPGRADE_POOL[INVENTORY_SLOT][0]
    default = UPGRADE_POOL[INVENTORY_SLOT][1]


class AttackUpgrades(Range):
    """How many Attack Upgrades are in the item pool. Each raises Chuck's attack by one, up to the game's limit of 7."""
    display_name = "Attack Upgrades"
    range_start = 0
    range_end = UPGRADE_POOL[ATTACK_UPGRADE][0]
    default = UPGRADE_POOL[ATTACK_UPGRADE][1]


class SpeedUpgrades(Range):
    """How many Speed Upgrades are in the item pool. Each raises Chuck's speed by one, up to the game's limit of 3."""
    display_name = "Speed Upgrades"
    range_start = 0
    range_end = UPGRADE_POOL[SPEED_UPGRADE][0]
    default = UPGRADE_POOL[SPEED_UPGRADE][1]


class ThrowUpgrades(Range):
    """How many Throw Upgrades are in the item pool. Each raises Chuck's throw distance by one, up to the game's
    limit of 5."""
    display_name = "Throw Upgrades"
    range_start = 0
    range_end = UPGRADE_POOL[THROW_UPGRADE][0]
    default = UPGRADE_POOL[THROW_UPGRADE][1]


class ComboCardsAsItems(Toggle):
    """Each of the 50 combo cards becomes an item, and levelling up and movie posters stop teaching them.
    Cards Chuck already has are kept."""
    display_name = "Combo Cards As Items"


class MovesAsItems(Toggle):
    """Each of Chuck's 15 fighting moves becomes an item, and levelling up stops teaching them.
    Moves Chuck already knows are kept."""
    display_name = "Moves As Items"


class TrapPercentage(Range):
    """Percentage of filler items replaced by traps."""
    display_name = "Trap Percentage"
    range_start = 0
    range_end = 100
    default = 10


class NakedTrapWeight(Range):
    """How often the naked trap is picked: Chuck is stripped to his underwear. He can get dressed again straight away."""
    display_name = "Naked Trap Weight"
    range_start = 0
    range_end = 100
    default = 6


class AmbushTrapWeight(Range):
    """How often the ambush trap is picked: mercenaries, looters or a crowd of zombies appear around Chuck."""
    display_name = "Ambush Trap Weight"
    range_start = 0
    range_end = 100
    default = 10


class HeavyBootsTrapWeight(Range):
    """How often the heavy boots trap is picked: Chuck can't jump for a while. New in 1.1 and still being finished,
    so it is off (0) for now."""
    display_name = "Heavy Boots Trap Weight"
    range_start = 0
    range_end = 100
    default = 0


class WrongNumberTrapWeight(Range):
    """How often the wrong number trap is picked: the phone rings, and it is not for you."""
    display_name = "Wrong Number Trap Weight"
    range_start = 0
    range_end = 100
    default = 5


@dataclass
class DR2Options(PerGameCommonOptions):
    goal: Goal
    survivors_needed: SurvivorsNeeded
    psychopaths_needed: PsychopathsNeeded
    timer_mode: TimerMode
    case_gate_items: CaseGateItems
    survivors_never_expire: SurvivorsNeverExpire
    include_psychopaths: IncludePsychopaths
    include_survivors: IncludeSurvivors
    include_katey_gifts: IncludeKateyGifts
    include_movie_posters: IncludeMoviePosters
    kill_milestones: KillMilestones
    level_checks: LevelChecks
    zombrex_checks: ZombrexChecks
    zombrex_poster_checks: ZombrexPosterChecks
    collectible_unlocks: CollectibleUnlocks
    area_keys: AreaKeys
    pawnshop_gift_boxes: PawnshopGiftBoxes
    gift_basket_prices: GiftBasketPrices
    gift_basket_hints: GiftBasketHints
    level_up_stats: LevelUpStats
    health_upgrades: HealthUpgrades
    inventory_slots: InventorySlots
    attack_upgrades: AttackUpgrades
    speed_upgrades: SpeedUpgrades
    throw_upgrades: ThrowUpgrades
    combo_cards_as_items: ComboCardsAsItems
    moves_as_items: MovesAsItems
    trap_percentage: TrapPercentage
    naked_trap_weight: NakedTrapWeight
    ambush_trap_weight: AmbushTrapWeight
    wrong_number_trap_weight: WrongNumberTrapWeight
    heavy_boots_trap_weight: HeavyBootsTrapWeight
    death_link: DeathLink


# Sections of the template YAML and the WebHost options page. Options not listed here land in "Game Options".
dr2_option_groups = [
    OptionGroup("Game Options", [Goal, SurvivorsNeeded, PsychopathsNeeded, TimerMode, CaseGateItems, AreaKeys, SurvivorsNeverExpire, ProgressionBalancing, Accessibility]),
    OptionGroup("Checks", [IncludePsychopaths, IncludeSurvivors, IncludeKateyGifts, IncludeMoviePosters, KillMilestones,
                           LevelChecks, ZombrexChecks, ZombrexPosterChecks, CollectibleUnlocks, PawnshopGiftBoxes,
                           GiftBasketPrices, GiftBasketHints]),
    OptionGroup("Items", [LevelUpStats, HealthUpgrades, InventorySlots, AttackUpgrades, SpeedUpgrades, ThrowUpgrades,
                          ComboCardsAsItems, MovesAsItems]),
    OptionGroup("Traps", [TrapPercentage, NakedTrapWeight, AmbushTrapWeight, WrongNumberTrapWeight,
                                    HeavyBootsTrapWeight]),
    OptionGroup("Multiplayer", [DeathLink]),
]
