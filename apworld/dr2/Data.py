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
KILL_MILESTONES = [50, 100, 250, 500, 750, 1000, 1500, 2000, 3000, 4000, 5000, 7500, 10000, 15000, 20000]
DEFAULT_KILL_MILESTONES = 8
MAX_KILL_CHECKS = 8                # the option stops at 2,000 kills; the higher ones keep their ids but are never used
MAX_LEVEL = 50                    # "Reach Level 2" .. "Reach Level 50"
DEFAULT_LEVEL_CHECKS = 20         # levels 2 to 21
MAX_LEVEL_CHECKS = MAX_LEVEL - 1  # every level-up the game has (levels 2 to 50)
MAX_ZOMBREX_CHECKS = 8            # "Zombrex Found 1" .. : Zombrex picked up in the world or handed over by the game (not bought)
DEFAULT_ZOMBREX_CHECKS = 4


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
# the pawnshops by tools/build_ap_mission.py (their price is set to 0, the game's own way of saying "not sold here").
# The Maintenance Room Key has its id kept here, but is not placed yet: the game still hands it over in its
# combo-weapon lesson, and that has to be stopped (and seen not to stall the story) first.
VEHICLE_KEYS = {"Sports Car Key": 85022, "SUV Key": 85023, "Chopper Key": 85024}
MAINTENANCE_KEY = "Maintenance Room Key"
KEY_ITEMS = {**VEHICLE_KEYS, MAINTENANCE_KEY: 85019}

NAKED_TRAP = "Naked Trap"                 # Chuck is stripped to his underwear; he can dress again straight away
BUTTERFINGERS_TRAP = "Butterfingers Trap"  # Chuck drops what he is holding
AMBUSH_TRAP = "Ambush Trap"               # enemies appear around Chuck: 2 mercenaries, else 3 looters, else 12 zombies,
                                          # whichever the area he is in has available at that hour
WRONG_NUMBER_TRAP = "Wrong Number Trap"   # the phone rings: "Frank?" "No? This is Chuck." "My bad, wrong number."
SICKNESS_TRAP = "Sickness Trap"           # Chuck is sick and stops to throw up now and then
TRAPS = [NAKED_TRAP, BUTTERFINGERS_TRAP, AMBUSH_TRAP, WRONG_NUMBER_TRAP, SICKNESS_TRAP]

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

# Pawnshop gift boxes: twenty shelf places, five in each pawnshop, turned into gift boxes by tools/build_ap_shops.py.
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
# The texts the mod adds to the game's text table (tools/patch_game.py writes the same).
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
