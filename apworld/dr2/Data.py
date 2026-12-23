"""Dead Rising 2 (PC) game data shared by the world, the client and (through tools/gen_tables.py) the plugin.

Everything here was read out of the game's own data (missions.txt and the English text table), so names match what the
game shows. Ids are handed out in the order of these lists: only ever append, never reorder or delete.
"""
GAME_NAME = "Dead Rising 2"
BASE_ID = 2_720_000

# ------------------------------------------------------------------ the story
# (location name, the game's text id for the case title, case number). The text id is how the plugin recognises the case.
CASES = [
    ("Case 1-1: Big News", 81551, 1),
    ("Case 1-2: Alive on Location", 81552, 1),
    ("Case 1-3: Insecurity", 81553, 1),
    ("Case 1-4: Alliance", 81554, 1),
    ("Case 2-1: Sign of Life", 81555, 2),
    ("Case 2-2: Ticket to Ride", 81556, 2),
    ("Case 3-1: Boom Town", 81557, 3),
    ("Case 3-2: Run for the Money", 81558, 3),
    ("Case 4-1: The Source", 81559, 4),
    ("Case 5-1: Stake Out", 81560, 5),
    ("Case 5-2: The Getaway", 81561, 5),
    ("Case 6-1: Help Arrives", 81562, 6),
    ("Case 6-2: Last Stand", 81563, 6),
    ("Case 6-3: Lean on Me", 81564, 6),
    ("Case 6-4: Breach", 81565, 6),
    ("Case 7-1: Bad to Worse", 81566, 7),
    ("Case 7-2: The Only Lead", 81567, 7),
    ("Case 7-3: What Lies Beneath", 81568, 7),
]
# When each case runs out, in seconds on the game's clock (StartTime + Duration in the game's mission data).
# With "cases never expire" on, the plugin stops the clock just before one of these until that case is finished.
CASE_DEADLINES = {
    'Case 1-1: Big News': 32400,
    'Case 1-2: Alive on Location': 61200,
    'Case 1-3: Insecurity': 61200,
    'Case 1-4: Alliance': 61200,
    'Case 2-1: Sign of Life': 73800,
    'Case 2-2: Ticket to Ride': 106200,
    'Case 3-1: Boom Town': 126000,
    'Case 3-2: Run for the Money': 162000,
    'Case 4-1: The Source': 183600,
    'Case 5-1: Stake Out': 244800,
    'Case 5-2: The Getaway': 273600,
    'Case 6-1: Help Arrives': 295200,
    'Case 6-2: Last Stand': 320400,
    'Case 6-3: Lean on Me': 320400,
    'Case 6-4: Breach': 320400,
    'Case 7-1: Bad to Worse': 345601,
    'Case 7-2: The Only Lead': 345601,
    'Case 7-3: What Lies Beneath': 345601,
    'The Facts': 370802,
}

# When each case's first mission starts, in seconds on the game's clock (StartTime in the game's mission data;
# day 1 begins at 0, and the game opens at 25200, which is 07:00). With case gates on, the plugin stops the clock
# just before one of these until that case's gate item has arrived. Case 7 follows Case 6 with no wait, so it has
# no time of its own to hold at and is not gated by the clock yet.
CASE_START_TIMES = {2: 70200, 3: 122400, 4: 169200, 5: 241200, 6: 291600}

THE_FACTS = "The Facts"          # text id 81569; a location when the goal is Overtime, the goal itself otherwise
THE_FACTS_ID = 81569
# The checks that end Case 7. Katey stops taking gifts there (the game's GiftsForKatie mission runs out as Case 7's
# time does), so nothing a run needs is ever placed on them: a gift never has to wait for what they give.
LAST_CHECKS = ("Case 7-3: What Lies Beneath", THE_FACTS)
OVERTIME_ID = 81570
LAST_CASE = 7

# Game clock (seconds since the outbreak started) at which each case begins. A mission that starts at or after the start of
# Case N belongs to "band" N: with case gates on it cannot be reached before the Case N gate item.
CASE_START = {1: 0, 2: 70200, 3: 122400, 4: 169200, 5: 241200, 6: 291600, 7: 291601}


def band_of(start_time: int) -> int:
    """Which case's stretch of the clock a mission start time falls in (Case 7 follows Case 6 with no gap, so 6 is the last)."""
    band = 1
    for case in range(2, 7):
        if start_time >= CASE_START[case]:
            band = case
    return band


# The game's internal mission name for each check that is "this mission finished". The game keeps a state for every
# mission (0 not started, 1 running, 2 finished, 3 failed or expired; seen in game 2026-11-15), and the plugin sends
# the check when the mission reaches 2.
CASE_MISSIONS = {name: "Case" + name.split(":")[0].split(" ")[1] for name, _text_id, _case in CASES}   # "Case1-1", ...
THE_FACTS_MISSION = "TheFacts"
OVERTIME_MISSION = "Overtime"
PSYCHOPATH_MISSIONS = {
    "Fresh Meat": "Snowflake",
    "Meet the Contestants": "TIRUltimateFan1",
    "Chuck the Role Model": "Protester",
    "Tastes Like Chicken": "Chef",
    "Everyone Knows Slappy": "Mascot",
    "Here Comes the Groom": "SexDeviant",
    "Mail Order Zombrex": "Postman",
    "WWJWD?": "Security_Guard",
    "Live Free or Die": "MilitiaMen",
    "One Hit Wonder": "Diva",
    "World's Most Dangerous Trick": "Magicians",
}

# One item per case from Case 2 on (option "Case Gate Items"). Case 1 and the Zombrex missions are never gated.
CASE_GATE_ITEMS = {case: f"Case {case} Missions" for case in range(2, LAST_CASE + 1)}
# Since 2026-12-13 the pool holds six copies of one item instead: each copy received opens the next case, whichever
# copy it is, so an early one is never wasted (a group game had Case 7 Missions in sphere 2 and Case 2 Missions in
# sphere 7). The named items above stay in the item table so seeds made before then still work.
PROGRESSIVE_GATE = "Progressive Case Gate"
GATE_COUNT = LAST_CASE - 1

# ------------------------------------------------------------------ psychopaths
# (mission title, text id, clock time the mission opens)
PSYCHOPATHS = [
    ("Fresh Meat", 80035, 14400),
    ("Meet the Contestants", 80001, 52200),
    ("Chuck the Role Model", 80005, 61200),
    ("Tastes Like Chicken", 80024, 81000),
    ("Everyone Knows Slappy", 80058, 129600),
    ("Here Comes the Groom", 80040, 147600),
    ("Mail Order Zombrex", 80042, 169200),
    ("WWJWD?", 80011, 187200),
    ("Live Free or Die", 80009, 205200),
    ("One Hit Wonder", 80027, 226800),
    ("World's Most Dangerous Trick", 80057, 259200),
]


def psychopath_location(title: str) -> str:
    return f"Psychopath: {title}"


# ------------------------------------------------------------------ survivors
# (the game's internal name, full name, the mission they belong to, clock time that mission opens).
# A survivor is a check once, when they are brought back to the safe house.
SURVIVORS = [
    ("srv_denyce", "Denyce Calloway", "Zombrex 1", 10800),
    ("srv_lenny", "Lenny Mooney", "Fresh Meat", 14400),
    ("srv_gordon", "Gordon Dawkins", "Happy Ever After... Sort Of...", 20700),
    ("srv_lashawndra", "LaShawndra Dawkins", "Happy Ever After... Sort Of...", 20700),
    ("srv_doris", "Doris Elchart", "Lost...", 33000),
    ("srv_chad", "Chad Elchart", "Lost...", 33000),
    ("srv_esther", "Esther Alwin", "Short Sighted", 36000),
    ("srv_kenneth", "Kenneth Walsh", "Welcome to the Family", 39600),
    ("srv_jack", "Jack Ellis", "Welcome to the Family", 39600),
    ("srv_stuart", "Stuart Holmes", "Workers Compensation", 46800),
    ("srv_brittany", "Brittany Beck", "Workers Compensation", 46800),
    ("srv_kristin", "Kristin Harris", "Lush-ious Lady", 50400),
    ("srv_john", "John Boog", "Brains Over Brawn", 55800),
    ("srv_curtis", "Curtis Ellenton", "Brains Over Brawn", 55800),
    ("srv_kevin", "Kevin Meyers", "Brains Over Brawn", 55800),
    ("srv_brian", "Brian Scherbey", "Brains Over Brawn", 55800),
    ("srv_vikki", "Vikki Taylor", "Chuck the Role Model", 61200),
    ("srv_elrod", "Elrod Bumpkins", "Barn Burner", 61260),
    ("srv_trixielynn", "Trixie-Lynn Horton", "Barn Burner", 61260),
    ("srv_jared", "Jared Davis", "Once Bitten", 70500),
    ("srv_sven", "Sven Blaaborg", "Code Blue", 79200),
    ("srv_cinda", "Cinda Smith", "Tastes Like Chicken", 81000),
    ("srv_jasper", "Jasper Sanford", "Tastes Like Chicken", 81000),
    ("srv_terri", "Terri Glass", "An Industrial Fashion", 97200),
    ("srv_willa", "Willa Harris", "An Industrial Fashion", 97200),
    ("srv_jeanna", "Jeanna Slick", "Rock Heroes", 100800),
    ("srv_floyd", "Floyd Stone", "Rock Heroes", 100800),
    ("srv_allen", "Allen Ash", "Rock Heroes", 100800),
    ("srv_bessie", "Bessie Kent", "Shopping Spree", 115200),
    ("srv_erica", "Erica Mayes", "Shopping Spree", 115200),
    ("srv_rosa", "Rosa Collins", "Shopping Spree", 115200),
    ("srv_linnette", "Linette Watkins", "Wilted Flower", 131400),
    ("srv_danni", "Danni Bodine", "Here Comes the Groom", 147600),
    ("srv_janus", "Janus Razo", "Big Game Stakes", 154800),
    ("srv_luz", "Luz Palmer", "Par for the Course", 158400),
    ("srv_jessica", "Jessica Howe", "The High Rollers", 176400),
    ("srv_jacob", "Jacob Skinner", "The High Rollers", 176400),
    ("srv_nevada", "Nevada Slim", "The High Rollers", 176400),
    ("srv_richard", "Richard Kelly", "Hunger Pains", 180000),
    ("srv_cora", "Cora Russel", "Fetching Females", 183600),
    ("srv_summer", "Summer Chavez", "Fetching Females", 183600),
    ("srv_nina", "Nina Suhr", "Fetching Females", 183600),
    ("srv_ray", "Ray Teller", "WWJWD?", 187200),
    ("srv_woodrow", "Woodrow Rutherford", "Bank Run", 194400),
    ("srv_europa", "Europa Westinghouse", "Slave to Fashion", 206100),
    ("srv_randolph", "Randolph Allen", "Art Appreciation", 213000),
    ("srv_bill", "Bill Montagu", "Know When to Fold 'em", 219600),
    ("srv_dean", "Dean Wayne", "Shell Shocked", 220500),
    ("srv_allison", "Allison Perkins", "One Hit Wonder", 226800),
    ("srv_juan", "Juan Lee", "One Hit Wonder", 226800),
    ("srv_cameron", "Cameron Welch", "One Hit Wonder", 226800),
    ("srv_diva", "Bibi Love", "One Hit Wonder", 226800),
    ("srv_tammy", "Tammy Blaine", "Stranded Siren", 237780),
    ("srv_andy", "Andy Talbat", "Dead or Alive?", 244800),
    ("srv_walter", "Walter Morris", "Two's Company", 255600),
    ("srv_royce", "Royce St.John", "Two's Company", 255600),
    ("srv_madison", "Madison Lainey", "World's Most Dangerous Trick", 259200),
    ("srv_lillian", "Lillian Payne", "Family Feud", 266400),
    ("srv_camille", "Camille Payne", "Family Feud", 266400),
    ("srv_michael", "Michael Woo", "Delta Point 1", 291600),
    ("srv_matthew", "Matthew Kuss", "Delta Point 1", 291600),
    ("srv_mike", "Left Hand Lance", "Tape It Or Die", 292500),
    ("srv_meg", "Gretchen Peregrine", "Tape It Or Die", 292500),
    ("srv_jeff", "Wallace Hertzog", "Tape It Or Die", 292500),
    ("srv_matt", "Johnny Kilpatrick", "Tape It Or Die", 292500),
]


def survivor_location(full_name: str) -> str:
    return f"Rescue {full_name}"


# ------------------------------------------------------------------ counted checks
# The first six are the checks. The rest only keep their location ids (1.0 used eight of them), and are never used.
KILL_MILESTONES = [50, 100, 200, 400, 500, 666, 1500, 2000, 3000, 4000, 5000, 7500, 10000, 15000, 20000]
DEFAULT_KILL_MILESTONES = 6
EARLY_LEVELS = 14                  # level checks up to here may hold an area key; higher ones never do
FIRST_LEVELS = 5                   # levels up to here come before Case 1, so Case 1's keys can wait on them
MAX_KILL_CHECKS = 6                # the option stops at 666 kills
MAX_LEVEL = 50                    # "Reach Level 2" .. "Reach Level 50"
DEFAULT_LEVEL_CHECKS = 20         # levels 2 to 21
MAX_LEVEL_CHECKS = MAX_LEVEL - 1  # every level-up the game has (levels 2 to 50)
MAX_ZOMBREX_CHECKS = 8            # "Zombrex Found 1" .. : Zombrex picked up in the world or handed over by the game (not bought)
DEFAULT_ZOMBREX_CHECKS = 4
FREE_ZOMBREX = 7                  # free doses in the game; "Zombrex Found 8" is never used (its id is kept)


def kill_location(kills: int) -> str:
    return f"Kill {kills:,} Zombies"


def level_location(level: int) -> str:
    return f"Reach Level {level}"


def zombrex_location(n: int) -> str:
    return f"Zombrex Found {n}"


# Zombrex posters around the city can be sprayed with any spray paint. The game has 34; 33 count for its own
# achievement (one is only reachable during Case 3-2). Counted in whatever order they are sprayed.
MAX_SPRAY_CHECKS = 33
DEFAULT_SPRAY_CHECKS = 15


def spray_location(n: int) -> str:
    return f"Zombrex Poster Sprayed {n}"


# ------------------------------------------------------------------ Katey's gifts and movie posters
# (the game's internal item name, the name the game shows). Each gift handed to Katey in the safe house is a
# check, counted in whatever order they are given: "Katey's Gift 1" to "Katey's Gift 10".
KATEY_GIFTS = [
    ("BeachBall", "Beach Ball"),
    ("GiantStuffedRabbit", "Giant Stuffed Rabbit"),
    ("GiantStuffedBear", "Robot Bear"),
    ("GiantStuffedDonkey", "Giant Stuffed Donkey"),
    ("WaterGun", "Water Gun"),
    ("GiantStuffedBull", "Giant Stuffed Bull"),
    ("GiantStuffedElephant", "Giant Stuffed Elephant"),
    ("FunnyPainting", "Funny Painting"),
    ("BagofMarbles", "Bag of Marbles"),
    ("PonyOnStick", "Stick Pony"),
]

# (the game's script event when the poster is examined, the combo weapon on the poster). Examining it is the check;
# Chuck still learns the combo card from it as in the normal game.
MOVIE_POSTERS = [
    ("PosterUsed_Paddlesaw", "Paddlesaw"),
    ("PosterUsed_LaserSword", "Laser Sword"),
    ("PosterUsed_HolyArms", "Holy Arms"),
    ("PosterUsed_Tenderizer", "Tenderizers"),
    ("PosterUsed_FreedomBear", "Freedom Bear"),
    ("PosterUsed_BlamBow", "Blambow"),
    ("PosterUsed_SnowballCannon", "Snowball Cannon"),
]


MAX_KATEY_GIFTS = 11              # Katey takes 11 gifts; the eleventh check was added later and has the last location id


def gift_location(number: int) -> str:
    return f"Katey's Gift {number}"


def poster_location(name: str) -> str:
    return f"Movie Poster: {name}"


# ------------------------------------------------------------------ items
ZOMBREX_ITEM = "Zombrex"
ZOMBREX_IN_POOL = 4
ZOMBREX_KEY_ITEM_ID = 85001       # the game's own id for Zombrex

MONEY_FILLERS = {"$1,000": 1000, "$5,000": 5000, "$10,000": 10000, "$25,000": 25000}
PP_FILLERS = {"1,000 PP": 1000, "5,000 PP": 5000, "10,000 PP": 10000}
FILLER_WEIGHTS = {"$1,000": 10, "$5,000": 8, "$10,000": 5, "$25,000": 2, "1,000 PP": 10, "5,000 PP": 8, "10,000 PP": 4}
ALL_FILLERS = list(MONEY_FILLERS) + list(PP_FILLERS)
# Added later (2026-11-17). Item ids must never move, so these get ids after the moves, not among the first fillers.
LATE_MONEY_FILLERS = {"$30,000": 30000, "$60,000": 60000, "$90,000": 90000}
FILLER_WEIGHTS.update({"$30,000": 2, "$60,000": 1, "$90,000": 1})
# Filler is cash and PP, about half and half (user, 2026-11-17: all cash was too much cash).
FILLER_WEIGHTS = {"$1,000": 6, "$5,000": 6, "$10,000": 4, "$25,000": 2, "$30,000": 2, "$60,000": 1, "$90,000": 1,
                  "1,000 PP": 8, "5,000 PP": 6, "10,000 PP": 4}
FILLER_CHOICES = ALL_FILLERS + list(LATE_MONEY_FILLERS)

# Where the 35 Zombrex posters hang: the tracker zone and the position in the game's world, read from the game's
# level files. The checks stay a plain count ("Zombrex Poster Sprayed N"); the places only let the plugin tell
# the tracker which ones are done. No two are closer than 25 units, so the nearest one to Chuck when the spray
# bonus is awarded is the one he sprayed. The order is the index the plugin and the tracker share.
SPRAY_POSTER_PLACES = [
    ('royal_flush', -289.34, 0.15, -82.56),
    ('royal_flush', -230.87, 0.08, -90.67),
    ('royal_flush', -93.75, -0.07, -93.88),
    ('royal_flush', -126.8, 7.57, -74.64),
    ('americana', -431.99, -3.09, -21.19),
    ('americana', -370.82, -3.42, -64.21),
    ('americana', -292.73, -4.31, -26.82),
    ('yucatan', 361.79, 1.63, -358.04),
    ('yucatan', 257.93, -3.5, -241.92),
    ('palisades', 139.45, 0.95, -54.31),
    ('palisades', 176.02, 1.32, -117.82),
    ('palisades', 250.5, 0.89, -131.22),
    ('palisades', 245.87, 8.79, -107.27),
    ('palisades', 237.1, 8.62, -193.78),
    ('atlantica', 97.25, 3.12, -9.34),
    ('atlantica', 25.41, 2.93, -1.19),
    ('atlantica', 17.91, 3.06, 75.04),
    ('south_plaza', -257.08, -0.89, 145.24),
    ('south_plaza', -370.24, -5.98, 155.89),
    ('south_plaza', -230.99, -6.01, 74.33),
    ('arena', -103.8, 10.58, 43.92),
    ('arena', -99.68, 10.61, 8.1),
    ('slot_ranch', -85.36, 0.24, -126.04),
    ('slot_ranch', -14.79, 0.14, -123.21),
    ('food_court', 62.96, 0.13, -186.05),
    ('food_court', 93.77, 0.27, -237.64),
    ('food_court', 64.29, 0.44, -256.05),
    ('fortune_park', -69.39, -0.09, 53.21),
    ('platinum_strip', -141.71, 0.29, -18.69),
    ('silver_strip', -1.29, 1.96, -75.09),
    ('silver_strip', 37.78, 2.12, -48.15),
    ('silver_strip', 147.34, 2.17, -128.2),
    ('platinum_strip', -264.98, -5.67, -29.14),
    ('platinum_strip', -195.38, -2.55, 31.93),
    ('platinum_strip', -370.38, -3.9, 95.11),
]

# Key items that arrive as items. The value is the game's own key item id. The three vehicle keys are taken out of
# the pawnshops by BridgeMission.py (their price is set to 0, the game's own way of saying "not sold here").
# The Maintenance Room Key has its id kept here, but is not placed yet: the game still hands it over in its
# combo-weapon lesson, and that has to be stopped (and seen not to stall the story) first.
VEHICLE_KEYS = {"Sports Car Key": 85022, "SUV Key": 85023, "Chopper Key": 85024}
MAINTENANCE_KEY = "Maintenance Room Key"
KEY_ITEMS = {**VEHICLE_KEYS, MAINTENANCE_KEY: 85019}

NAKED_TRAP = "Naked Trap"                 # Chuck is stripped to his underwear; he can dress again straight away
AMBUSH_TRAP = "Ambush Trap"               # enemies appear around Chuck: 2 mercenaries, else 3 looters, else 12 zombies,
                                          # whichever the area he is in has available at that hour
WRONG_NUMBER_TRAP = "Wrong Number Trap"   # the phone rings: "Frank?" "No? This is Chuck." "My bad, wrong number."
# Item ids follow this order. None marks a trap dropped in 1.1 (Butterfingers, Sickness): its id stays empty so nothing after it moves.
TRAP_ID_ORDER = [NAKED_TRAP, None, AMBUSH_TRAP, WRONG_NUMBER_TRAP, None]
TRAPS = [name for name in TRAP_ID_ORDER if name]
# Added in 1.1 (after every older item, so no item id moves): Chuck can't jump for a while.
HEAVY_BOOTS_TRAP = "Heavy Boots Trap"
HEAVY_BOOTS_SECONDS = 20

# Id space kept free for item groups that are planned but not in the pool yet, so ids never move when they arrive.
# Chuck's five stats as items. Each item adds one, up to the game's own limit for that stat. By default the stat
# gains from levelling up are taken away (see the level_up_stats option), so these are how Chuck gets stronger.
# The first two keep their place in this list: item ids follow its order.
HEALTH_UPGRADE = "Health Upgrade"
INVENTORY_SLOT = "Inventory Slot"
ATTACK_UPGRADE = "Attack Upgrade"
SPEED_UPGRADE = "Speed Upgrade"
THROW_UPGRADE = "Throw Upgrade"
# name -> where the stat is in the plugin's stats block
UPGRADE_ITEMS = {HEALTH_UPGRADE: 0x5C, INVENTORY_SLOT: 0x60, ATTACK_UPGRADE: 0x54, SPEED_UPGRADE: 0x58, THROW_UPGRADE: 0x64}
# where the stat is -> the most the game allows
UPGRADE_CAPS = {0x5C: 12, 0x60: 12, 0x54: 7, 0x58: 3, 0x64: 5}
# name -> (most that may be in the pool, how many by default). A new game starts with 4 health blocks and 4 slots;
# the defaults are enough to take every stat to its limit. Extra ones do nothing once the limit is reached.
UPGRADE_POOL = {HEALTH_UPGRADE: (8, 8), INVENTORY_SLOT: (8, 8), ATTACK_UPGRADE: (7, 6), SPEED_UPGRADE: (3, 3),
                THROW_UPGRADE: (5, 4)}

# The game's 50 combo cards, in the game's own card order (CardIndexNumber in its item data; names from its text).
# (name, card number)
COMBO_CARDS = [
    ("Drill Bucket", 0), ("I.E.D.", 1), ("Molotov", 2), ("Pole Weapon", 3), ("Air Horn", 4),
    ("Gem Blower", 5), ("Fountain Lizard", 6), ("Hacker", 7), ("Ripper", 8), ("Electric Chair", 9),
    ("Flaming Gloves", 10), ("Heliblade", 11), ("Fire Spitter", 12), ("Beer Hat", 13), ("Sticky Bomb", 14),
    ("Driller", 15), ("Defiler", 16), ("Hail Mary", 17), ("Freezer Bomb", 18), ("Knife Gloves", 19),
    ("Roaring Thunder", 20), ("Super Slicer", 21), ("Handy Chipper", 22), ("Dynameat", 23), ("Electric Rake", 24),
    ("Parablower", 25), ("Boomstick", 26), ("Auger", 27), ("Infernal Arms", 28), ("Porta Mower", 29),
    ("Super B.F.G.", 30), ("Tesla Ball", 31), ("Spear Launcher", 32), ("Blitzkrieg", 33), ("Flamethrower", 34),
    ("Rocket Launcher", 35), ("Tenderizers", 36), ("Plate Launcher", 37), ("Blazing Aces", 38), ("Exsanguinator", 39),
    ("Power Guitar", 40), ("Burning Skull", 41), ("Laser Sword", 42), ("Blambow", 43), ("Holy Arms", 44),
    ("Freedom Bear", 45), ("Paddlesaw", 46), ("Snowball Cannon", 47), ("Spiked Bat", 48), ("Wingman", 49),
]

# Chuck's fighting moves (names from the game's text, ids 2225 to 2240). The number is the text id less 2225;
# whether the game numbers its moves the same way is not known yet.
# (name, move number)
MOVES = [
    ("Haymaker", 0), ("Jump Kick", 1), ("Double Leg Drop Kick", 2), ("Hands Off", 3), ("Dodge Roll", 4),
    ("Foot Sweep", 5), ("Elbow Drop", 6), ("Front Kick", 7), ("Pick Up", 8), ("Smash", 9),
    ("Field Goal", 10), ("Backdrop", 11), ("Power Bomb", 12), ("DDT", 13), ("Curb Stomp", 15),
]


def combo_card_item(name: str) -> str:
    return f"Combo Card: {name}"


def move_item(name: str) -> str:
    return f"Move: {name}"


COMBO_CARD_ITEMS = {combo_card_item(name): number for name, number in COMBO_CARDS}
MOVE_ITEMS = {move_item(name): number for name, number in MOVES}

# Items Archipelago treats as progression. The message box for these is light purple, as in Archipelago's own text.
PROGRESSION_ITEMS = set(CASE_GATE_ITEMS.values()) | {PROGRESSIVE_GATE}   # stat upgrades are "useful" since 2026-11-24
PROGRESSION_ITEMS = set(PROGRESSION_ITEMS) | {"Maintenance Room Key"}   # an early one, once it is placed

# Pawnshop gift boxes: twenty shelf places, five in each pawnshop, turned into gift boxes by Patch.py.
# Each row: the tracker zone, the check's name, the game's shelf prop, the item the game hands over when the place
# is bought (the price hangs on that name, and it is the same in every shop and on every day), and the price.
# Every price is different, also after the game's own discounts, because the plugin knows a purchase by the money
# that left Chuck's wallet while he stood in a pawnshop. Prices run from $24,000 to $447,000.
PAWNSHOP_BOXES = [
    ("silver_strip", "Silver Strip Pawnshop Gift Basket 1", "ps_north_fireworksbazooka", "FireworksBazooka", 24000),
    ("silver_strip", "Silver Strip Pawnshop Gift Basket 2", "ps_north_flamethrower", "FlameThrower", 128000),
    ("silver_strip", "Silver Strip Pawnshop Gift Basket 3", "ps_north_teslaball", "TeslaBall", 273000),
    ("silver_strip", "Silver Strip Pawnshop Gift Basket 4", "ps_north_heliblade", "HeliBlade", 47000),
    ("silver_strip", "Silver Strip Pawnshop Gift Basket 5", "ps_north_FreezerBomb", "FreezerBomb", 193000),
    ("platinum_strip", "Platinum Strip Pawnshop Gift Basket 1", "ps_south_Dynameat", "Dynameat", 26000),
    ("platinum_strip", "Platinum Strip Pawnshop Gift Basket 2", "ps_south_Molotov", "MolotovBottle", 118000),
    ("platinum_strip", "Platinum Strip Pawnshop Gift Basket 3", "ps_south_Defiler", "Defiler", 150000),
    ("platinum_strip", "Platinum Strip Pawnshop Gift Basket 4", "ps_south_ParaBlower", "ParaBlower", 187000),
    ("platinum_strip", "Platinum Strip Pawnshop Gift Basket 5", "ps_south_PowerGuitar", "PowerGuitar", 365000),
    ("royal_flush", "Royal Flush Plaza Pawnshop Gift Basket 1", "ps_royal_RoaringThunder", "ElectricThunder", 67000),
    ("royal_flush", "Royal Flush Plaza Pawnshop Gift Basket 2", "ps_royal_LaserSword", "LaserLightSword", 285000),
    ("royal_flush", "Royal Flush Plaza Pawnshop Gift Basket 3", "ps_royal_SnowballCannon", "SnowballCannon", 447000),
    ("royal_flush", "Royal Flush Plaza Pawnshop Gift Basket 4", "ps_royal_PoleWeapon", "PoleWeapon", 261000),
    ("royal_flush", "Royal Flush Plaza Pawnshop Gift Basket 5", "ps_royal_GemBlower", "GemBlower", 202000),
    ("palisades", "Palisades Mall Pawnshop Gift Basket 1", "ps_palisades_FireSpitter", "FireSpitter", 89000),
    ("palisades", "Palisades Mall Pawnshop Gift Basket 2", "ps_palisades_KnifeGloves", "KnifeGloves", 121000),
    ("palisades", "Palisades Mall Pawnshop Gift Basket 3", "ps_palisades_PlateLauncher", "PlateLauncher", 291000),
    ("palisades", "Palisades Mall Pawnshop Gift Basket 4", "ps_palisades_Auger", "Auger", 129000),
    ("palisades", "Palisades Mall Pawnshop Gift Basket 5", "ps_palisades_FlamingGloves", "FlamingGloves", 72000),
]
MAX_BOX_CHECKS = len(PAWNSHOP_BOXES)
# Each box's shelf shows its own text, BOX_TEXT_BASE + its index: "Archipelago Gift Basket" until the client writes
# what is inside ("Ann's Hookshot").
BOX_TEXT_BASE = 88806
# The game's own name for the weapon in each box (text ids from the shelves' original DisplayName, in
# PAWNSHOP_BOXES order): with gift boxes off, each box is labelled "<weapon> Gift Basket".
BOX_WEAPON_TEXTS = [50352, 50298, 50796, 50749, 50746, 50737, 50271, 50838, 50395, 50832,
                    50738, 50324, 50835, 50291, 50747, 50739, 50353, 50384, 50825, 50741]
# The texts the mod adds to the game's text table (GameText.py writes them).
GAME_TEXTS = {88801: "Mr. Archipelago", 88802: "Frank?", 88803: "No? This is Chuck.", 88804: "My bad, wrong number.",
              88805: "Archipelago Gift Basket"}
GAME_TEXTS.update({BOX_TEXT_BASE + i: "Archipelago Gift Basket" for i in range(len(PAWNSHOP_BOXES))})
DEFAULT_BOX_CHECKS = MAX_BOX_CHECKS
# Where each pawnshop keeps its Zombrex (x, y, z): standing within 12 units of one of these is "in a pawnshop".
PAWNSHOP_PLACES = [("silver_strip", 39.139, 1.763, -156.495), ("platinum_strip", -205.929, -3.235, 43.035),
                   ("palisades", 266.984, 7.753, -195.046), ("royal_flush", -129.592, 6.958, -113.838)]

RESERVED_COMBO_CARDS = 60
RESERVED_KEYS = 20
RESERVED_UPGRADES = 40
RESERVED_PAWNSHOP_LOCATIONS = 40

# ------------------------------------------------------------------ added in 1.1

# Collectible unlocks: with the option on, each of these categories waits for its item. Logic keeps them for after the
# item, and the client holds a check done earlier until the item arrives.
COLLECTIBLE_UNLOCKS = {"gift": "Katey's Gift Gate", "poster": "Movie Poster Gate", "spray": "Zombrex Poster Gate"}
PROGRESSION_ITEMS = set(PROGRESSION_ITEMS) | set(COLLECTIBLE_UNLOCKS.values())

# The Savior goal: rescue this many survivors. Survivors can die, so the default leaves plenty of room.
# Madison Lainey is killed in the magicians' own introduction (missions.txt: she is never spawned to be rescued),
# so her check is never made. Her entry and id stay.
NEVER_RESCUED = {"Madison Lainey"}
SURVIVOR_COUNT = len(SURVIVORS) - len(NEVER_RESCUED)
DEFAULT_SAVIOR_COUNT = 40
# A survivor can die, and some leave for good when a case begins (Lenny goes when Case 3-1 starts, and with case gates
# that moment is not the player's to choose). Ten are left spare, so a run never hangs on every last one.
SAVIOR_SPARE = 10
MAX_SAVIOR_COUNT = SURVIVOR_COUNT - SAVIOR_SPARE
# Two psychopaths can be lost for good: Ted (Fresh Meat) leaves when Case 3 starts, and Bibi's show (One Hit Wonder)
# hangs on unnamed helper missions that end at noon on the fourth day. Neither holds an item a run needs, and the
# Psychopath Hunter goal never counts on them.
LOSABLE_PSYCHOPATHS = ("Fresh Meat", "One Hit Wonder")
DEFEATED_EVENT = "Psychopath Defeated"
MAX_HUNTER_COUNT = len(PSYCHOPATHS) - len(LOSABLE_PSYCHOPATHS)
DEFAULT_HUNTER_COUNT = 8
RESCUED_EVENT = "Survivor Rescued"


def _price_variants(price: int) -> set:
    """What the plugin accepts as this price: the price itself and the game's discounts (10%, 20%, 10% twice)."""
    return {price, price * 9 // 10, price * 8 // 10, price * 81 // 100}


def basket_prices(percent: int = 100) -> list:
    """The twenty baskets' prices at `percent` of normal, in PAWNSHOP_BOXES order, rounded to $100. Every price stays
    tellable from every other one, also after the discounts, because the plugin knows a purchase by its price."""
    taken: set = set()
    prices = []
    for *_rest, base in PAWNSHOP_BOXES:
        price = max(100, round(base * percent / 100 / 100) * 100)
        while any(abs(v - t) <= 2 for v in _price_variants(price) for t in taken):
            price += 100
        prices.append(price)
        taken |= _price_variants(price)
    return prices


# ---------------------------------------------------------------- area keys (1.1, an option, off by default)
# Eight areas can be locked: every door into one is switched off until its key arrives. The doors are the game's own
# trigger volumes (data/datafile.big, waypoint_<level>.txt: cTriggerVolume with Level = the area), switched off and on
# by name from the bridge mission. A door's name always leads into the same area wherever it is ("Yucatan" in the Food
# Court and in Palisades both lead into the Yucatan), and the plugin never runs an area's lock while Chuck is inside
# it, so a name that is also an exit elsewhere ("LoadingBay") never shuts him in. Exits from rooftops are left alone.
# Doors the story itself switches (STORY_DOORS) are locked but never switched back on by the mod: they come back when
# their area next loads, or when the story opens them.
# area: (key item, the game's level, the word the plugin sees in that level's file names, the doors into it)
AREA_KEYS = {
    "outside": ("Fortune City Key", "LEVEL_FORTUNE_EXTERIOR", "fortune",
                ["ParadiseWalk", "ParadiseWalk1", "ParadiseWalk2", "ParadiseWalk3", "ParadiseWalk4", "ParadiseWalk5",
                 "ParadiseWalk6", "ParadiseWalk7", "ParadiseWalk8", "ProspectPark", "ProspectPark1", "ProspectPark2",
                 "ProspectPark3", "ProspectPark4", "SilverStrip", "SilverStrip1", "SilverStrip2", "SilverStrip3",
                 "LoadingBay"]),
    "south_plaza": ("South Plaza Key", "LEVEL_SOUTH_PLAZA", "south",
                    ["SouthPlaza", "SouthPlaza1", "Hotel_Center", "Hotel_Left", "Hotel_Right"]),
    "americana": ("Americana Casino Key", "LEVEL_AMERICANA_CASINO", "americana",
                  ["AmericanaCasino", "AmericanaCasino1", "AmericanaCasino2", "AmericanaCasino3"]),
    "palisades": ("Palisades Mall Key", "LEVEL_PALISADES", "palisades",
                  ["PalisadesMall", "PalisadesMall1", "PalisadesMall2", "PalisadesTeleport"]),
    "atlantica": ("Atlantica Casino Key", "LEVEL_ATLANTICA_CASINO", "atlantica",
                  ["AtlanticaCasino", "AtlanticaCasino1", "AtlanticaCasino2", "AtlanticaCasino3", "AtlanticaCasino4"]),
    "yucatan": ("Yucatan Casino Key", "LEVEL_YUCATAN_CASINO", "yucatan",
                ["YucutanCasino", "YucutanCasino1", "YucutanCasino2", "Yucatan", "Yucatan1", "Yucatan2", "YucatanExit"]),
    "food": ("Slot Ranch Key", "LEVEL_FOOD_BARN", "slot_ranch",
             ["SlotRanch", "SlotRanch1", "SlotRanch2", "SlotRanch3", "FoodCourt", "FoodCourt1", "FoodCourt2"]),
    "underground": ("Underground Key", "LEVEL_UNDERGROUND", "underground",
                    ["UndergroundLadder", "UndergroundAccess", "Underground"]),
}
# The story switches these itself (missions.txt: cMissionDisable/Enable/HideTriggerVolume).
STORY_DOORS = {"LoadingBay", "SouthPlaza", "SouthPlaza1", "Hotel_Center", "Hotel_Left", "Hotel_Right",
               "AmericanaCasino", "AmericanaCasino1", "PalisadesTeleport", "Underground"}
AREA_KEY_NAMES = [key for key, _level, _word, _doors in AREA_KEYS.values()]
# How the areas join (the doors in the waypoint files, both ways). Areas without a key are never locked.
# Only the ways that are open from the start of the game: the story keeps the Arena's doors to the Americana and to
# South Plaza hidden until Case 1-3 (Case1-3AmericanaGate, Case1-3SouthPlaza), and the Underground's doors to the
# streets and the Yucatan need its own access key, handed over after Case 2. Once those open, the streets reach the
# same places anyway. The Underground counts as reached from Royal Flush; nothing is reached through it.
AREA_LINKS = [
    ("safe_house", "royal_flush"), ("royal_flush", "americana"), ("royal_flush", "outside"), ("royal_flush", "food"),
    ("royal_flush", "underground"), ("americana", "outside"), ("arena", "outside"),
    ("south_plaza", "outside"), ("atlantica", "outside"), ("atlantica", "palisades"),
    ("yucatan", "outside"), ("yucatan", "food"), ("yucatan", "palisades"),
    ("food", "outside"), ("palisades", "lab"),
]
AREAS = sorted({area for link in AREA_LINKS for area in link})
# Tracker zones to areas (the three outdoor zones are one level; the hotel is South Plaza's roof).
ZONE_AREAS = {"fortune_park": "outside", "silver_strip": "outside", "platinum_strip": "outside", "hotel": "south_plaza",
              "slot_ranch": "food", "food_court": "food", "safe_house": "safe_house", "royal_flush": "royal_flush",
              "americana": "americana", "arena": "arena", "south_plaza": "south_plaza", "atlantica": "atlantica",
              "palisades": "palisades", "yucatan": "yucatan", "underground": "underground"}
# Checks whose own mission reaches past their zone (missions.txt): every area each needs. The Paynes' feud: Camille
# is found in Atlantica and Lillian on the hotel roof. Lenny is found in the Yucatan, Vikki in Americana.
LOCATION_AREAS = {"Rescue Camille Payne": ["south_plaza", "atlantica"], "Rescue Lillian Payne": ["south_plaza", "atlantica"],
                  "Rescue Lenny Mooney": ["yucatan"], "Rescue Vikki Taylor": ["americana"]}
# The areas each case's own missions use (missions.txt, rooftops counted as the area they are reached from). A case
# waits, like for its gate, until it can reach all of them, so its clock never runs while one is locked. Case 1 too:
# its clock waits at 7:00 on the first day. Case 7 includes The Facts (Yucatan's roof).
CASE_AREAS = {
    # Case 1: until Case 1-3 the Arena's doors to Americana and to South Plaza stay hidden (Case1-3AmericanaGate,
    # Case1-3SouthPlaza), so Case 1-2 reaches South Plaza from the street.
    1: ["south_plaza", "americana", "arena", "outside"],
    2: ["palisades", "underground"],
    3: ["americana", "outside", "food", "yucatan"],
    4: ["yucatan"],
    5: ["outside", "south_plaza"],
    6: ["outside", "underground"],
    7: ["palisades", "south_plaza", "underground", "lab", "outside", "yucatan"],
}
CASE_1_START = 25200
# The clock waits for the story. Every case's own missions end at a fixed time on the game's clock, and so do the
# helper missions its set pieces hang on (the drills of Case 3-2, the fights of Case 2-2, TK's dose...), named or
# not (missions.txt: StartTime + Duration). So "cases never run out" works by the clock itself: it stops just before
# the end of the earliest of these not yet finished, the way it stops at a case's gate, and nothing of that case can
# time out. Katey's first dose is in the list too (with area keys the clock only starts for it once Case 1's keys are
# in). The Facts ends with its escape (TheFactsEscape, 30 seconds before the mission's own end).
# (the game's mission, the case its stretch of the clock belongs to, when it ends, what the player is told to do)
CASE_ENDS = [
    ("Zombrex1GiveZombrex", 1, 28800, "give Katey her Zombrex"),
    ("Case1-1", 1, 32400, "finish Case 1-1"), ("Case1-2", 1, 61200, "finish Case 1-2"), ("Case1-3", 1, 61200, "finish Case 1-3"),
    ("Case1-4", 1, 61200, "finish Case 1-4"), ("Case2-1", 2, 73800, "finish Case 2-1"), ("Case2-2", 2, 106200, "finish Case 2-2"),
    ("Case3-1", 3, 126000, "finish Case 3-1"), ("Case3-2", 3, 162000, "finish Case 3-2"), ("Case4-1", 4, 183600, "finish Case 4-1"),
    ("Case5-1", 5, 244800, "finish Case 5-1"), ("Case5-2", 5, 273600, "finish Case 5-2"), ("Case6-1", 6, 295200, "finish Case 6-1"),
    ("Case6-2", 6, 320400, "finish Case 6-2"), ("Case6-3", 6, 320400, "finish Case 6-3"), ("Case6-4", 6, 320400, "finish Case 6-4"),
    ("Case7-1", 7, 345601, "finish Case 7-1"), ("Case7-2", 7, 345601, "finish Case 7-2"), ("Case7-3", 7, 345601, "finish Case 7-3"),
    ("TheFacts", 7, 370772, "finish The Facts"), ("Overtime", 7, 388806, "finish Overtime"),
]
# The keys Case 1 needs, placed early in the player's own world so a run never starts by waiting on someone else.
EARLY_AREA_KEYS = ["South Plaza Key", "Americana Casino Key", "Fortune City Key"]
# Keys an area needs beside its own. South Plaza's doors from the street stay shut until Case 1-1 is done
# (SouthPlazaLockedDoors), and Case 1 only begins with all three of its keys.
AREA_NEEDS = {"south_plaza": EARLY_AREA_KEYS}


def open_areas(keys) -> frozenset:
    """The areas Chuck can reach from the safe house with these area keys."""
    return _open_areas(frozenset(keys))


def _reach(keys: frozenset) -> frozenset:
    key_of = {area: entry[0] for area, entry in AREA_KEYS.items()}
    reached, todo = {"safe_house"}, ["safe_house"]
    while todo:
        here = todo.pop()
        for a, b in AREA_LINKS:
            for there in ((b,) if a == here else ()) + ((a,) if b == here else ()):
                if there not in reached and (there not in key_of or key_of[there] in keys) \
                        and all(key in keys for key in AREA_NEEDS.get(there, ())):
                    reached.add(there)
                    todo.append(there)
    return frozenset(reached)


_REACH_CACHE: dict = {}


def _open_areas(keys: frozenset) -> frozenset:
    found = _REACH_CACHE.get(keys)
    if found is None:
        found = _REACH_CACHE[keys] = _reach(keys)
    return found


# Movie posters, by the zone they hang in (as the tracker has them).
MOVIE_POSTER_ZONES = {"Paddlesaw": "silver_strip", "Laser Sword": "platinum_strip", "Holy Arms": "atlantica",
                      "Tenderizers": "royal_flush", "Freedom Bear": "yucatan", "Blambow": "food_court",
                      "Snowball Cannon": "palisades"}
# Counted checks (Zombrex posters sprayed, Zombrex found) need enough of their spots in reach: spray N needs N + 1
# posters within reach (one only opens in Case 3-2). Zombrex beyond the one free dose in Royal Flush (and what the
# story hands over) need every area.
OPEN_ZOMBREX_FINDS = 1


def sprays_in_reach(areas) -> int:
    return sum(1 for place in SPRAY_POSTER_PLACES if ZONE_AREAS.get(place[0]) in areas)


PROGRESSION_ITEMS = set(PROGRESSION_ITEMS) | set(AREA_KEY_NAMES)


# ---------------------------------------------------------------- teleport (1.1, the client's /warp)
# Where /warp sends Chuck: the game loads the area and puts him at one of its own arrival points (the ones its doors
# use, from the waypoint files), through the bridge mission's "AP_Warp_<index>" (cMissionLoadLevel). The streets get
# three: Fortune Park, Silver Strip ("North Strip") and Platinum Strip ("South Strip").
# (name, area, the game's level without "LEVEL_", arrival point)
WARP_POINTS = [
    ("Safe House", "safe_house", "SAFEHOUSE", "BoilerRoomEntry"),
    ("Royal Flush Plaza", "royal_flush", "ROYAL_FLUSH", "Exit_Safehouse"),
    ("Americana Casino", "americana", "AMERICANA_CASINO", "EntryRoyalFlushPlaza"),
    ("Fortune City Arena", "arena", "ARENA_BACKSTAGE", "EntryAmericanaCasino"),
    ("South Plaza", "south_plaza", "SOUTH_PLAZA", "EntryArena"),
    ("Fortune Park", "outside", "FORTUNE_EXTERIOR", "EntryAtlanticaCasino"),
    ("Silver Strip", "outside", "FORTUNE_EXTERIOR", "EntrySlotBarn"),
    ("Platinum Strip", "outside", "FORTUNE_EXTERIOR", "EntryAmericanaCasino"),
    ("Slot Ranch Casino", "food", "FOOD_BARN", "EntryRoyalFlushPlaza"),
    ("Yucatan Casino", "yucatan", "YUCATAN_CASINO", "EntryFoodCourt"),
    ("Palisades Mall", "palisades", "PALISADES", "EntryYucutan"),
    ("Atlantica Casino", "atlantica", "ATLANTICA_CASINO", "EntryFortunePark"),
    ("Underground", "underground", "UNDERGROUND", "EntryRoyalFlush"),
]
# The areas Chuck may warp from, by the exact name the plugin works out for each level (what its lighting files'
# names share; from each level file's ContextFileName list in datafile.big). Never from a boss fight, a rooftop or
# the TIR stage (their own scripts expect him to leave their way): the rooftops read "fortune_exterior" or
# "yucatan_roof", the TIR stage "arena_stadium", TK's fight "arena_battle". Slot Ranch and the Food Court are one
# level, "slot_ranch". Seen in game so far: "safehouse" and "royal_flush".
WARP_FROM = ["safehouse", "royal_flush", "americana", "arena", "south_plaza", "fortune", "slot_ranch", "yucatan",
             "palisades", "atlantica", "underground"]

# Research parts for the next game session (fired by hand with the plugin's "fire" command): Chuck states whose
# effect is not known for sure. Candidates for Heavy Boots (no jumping) and for giving Chuck his controls back
# after an outfit change without its animation. The story's states come in on/off pairs (1/2 attacks, 5/6
# invulnerable, 11/50 weapon), and 41, 44 and 45 are never used, so they are the likeliest "no jumping".
RESEARCH_CHUCK_STATES = [1, 2, 4, 37, 41, 43, 44, 45, 49, 50, 53, 72]
JUMP_OFF_STATE = 44   # Heavy Boots: still a guess until the game session confirms it
JUMP_ON_STATE = 43    # the story's "EnableJump" (Case 7, safe house)
