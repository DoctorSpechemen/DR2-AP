# DR2AP research notes

Findings from the 2026-11-15 session. Everything here was observed on the Steam build of
Dead Rising 2 (`deadrising2.exe`, image base `0x00400000`, no address randomization seen).
Addresses are absolute; subtract `0x400000` for an offset into the image.

Nothing below has been checked against any other build of the game. Before release, the fixed
addresses should be replaced with pattern searches, the way ClownDR2Fix finds its hook points.

## Game data (`data/datafile.big`)

- Archive format: header (`magic, ?, file size, entry count, index offset, names offset`), then
  28-byte entries (`name offset, hash, packed size, unpacked size, data offset, alignment 0x800, flag`).
  Each packed file is a 4-byte big-endian unpacked size followed by a zlib stream (window 4096).
- `tools/unpack.py` and `tools/repack.py` in this folder handle it (Python 3, no extra packages).
  An unmodified round trip is byte-identical.
- `missions.txt` is the script language: 324 mission definitions. `items.txt` defines every item.
- Confirmed in game: item placement edits (drill bucket in `safehouse.txt`) apply to existing saves.
  Mission script edits (pawnshop price) apply only to a game where that script has not run yet.
- Pawnshop stock and prices: `cMissionPawnShopAddItem` entries in `PawnShop_1` to `PawnShop_4`.
- Changing `PawnShopScoop`'s `StartTime` lets the shop open but loses the phone call. Leave it alone.
- Each save slot has its own level, PP and money. Costume unlocks are NOT per slot (see below).

## Player stats block

Route: `[0x00DDE9A8]` -> manager; `[manager + 0x8]` -> stats block. The block starts with the
marker `0x00CB5880`. The route held across restarts and across loading a save.

| Offset | Type | Meaning |
|---|---|---|
| +0x08 .. +0x1F | bytes | Costume unlock switches, index 0 to 23 (knight beard 9, knight boots 11) |
| +0x20 | int | Probably level |
| +0x24, +0x28 | int | PP (kept twice) |
| +0x2C | float | Health, 100 per block. Writing it works and the HUD follows |
| +0x38 | int | Zombie kills |
| +0x70 | int | Money |
| +0x74, +0x78, +0x7C | int | Money earned / spent / earned from one source (unconfirmed) |

Loading a save restores this block in place. Writing 0 to health kills Chuck after about three
seconds, with an odd animation; a proper kill should go through the damage code.

## Game routines (call on the main thread)

`this` is passed in `ecx`. All of these clean up their own arguments.

| Address | Call | Notes |
|---|---|---|
| `0x00842060` | `ChangeMoney(this=stats, amount, setInsteadOfAdd, sourceType)` | Updates the HUD. Confirmed |
| `0x00845EC0` | `AwardPP(this=stats, amount, labelTextId, flag, flag)` | Adds PP. No popup seen when called by us |
| `0x00845FD0` | `AwardPPSimple(this=stats, isSurvivorBonus, amount)` | Wrapper around the above |
| `0x00842CD0` | `GiveKeyItem(this=stats, itemId, 0)` | Confirmed with Zombrex (85001) |
| `0x00842DB0` | `(this=stats, itemId)` | Next to GiveKeyItem in the script code; probably removes a key item. Untested |
| `0x00842F60` | `SetUnlock(this=stats, index, on)` | Writes the costume unlock switch. Untested |
| `0x00636DA0` | `WearClothing(player, clothingDefinition, flag)` (caller cleans up) | Confirmed: naked outfit trap |
| `0x004187B0` | `Transaction(this, player?, amount, 0)` | Used by shops and pickups |
| `0x0040B190` | `SendMessage(this=messenger, message*)` | The game's internal messenger |
| `0x004511D0` | `OnHealthChanged(this, player, old, new)` | Only announces; does not change health |

- Script action handlers for `cMissionSetChuckState` sit around `0x0070AD60` to `0x0070AE60`,
  one short block per state. `GiveKeyItem` was found there. The rest are unmapped and are the
  likely route to the remaining traps.
- Main-thread hook point: the call at `0x008C4FBB` (pattern `E8 ? ? ? ? ? ? ? ? 8B 0D ? ? ? ? 83 C4 ? 57`),
  the same one ClownDR2Fix uses to poll controllers.
- Graphics device: pattern `A3 ? ? ? ? A3 ? ? ? ? C3 33 C0` gives the graphics object pointer;
  the Direct3D 9 device is at `+0x198`. The message box hooks `Present` (slot 17).

## Player object

- Seen at `0x28FC0CE0` this session (changes every launch). It appears as a value in many messages.
- `[player + 0xD82C]` -> a data object used by the damage code.
- Clothing definitions are separate objects; their addresses also change every launch and need
  to be looked up by name.

## Internal messages

A message is `[+0] 0x00C81854, [+4] kind, [+8...] data`. Listening at `0x0040B190` sees them all.

| Kind | Data | Meaning | Confidence |
|---|---|---|---|
| 0x06 | | Player died | Seen twice, both deaths |
| 0x0B | amount | Money transaction: negative paid, zero free pickup, positive gained | Confirmed |
| 0x13 | key item id | Key item received (85001 Zombrex, 85017 Underground Access Key, 85019 Maintenance Room Key) | Confirmed |
| 0x15 | text | `"<mission DisplayName id> Activated"` / `"... Completed"` | Confirmed |
| 0x1A | player, old, new | Health changed (floats) | Confirmed |
| 0x2C | piece name | Clothing piece put on, one message per body slot | Confirmed |
| 0x5F | label id, amount | PP awarded. Label 2930 = survivor joined (5,000), 3104 = survivor rescued (10,000) | Confirmed |
| 0x61 | amount | Money changed | Confirmed |
| 0x62 | text id, ?, level | 3102 = level up (third value is the new level), 3146 = combo card acquired | Seen once each |
| 0x63 | survivor record, status | Survivor event: status 0 joined, 2 rescued. Name (`srv_...`) is text at record `+0x18` | Confirmed |
| 0x6B | text | A name, e.g. `rebecca_chang`, `central_security`; looks like cutscenes or notebook entries | Guess |
| 0x6E | small numbers | Appeared at two case completions | Guess |
| 0x43, 0x47 | | Appeared when a save was loaded after dying | Seen once |

Mission ids come from `DisplayName` in `missions.txt` (Case 1-1 = 81551, 1-2 = 81552, 1-3 = 81553,
1-4 = 81554). Missions without a `DisplayName` (e.g. `Zombrex1_Survivor`) do not announce this way.
Some missions share an id with their own sub-steps and fail variants; whether "Completed" fires
once per real completion is not yet confirmed. No "Failed" text has been seen yet.

## Open questions

- A natural-looking kill for DeathLink (damage routine instead of writing health).
- Looking up the player and clothing definitions by name at startup.
- Mapping the other `cMissionSetChuckState` handlers (drop item, etc.) for traps.
- Spawning zombies, looters and teleporting on demand.
- Combo cards, area keys, health and inventory upgrades as items.
- Psychopaths, combo weapons built, magazines, PP level-ups as checks.
- A save-stored counter for resyncing money/PP/Zombrex after a reload.
- Holding costume unlocks off until received (they carry over between save slots).
- Custom text for the "AP is calling..." trap (`data/frontend/str_en.bcs`).

## Message kinds are not unique

Several messengers share the one send routine, and their kind numbers overlap: kind 0x15 also arrives from
`exe+0x53226` carrying unrelated data. The plugin therefore checks what a message carries (the text, the
player object, a `srv_` name, the sender's address) and never trusts the kind number alone.

## The mission script can do most of what the mod needs (found 2026-11-15, from `missions.txt`)

`cMissionSetChuckState` values seen in the game's own missions:

| State | Value | Does |
|---|---|---|
| 7 | | Full health |
| 9 | amount | Give money |
| 10, 24, 73 | amount | Give PP (different popups) |
| 18 | | Drop the held item |
| 19 | card id | Give a combo card (ids seen: 36, 42, 44, 45, 46, ...) |
| 20 | key item id | Give a key item |
| 35 | | Empty the inventory |
| 58 | | Survivor mutiny (not wanted) |

Other actions that exist in the script language and so have handlers in the game: `cMissionLoadLevel`
(`Level`, `LevelSpawnPoint`: moves the player to a named entrance of another area), `cMissionTeleportPlayer`,
`cMissionSpawnZombie` (`ZombieType` may be `looter`), `cMissionAdjustZombieTuning`, `cMissionPhoneCall`,
`cMissionSetClock`, `cMissionPauseClock`, `cMissionSetMissionState`, `cMissionPrereq` with
`cMissionObjectiveEvent` (a mission can wait for a named event).

Plan that follows from this: the mod adds its own mission (`AP_Bridge`, appended to `missions.txt` by
`tools/build_ap_mission.py`) holding one action per trap, each behind a named event (`AP_Drop`, `AP_Rage`,
`AP_Call`, `AP_Horde`, `AP_Looters`, `AP_Tele1` to `AP_Tele7`). The plugin then needs only one thing from the
game: a way to send a named event, or to run one of those action objects directly. Case gates can use the same
idea (a case's countdown mission waits for an event such as `AP_Case2`).

`AP_Bridge` also gives $777 forty seconds after it starts. That is a test (does a mission added by the mod run,
also on an existing save?) and must be removed before release.

## Text table

`data/frontend/str_en.bcs`: `uint32 count`, ids (ascending), offsets, zero-ended UTF-8 texts, zero padding.
`tools/strings_tool.py` rebuilds it byte for byte and can add texts. Added for the phone trap: 88801 "AP",
88802 "Sorry, wrong number.".

## Survivors and psychopaths

`cMissionObjectiveNPCJoin` in a survivor mission names the survivors that belong to it (internal names such as
`srv_esther`); `cSurvivorItem` in `items.txt` gives each one's display name. The world's `Data.py` lists all 65
with the clock time their mission opens. Some survivors exist in several outfits (`srv_jack_0` ... `srv_jack_4`);
the plugin treats them as one person.

## Core 1.14 (the Archipelago link)

See the top of `Ap.inc`. Confirmed in game on 2026-11-15: item delivery, kill / level / case / survivor /
Zombrex checks, DeathLink both ways, Naked trap, Wrong Number call, the zombie spawn, the follower count.

- Cases, psychopaths, The Facts and Overtime are read from mission state (below), not from text messages.
- Nothing is delivered unless the mod's own mission `AP_Bridge` has been running for three seconds
  ("live"). That is false at the main menu and through every load.
- A trap that cannot run when it arrives is owed and retried every ten seconds.
- A DeathLink sets health to 0; Chuck only dies at his next hit or landing. The death it causes is not sent
  back out, however late it comes.
- Not detected yet: Katey's gifts and movie posters (both options are off by default for that reason).

## Rules learned the hard way

- **Never edit one of the game's own missions.** Saves made before the edit show as "corrupt" in the load
  menu (seen twice with an edit to `GiftsForKatie`). Adding parts to, and removing parts from, our own
  `AP_Bridge` mission did not have that effect on saves made with an earlier version of it.
- **The data file must not change during a playthrough** once this ships.
- Changing a *value* inside one of the game's missions did not upset saves: until 2026-11-15 the data file
  carried a leftover test edit (the sports car key at $1 in four pawnshops). It is gone now; the data file
  is built from the game's untouched `missions.txt` plus `AP_Bridge`, and nothing else in the archive differs.
- **`cMissionSetChuckState 19` (give combo card) is not used**: a save made after it crashed on load.
- **`cMissionSetChuckState 18` deletes the held item**; it does not drop it.
- **A scripted `cMissionLoadLevel` moves Chuck only.** Followers stay behind even with `MoveAllSurvivors`
  and even with the door flag set by hand. The Wrong Floor trap was removed for this reason.
- **Build with the game closed.** Switching away from the game for a build once left a black screen.
- Nothing counts as working until it has survived a save and a reload.

## Mission state (found 2026-11-15)

Mission definitions start with `0x00C8F0CC`. `+0x1C` name, `+0x44` start time, `+0x48` duration,
`+0x104` running copy. Running copy: `+0x04` game time started, `+0x08` state (0 not started, 1 running,
2 finished, 3 failed or expired), `+0x20` the mission system. Mission system `+0x34` = the player object.
Everything is rebuilt when a save loads. Script node: `+0x0C` first child, `+0x10` next, `+0x14` parent,
`+0x1C` name, `+0x3C` name length. `0x007071F0` RunChildren(this = node, mission system, running copy, 0, 0)
runs the actions under a node. A timer node counts how often it fired at `+0x50`. A spawn node keeps its
position at `+0x40..+0x48`, kind at `+0x50`, count at `+0x54`.

## Followers (found 2026-11-15)

One object starting with `0x00C46028`: a slot of `0xA8` bytes per follower from `+0x0C` (each starts with
that person's body, which starts with `0x00C9A820` and keeps its position at `+0x1C`), and the number of
followers at `+0x82C`. Seen at 0, 1 and 2. The game's own name for it is the "npc party manager".
Survivor message `0x63`: status 0 joined, 2 rescued, 1 seen once when Ted died (probably "died").

## Doors and level loads (found 2026-11-15)

A door and the script action both ask for a level through `0x007AB740` (builds the request) and
`0x00440BE0` (sends it). A door additionally sets the byte at `player + 0x858` first (from the door's own
data, `[door + 0x18] + 0x11C == 0`) and sends a second message built by `0x0079F480(player, door)`
afterwards. Door code is around `0x00628C1E`. The second message is the untested lead for followers.

## Health and damage (found 2026-11-15)

`0x008409E0` SetHealth(this = stats, float) stores the value, capped at 100 x the number of blocks
(`stats + 0x5C`). It is reached through the virtual function at `+0x60` of the player's controller object
(code ending at `0x006F5E6D`), which first sends the "health changed" message. Gunshots go through it.
The routine that decides the hit reaction is one caller further up and not found yet; `probe` now records
32 stack values to reach it.

## Leads from outside (looked up 2026-11-15)

- The Dead Rising wiki's "Modifying PC Dead Rising 2" pages document `missions.txt`, `items.txt`, spawn
  points and a developer debug build: https://deadrising.fandom.com/wiki/Mod:Debug_Mode
- That page lists about 500 setting names the debug build reads from `user.ini`. If the retail game still
  carries those settings, each can be found in the running game by its name and read or written. The
  ones that match what the mod wants: `force_sick_state` (Sickness trap), `force_phone_state` and
  `crank_calling_chuck` (phone), `number_of_player_health_bars` / `override_player_health_bars` (health as
  items), `number_of_player_inventory_slots` / `override_player_inventory_slots` (inventory as items),
  `enable_all_skill_moves` (skills), `disable_death_sequence`, `chuck_in_god_mode`,
  `npc_party_manager_debug_render`, `missions_everything_unlocked`, `get_all_combo_cards`,
  `disable_level_up_message`, `disable_casefiles_popup`.
  First test: `find override_player_health_bars` in the running game, then `refs` on what it finds.
- An Archipelago world exists for Dead Rising Deluxe Remaster (the first game, a different engine). Useful
  only for comparing check and item lists.
- No Archipelago work for Dead Rising 2 itself turned up.

## Saves (found 2026-11-15)

One file holds everything: `<Steam>\userdata\<steam id>\45740\remote\DR2SAVE.DR2S` (303,724 bytes, not
compressed, mostly zeros, no mission names in it). `Documents\My Games\Dead Rising 2\saves` is empty on
the Steam version. Steam Cloud tracks the file (`remotecache.vdf` beside it), so any swapping of saves per
multiworld has to happen while the game is closed. A backup from 2026-11-15 is in `save_backups`.

## From a cheat table for another build of the game (read 2026-11-15, nothing proven on ours yet)

The table was written for a different executable, so its addresses do not apply, but the offsets inside
objects and the byte runs it patches should carry over. `pattern <bytes>` finds a byte run in our game.

Stats block (the same block as ours: kills at `+0x38` and health at `+0x2C` match):

| Offset | What | Most |
|---|---|---|
| `+0x54` | attack upgrades | 7 |
| `+0x58` | speed upgrades | 3 |
| `+0x5C` | health blocks | 12 |
| `+0x60` | item (inventory) slots | 12 |
| `+0x64` | throwing distance upgrades | 5 |
| `+0x70` | money | |

`slots` shows these; `slots health 6` writes one.

Byte runs to look for:

| Bytes | What the table says it is |
|---|---|
| `01 51 20 01 41 1C` | the game clock being advanced (`add [ecx+20],edx` / `add [ecx+1C],eax`): the clock object is `ecx` |
| `8B 48 18 8D 0C D1` | reads the hour of day from `[eax+18]` |
| `F3 0F 11 41 4C` | writes an enemy's health (`[ecx+4C]`, a float) when it is hit |
| `D9 80 08 02 00 00` | reads a survivor's health (`[eax+208]`, a float) |
| `83 83 A0 00 00 00 01` | counts up a survivor's anger at Chuck (`[ebx+A0]`) |
| `D9 41 2C 5E 59` | reads Chuck's health |
| `F3 0F 10 05 ?? ?? ?? ?? ` near a float 110 | Chuck's run speed, a single global float |

## Proven in the game on 2026-11-16 (build 1.12)

**Upgrades.** The stats-block offsets from the cheat table are right on the Steam build: `+0x54` attack,
`+0x58` speed, `+0x5C` health blocks, `+0x60` item slots, `+0x64` throwing distance. Writing one (`slots
health 6`) takes effect at once: a new health block appears empty; a new item slot is usable but the bar
only redraws after the pause screen; the rest show on the stats page. They are saved with the game.
In the save file they sit straight after PP and money: PP, money, attack, speed, health, items, throw.
The save holds one such block per slot (seen at 0x193C8 and 0x31A68).

**The game clock.** `0x004189A0` AddTime(this = clock, days, hours, minutes, seconds) is called once a real
second from `0x004632E3` with seconds = `[0x00D50D00]` (12). The clock object starts with `0x00C3D688`:
`+0x14` days, `+0x18` hours, `+0x1C` minutes, `+0x20` seconds. **Writing `[0x00D50D00]` sets the clock's
speed: 0 stops it, 6 is half speed, 12 is normal** (measured). It is in the game's own data, so the address
does not move. Do NOT clear the byte at clock `+0x24`: the cheat table calls that a freeze, but here it
made the clock run backwards. Still to check: that survivors and mission timers stop with the clock.

**PP bonus notices.** Message `0x5F` (sent from exe+0x445F81): `[0]` = the text id of the label, `[1]` = PP,
repeated at `[5]`. 2911 "POSTER SPRAYED BONUS!" (1,000) for a sprayed Zombrex poster; 3145 "GIFT FOR KATEY
BONUS!" (15,000) for a gift. Others in the text table: 2919 "ALL POSTERS BONUS!", 2936 "ALL GIFTS GIVEN
BONUS!", 2909, 2910, 2912, 2913. Build 1.13 counts the first two into "Zombrex Poster Sprayed n" (33 in
the game for the achievement, 34 exist) and "Katey's Gift n". A level-up also sends `0x62` with id 3146.

**Damage and death.** A hit reaches `0x004ABF80` (this = a damage handler, attacker, victim, hit
description, kind, float damage): it reads health through the victim's health part (victim vtable `+0xB4`
gives the part; part vtable `+0x5C` get, `+0x60` set), stores health minus damage, and when the result is
0 or less sets the byte at part `+0x43E4`. The part is inside the player object at `+0x145AC` (it starts
with `0x00C877A8`; part `+0x4408` points back at the player), so that byte is player `+0x18990`. The
handlers are called by `0x0043C2F0`, which walks a list at `+0xC4` of an object reached through `[x+0x90]`.
**Setting health to 0 and that byte to 1 by hand does not kill Chuck at once**: he still died at his next
landing. The routine that announces the death (message 0x06) is at about `0x00453E00`; a probe at
`0x00453E36` on the next death will show what calls it.

**Saves and our mission.** `AP_Bridge` may grow between saves but must not shrink: a save made with 83
nodes in our block loaded with 49 -> 83 but crashed on load with 42. So the layout shipped in a release is
fixed for that playthrough, and the developer's test save stays on `data/datafile_v11.big`.

## Added in build 1.14 (2026-11-16, not yet run in the game)

- **Items:** "Health Upgrade" and "Inventory Slot" add one to the stats block's count (`+0x5C`, `+0x60`),
  up to 12. World options `health_upgrades` and `inventory_slots`, 0 to 8 each, default 4. Level-ups still
  give theirs as in vanilla.
- **Timer option:** `timer_mode: slowed` writes 6 to the clock's speed while the game is live and the client
  is linked, and puts 12 back when the client goes or the plugin stops. `frozen` is not built and runs as
  slowed. The speed is only written when it currently reads 12 or 6.
- **Message box:** restyled after the game's HUD: a black panel leaning forward, a yellow bar (red for traps
  and DeathLink), heading in Impact italic capitals, text in Arial Bold Italic with black edges, sliding in
  from the left. Headings are now "ITEM RECEIVED", "TRAP" and "DEATHLINK". Texture 720 x 124, per-pixel
  transparency.
- **Counters:** Katey's gifts and sprayed Zombrex posters, from the PP bonus notices (see above).

## Added in builds 1.15 to 1.17 (2026-11-16, not yet run in the game)

- **Upgrades are progression items.** "Health Upgrade" and "Inventory Slot" are now classed as progression in
  the world (`PROGRESSION_ITEMS` in `Data.py`). Nothing in the logic needs them yet.
- **Purple box for progression items.** `Tables.h` items carry a fourth field, 1 for progression. Those
  arrive in a light purple box (`0xAF99EF`, the colour Archipelago's own text uses for progression);
  ordinary items stay yellow, traps and DeathLink red.
- **Logo.** The Archipelago logo sits at the right end of every box, full strength at the top and fading
  evenly to nothing at the bottom rule. Its pixels are in `ApLogo.h` (116 x 116), written by
  `tools/gen_logo.py` from Archipelago's `data/icon.png`; building the plugin does not need Python.
- **Orange box for Case Gate items** (1.16): `0xFF8000`. They are progression too, but get their own colour.
- **Box position** (1.17): rests against the right side of the screen, centre 36% of the way down, with a
  margin of 1.5% of the screen's width. Slides in from off the right edge in 340 ms, waits, slides back out.

## Tracker page (2026-11-16, build 1.18; checked in a browser with sample data, not yet with the game)

Our own tracker, not a PopTracker pack: PopTracker maps only draw plain squares and its layouts have no list or
progress-bar parts, so the design could not be built there.

- **Where it lives:** `apworld/dr2/Tracker.py` (data and a small web server), `apworld/dr2/tracker/` (the page, the
  map picture, Chuck's head), `apworld/dr2/TrackerData.py` (which zone each check is in).
- **How it runs:** the client starts a server on `127.0.0.1` (port 8472, or the next free one) and rebuilds the
  page's data once a second. `/tracker` in the client opens it in the web browser. It serves a fixed list of files
  only. The game's logo is read from the player's own Steam artwork cache; without it the header is plain text.
- **What it shows:** Case Gate items, Chuck's five stats, the counted checks as bars, the map with one pin per zone
  (number available; red outline when all that is left is locked; grey when done), and the selected zone's checks.
- **Zones** come from the game's mission data (`tools/gen_tracker_data.py`): where a survivor is met, or a mission's
  first waypoint. The outdoor level is split into Platinum Strip, Fortune Park and Silver Strip by position, and the
  Food Court's level into Food Court and Slot Ranch Casino. Ten checks are placed by hand (`FIXES`). **Not yet
  reviewed by a person.** The map picture is a poster, not to scale, so pins are per zone and placed by eye.
- **Live data from the game:** the plugin writes `dr2_ap_live.txt` every two seconds while the game is live
  (`health`, `slots`, `attack`, `speed`, `throw`). The page shows "Waiting for the game" when it is older than 15 s.
- **Chuck's area is not reported yet.** The plugin cannot read the current level; that needs finding in the game.
  The page and client already handle an `area LEVEL_...` line (and an optional `pos x z`) in the live file: the head
  appears on that zone and the right-hand panel follows it.

## In-game session 2026-11-17 (build 1.18 running; fixes are in 1.19, not yet built)

- **Confirmed in game:** the four box colours, the slide from the right, the logo; Health Upgrade through the real
  item path; Wrong Number Trap call.
- **Box position:** moved to the lower right (centre 75% down) because case files use the upper right.
  `boxpos <percent>` moves it while the game runs.
- **Health bar redraw, solved.** The on-screen display (starts with `0x00CAEC40`, stats address at +0x1C) keeps its own
  block count at +0x1D8 and only refreshed it when the pause menu closed. `0x007F1E80` (this = the display, no
  arguments) copies the count from stats+0x5C and shows or hides the 12 block pictures. Called by hand it redrew the
  bar at once, going up (10 to 11) and down (11 to 6). A Health Upgrade now adds 100 health and calls it. The fill
  redraws by itself when the health value changes. Health is 100 per block.
- **How it was found:** whole-number search for the count, filtered across three pause menus (97,133 to 921 to 6),
  then a write watch during a pause. Floats were a dead end: the first "hits" were this plugin's own search values
  on its stack (addresses around `0x07E6F5xx`); ignore results there.
- **`mcall` takes its ecx and edx with `0x` in front** (the function address is read as hex without it). Without the
  prefix `1CA82DB0` is read as 1 and the call fails (caught).
- **Clock:** `write 00D50D00 0` froze time on request; the plugin leaves an unknown speed alone and now says so once,
  not twice a second.
- **Speed can be 0**, so the live stats file now accepts 0 for attack, speed and throw.
- The inventory bar probably needs the same kind of refresh; `0x00839D80` (calls `0x0082CC40`, `0x007F1CF0`,
  `0x007F1D70`) sits beside the health one and is the place to look.

## Builds 1.20 and 1.21 (2026-11-17)

- **Confirmed in game on 1.19:** Zombrex pickup check, Katey's gift counter and check (first time), the live stats
  file, health bar redraw found and called from the real item path.
- **Stats no longer come from levelling up** (1.20; option `level_up_stats`, off by default). The plugin holds the
  five stats at `base_XX` (noted per multiworld the first time the game is seen live) plus `up_XX` (upgrade items
  handed out), both in the state file, and writes them back when the game changes one. Loading an older save
  therefore gives upgrades back. New items: Attack Upgrade (+0x54, limit 7), Speed Upgrade (+0x58, limit 3), Throw
  Upgrade (+0x64, limit 5). A Health Upgrade refills health completely, as the unmodified game does.
  The game's level-up screen still announces the stat it no longer keeps.
- **Case hold, first version** (1.21; `option case_gates on`). When the clock is within 120 clock seconds of a
  case's start (`CASE_START_TIMES` in `Data.py`: Case 2 at 70200, 3 at 122400, 4 at 169200, 5 at 241200, 6 at
  291600) and `gate_<case>` is not in the state file, the plugin stops the clock (speed 0) and shows an orange
  "TIME STOPPED" box; the gate item starts it again. The clock object starts with `0x00C3D688` (days +0x14, hours
  +0x18, minutes +0x1C, seconds +0x20). A speed of 0 is only changed back if this plugin set it.
  Not yet done: Case 7 (starts one second after Case 6, so there is no time to hold at); survivors of the held
  band still need the clock to run to appear. Test commands: `gate <case> <0|1>`, `clock`, `clock <day> <hour> <minute>`.
- **Chuck's area:** the door code (call to `0x007AB740` returning to `0x00628CAA`) has the target area's number in
  ebp: Royal Flush Plaza 39 (0x27), Safe House 40 (0x28), seen on four trips. No fixed place in memory was found
  holding the current area (a whole-number search across a door found nothing; the lowercase names at
  `0x00E16F00`, `0x00E17100`, `0x00E17200` are fixed text). Plan: hook the door code and remember the last number.

## Builds 1.22 and 1.23, and a review pass (2026-11-17)

- **Bug fixed: wrong level.** The level-up notice's number (message 0x62, third value) is not Chuck's level: it read
  8 when he reached level 6, and "Reach Level 7" and 8 were sent wrongly. The level is now read from stats+0x20,
  which matched the status screen at levels 5 and 6.
- **Bug fixed: `regive` would have counted held upgrades twice.** While the plugin holds the stats, upgrades,
  case gates, cards and moves are kept in the state file, so `regive` now skips them.
- **Movie posters proven** ("Movie Poster: Tenderizers" sent on use). Posters and Katey's gifts are on by default.
- **Stat hold proven by a save load**, not yet by a level-up: loading an older save, five stats were put back within
  a second. Level 5 to 6 awards only the Molotov card, so no level-up has tried to raise a stat under the hold yet.
- **Combo cards and moves as items** (1.23): 50 cards (`COMBO_CARDS`, the game's `CardIndexNumber` order, names from
  its text ids 2800 to 2849) and 15 moves (`MOVES`, text ids 2225 to 2240). Options `combo_cards_as_items` and
  `moves_as_items`, both off: receiving one is only recorded (`card_<n>`, `move_<n>`); where the game keeps them is
  not found yet. Missions give cards with `cMissionSetChuckState GiveComboCard...`, which was unsafe to call.
- **Test commands:** `pp <amount>` (awards PP the game's way), `snap` and `changes` (remember, then list what
  changed in, the stats block and Chuck's body).
- **Checked against outside sources:** Case 3's start in the data (122400 = 10:00 on day 2) matches the published
  guide's "next case begins at 10:00 am" after the day 2 Zombrex, so mission times are seconds from midnight of day
  1. Chuck's stat limits (7, 3, 12, 12, 5) match the status screen; the Case 1-4 save at level 5 had attack 1, speed
  0, throw 1, so the pool defaults (6, 3, 4 and 8 of health and slots) are enough to reach every limit.
- **Still to verify in the game:**
  - whether the clock's day number is 0 on day 1 (the case hold's sums assume it is; run `clock` and compare with
    the watch before trusting the hold);
  - what a level-up does when the stat it would raise is being held (guides describe level rewards as partly
    random, so the game may or may not keep offering the same stat);
  - the item bar after a level-up's extra slot is taken back (the health bar is redrawn; the item bar is not).
- **Design risk, not a code bug:** with case gates on, a gate item placed on a check the player has already missed
  (a survivor who died or timed out before the clock was held) cannot be reached. The planned "survivors never
  expire" behaviour is what prevents this; until it exists, gates can strand a run.

## Full timers, the fail event and the second clock (2026-11-17 evening, builds 1.24 to 1.31)

Decision (user): a mission's timer bar stays full from the moment it is given, for cases, survivor missions and
psychopaths, until it is done. The clock itself runs on. Survivors can still die. This replaced the first idea
(stop the clock at a case's deadline), which survives only as the test option `cases_clock_stop`.

- **A mission has two sets of times.** The definition (vtable `0x00C8F0CC`): `+0x40` DisplayName text id, `+0x44`
  StartTime, `+0x48` Duration, `+0x104` pointer to the running copy. The running copy (vtable `0x00CD8CC4`):
  `+0x04` when it started, `+0x08` state, `+0x1C` its definition, `+0x28` start, `+0x2C` end.
  The Messages bar is drawn from the definition. The game fails a mission from the running copy's end.
  Shown on Case 1-4: definition start moved, bar refilled, case still failed at its real 17:00; running copy's end
  moved, case lived past 17:00.
- **State 3 means closed, not always failed.** A rescued survivor's "Join" step ends in state 3 when its time is up.
- **The game's own housekeeping runs as missions** (Day1, LootersSpawn, CountDown, SafehouseInventoryDay1 ...).
  They have DisplayName 0 or a low text id. Build 1.26 held them too; from 1.27 only DisplayName 80000 to 89999 is
  touched, and never a mission with "Zombrex" in its name (Katey's dose is a time of day, not a countdown).
- **A load undoes the times and fails overdue missions before the plugin's first turn.** Seen on 1.28: Welcome to
  the Family, alive 2.5 hours past its 19:00, was failed by the next load (running copy back at 68400, state 3).
- **The fail event (the fix, 1.29).** A time-out sends an event whose handler at `0x004E0CBC` does
  `mov ecx,[esi+0x2C]; test ecx,ecx; jz skip`, then calls the fail routine `0x004CEDB0` (thiscall, 3 arguments,
  sets state 3). Found with a write watch on a mission's state and a probe on the routine while Barn Burner and
  Workers Compensation were made to run out. The plugin's hook sits on `0x004E0CBC`: for a covered, running
  mission whose end the clock has reached, it moves the end a full length ahead and clears `[esi+0x2C]`, so the
  game skips the failure. A failure with time left on the clock is not touched (only tested offline).
  The hook is installed only if the five bytes there are `8B 4E 2C 85 C9`.
- **First load after starting the game (1.30):** the clock is normally looked for only once Chuck is in the world,
  so the hook looks for it itself. Log line on a load: "stopped N time-out(s)".
- **Proven in the game on 1.28 to 1.30:** bars full; Case 1-4 and Welcome to the Family outliving real deadlines;
  Case 1-4, Case 2-1 and the psychopath Meet the Contestants finishing and sending checks while held; the Case 2
  gate stopping the clock at 19:28 and `gate 2 1` releasing it; a save made past a deadline loading cleanly on the
  first load; level 6 read correctly from stats `+0x20`.
- **Clock:** day number is 0 on day 1 (checked against the watch). Passing 19:00 plays the nightfall scene
  (`NightZombiesNIS`). Setting the clock past 08:00 on day 2 would skip Katey's dose; do not jump over it.
- **New missions seem to wait for a free place.** Once Bitten, Protester and Chef each started at the moment
  another listed mission ended, not at their own start time. If the list has a limit, missions that never expire
  could hold later ones back. Not measured yet.
- **Sub-missions stay held on purpose.** Join steps (`HEA_GordonJoin1`) and case parts (`Case2-2FailPreMercs`,
  `Case2Gate`) carry their parent's DisplayName and are held with it: letting a part run out while its parent is
  kept alive looked more dangerous than holding it.
- **Second clock (1.31, NOT YET SEEN IN GAME).** While the clock is held at the gate of case N, the plugin's own
  clock runs from the hold through N's band (N's start to the next case's start, never past it) and opens each
  survivor or psychopath mission whose start it has reached, by putting its start just behind the real clock
  (definition `+0x44`, running copy `+0x28` and `+0x2C`). Kept in state as `band_clock_<N>`. Option
  `second_clock`. Unknown: whether the game starts a mission from these numbers while the clock stands still,
  and whether the free-place limit above gets in the way. `open <name>` tries it on one mission by hand.
- **Commands added:** `timers` (every running mission with real end), `mission <name>`, `open <name>`.
- **Other:** the sports car key at $1 persists in saves whose pawnshop script ran under the old test data.
  Alt+F4 left Steam holding the controller; entering and leaving Big Picture released it.
- **Second clock opens only MissionType 3 (survivor) and 4 (psychopath)** (1.32). MissionType is at definition
  `+0x88`. Case 2's band also holds `PreCase3-1` (type 12, a case's name text) and fail handlers (type 8), which
  must not be opened. In Case 2's band the game's data has: OnceBitten 70500, CodeBlue 79200, Chef and
  ChefSurvivors 81000, AnIndustrialFashion 97200, RockHeroes 100800, ShoppingSpree 115200.

## Combo cards and moves (found and proven in game 2026-11-17, build 1.33)

- **Where they are, in the stats block.** Cards: 50 entries of 3 bytes from `+0x280`, in `CardIndexNumber` order;
  first byte 1 = owned, second byte always 1, third byte 1 seen on a card not owned (Laser Sword; probably a combo
  made without its card). Moves: 15 records of `0x1C` bytes, name text id (2225 to 2240) at `+0xDC + 0x1C * i`,
  "learned" flag `0x14` after it. Record order on the test save: 2236, 2226, 2238, 2240, 2232, 2229, 2227, 2230,
  2231, 2225, 2235, 2234, 2228, 2237, 2233. The plugin finds a move by its text id, not its place.
- **How it was found:** `snap`, `pp 40000` (level 6 to 8), `changes`. The level-ups gave the Pole Weapon card
  (card 3) and DDT (2238), confirmed by the player. `+0x68` went 3 to 5 and `+0x318` 0 to 3; not understood,
  not needed.
- **Proven:** setting Gem Blower's owned byte and Curb Stomp's flag by hand: the card showed in the pause menu and
  the move worked at once, with no load. Nothing else had to be told.
- **Built (1.33):** `Combo Card: X` and `Move: X` items are handed over on arrival. With `combo_cards_as_items` /
  `moves_as_items` on, the plugin holds them like the stats: `base_card_<n>` / `base_move_<n>` noted at first
  sight, plus `card_<n>` / `move_<n>` received; anything the game teaches afterwards is undone within a second.
  With the options off, a received one is put back if an older save lost it. Commands `card <n>`, `move <n>`.
  The holding has only been run offline; the giving is what was seen in game.
- **Level and PP:** 123627 PP was level 6; 173627 was level 8.
- **Still not built:** giving weapons (only key items can be given so far).

## The mission queue (seen in game 2026-11-17, late; changes how "never expire" and the second clock behave)

- **A new survivor mission only starts when another one ends.** With full timers on and three listed (Welcome to
  the Family, Workers Compensation, Lush-ious Lady), nothing new started for 55 game hours' worth of due missions:
  not Once Bitten (due 70500), Code Blue (79200) or Chef (81000). The moment Lush-ious Lady was made to run out
  (its end set to the clock, survivors option off), Once Bitten started in the same tick. Earlier the same night:
  Barn Burner started when Welcome to the Family failed; Once Bitten and Protester when Barn Burner failed; Chef
  when Workers Compensation failed. So the game keeps a queue in start-time order and a limit on how many run at
  once (three listed survivor missions is what was seen; psychopaths may count apart). The limit's code is not found.
- **Moving a mission's start numbers does not start it** while the queue is full: An Industrial Fashion, with
  definition `+0x44` and running copy `+0x28`/`+0x2C` moved behind the clock, was still state 0 twenty seconds later.
- **What this means.** Missions that never expire also never make room. A player who leaves three rescues undone
  gets no new ones (and, if psychopaths share the limit, no new psychopaths) until one is finished. Nothing is
  lost, since queued missions cannot run out either, but the list will look stuck. The second clock can only make
  missions due; they still wait for a free place. Raising or removing the limit needs its code: put a write watch
  on the state of the next mission in the queue, free a place, and read where the write came from.
- **Larger money fillers (1.34):** `$30,000`, `$60,000`, `$90,000`, ids after the moves so nothing existing moves.
- **Decision (user, 2026-11-17): leave the mission limit alone.** Players finish missions constantly, so the queue
  rarely fills. No hook on the limit. The second clock's job is therefore to make the held case's missions due, so
  they fill places as they free up while the clock is stopped; it cannot open them by itself.
- **1.35:** when the hold takes back a card or move the game has just taught, the player is told it is an item in
  this multiworld.

## Later the same night (builds 1.35 and 1.36)

- **Correction to "the mission queue":** a new mission also arrives on an area load, not only when another ends.
  Lush-ious Lady (due 50400) started at an area change with Case 1-4, Welcome to the Family, Workers Compensation
  and Meet the Contestants all still listed, while Once Bitten (due 70500) kept waiting. So there is a cap, but
  it is not "three" and it is not pinned down. Decision stands: leave it alone.
- **Seen in game on 1.35:** the Case 2 gate holding again; combo cards and moves as items taking back what a
  level-up teaches (Molotov announced, then gone; the new move did not work).
- **Bug fixed in 1.36:** when a gate hold began with the real clock already inside the band, the second clock
  "opened" an overdue mission twice a second for ever (log spam only). It now leaves alone any mission already
  behind the real clock.
- **Test command trap:** `gate <n> 0` sent in the same file as `aphold` runs before the multiworld is known and
  does not stick. Send it after "linked to the client".
- **Level-up routine `0x00844B70`** (one argument: a "say nothing" flag, tested by `cmp byte ptr [esp+0x1DC], 0` at
  `0x00844CB4` before "LEVEL UP" and at `0x00844E95` before the reward's line, whose text id is in `eax`: 3119
  health, 3120 inventory, 3121 speed, 3122 attack, 3123 ranged, 3146 combo card, 3147 new move). The same routine
  holds the card write (`stats + 0x280 + 3 * n`, then `stats + 0x318` = the card's number). The reward notice goes
  out as message `0x62` from `exe+0x444ECD`; "LEVEL UP" (3102) from `exe+0x444CFC`.
- **1.36: rewards that are taken back are no longer announced** (asked for by the user: "prevent the popup and
  just level them up"). Hooks on both tests: the flag is set for the one reward line and put back before the next
  level's "LEVEL UP". Covers held stats, and cards and moves when they are items. The plugin's own explanation
  box from 1.35 is gone. Not yet seen in game.
- **Beta 1.0 rules in the APWorld:** nothing a run needs is placed on a survivor check; Butterfingers and Sickness
  are never placed; "frozen" timer removed; second clock, cards as items and moves as items off by default.

## Beta 1.0 release candidate (2026-11-17, about 23:00)

- **The real loop ran.** Archipelago 0.6.8, seed generated from `DeadRising2_beta.yaml`, hosted locally, "Dead
  Rising 2 Client" connected, release data file (`datafile_v14.big`, byte-identical to `tools/patch_game.py`'s
  output from the game's original), plugin 1.37, **new game**. In about 25 minutes: 13 checks out (Zombrex posters
  1 to 3, Katey's gifts 1 to 5, levels 2 to 5, Zombrex Found 1, Rescue Denyce Calloway) and 14 items in (Wrong
  Number Trap, Health Upgrade x4, Inventory Slot x3, Attack Upgrade, cash, 1,000 PP). 37 script parts found on
  every load. Starting stats noted as 4, 4, 1, 0, 1. A real level-up tried to raise life and was put back, with
  its "HEALTH INCREASED" line hidden (player confirmed). Not reached in that run: a case finishing, a gate.
- **Seen in game on 1.37:** all five upgrades and `$30,000` through the real item path; a card and a move as real
  items; a gate released by its real item (orange box); upgrades put back after loading an older save; level-ups
  with no reward line; boxes one at a time with warnings and gate items ahead of ordinary ones.
- **Bug found and fixed (1.37): card items refused after the Combo Cards menu was opened.** The second byte of a
  card entry is its NEW mark (1 until looked at), not a constant. The sanity check now only wants 0 or 1 in each
  byte, and a card given by the plugin is marked NEW.
- **Message boxes (1.37):** 6 s each; 3.5 s when more than three are in line (the one on screen counted); line of
  32; traps, DeathLink and case gate boxes go ahead of waiting ordinary ones.
- **APWorld:** PP is no longer placed as filler (items keep their ids). Filler is cash: 1,000 to 90,000.
- **Tracker:** under the gate boxes, one line per missing gate with how many unfound checks belong to that case,
  the next gate marked; a "cards and moves received" group. `gate_rows`, `next_gate`, `cards`, `moves` in the state.
- **Data files on the developer's PC:** the game folder now holds the release file. The old test saves (Case 1-4,
  the 9:01 PM spare) need `data\datafile_v11.big` from the build folder copied back over `data\datafile.big`.
- **Still open for a full release:** a playthrough to the goal; the second clock in game; a real failure with time
  left passing the time-out hook; Chuck's area for the tracker; the item bar redraw; giving weapons; keys and
  pawnshops; Butterfingers and Sickness; an installer; the mission cap.

## Decisions and changes late on 2026-11-17 (plugin 1.38, APWorld)

- **Gates:** Cases 2 to 7. "Case 7 Missions" is the last; once it is received nothing is held again, Overtime
  included. Case gates and the second clock are ON by default; both never-expire options stay on by default and
  carry the warning "missed survivors and psychos will need a load from save, because they are missable!" for
  anyone who turns them off. Full timers stay on to the end of the game.
- **Case 7 gate (1.38, NOT SEEN IN GAME):** Case 7-1 follows Case 6-4 at once (its start in the data is 291601, one
  second after Case 6), so a clock stop cannot hold it. Without the item its start (definition `+0x44`, running
  copy `+0x28`/`+0x2C`) is parked at 590000, and the clock stops once Case 6-4 is finished. Unproven: that a start
  in the future keeps a mission closed.
- **Check counts:** kill milestones stop at 2,000 (8); Zombrex posters default 15 of 33; Katey's gifts 11 (the
  eleventh has the last location id); level checks up to 25 (levels 2 to 26), default 20. 159 locations by default.
- **Filler:** cash and PP, about half each. Ideas not built: full heal, extra Zombrex, a friendly phone call,
  and weapons or food once giving items is solved.
- **Zombrex Found still counts pawnshop purchases.** Wanted: open world only. Needs one purchase seen in the log
  to tell the two apart (the key-item message's caller).
- **Tracker:** checks that cannot be done yet are not listed, only counted ("N more open later"): later cases'
  checks while their gate item is missing, and movie posters before Case 1-1 (the plugin writes `posters_open`
  to the live file). Each zone also shows a line for a Zombrex pickup (Roy's Mart pharmacy in Royal Flush; hidden
  ones at Slot Ranch, Americana, Yucatan and Underground) and for its Zombrex posters (35 placements in the level
  files: Royal Flush 4, Americana 3, Yucatan 2, Palisades 5, Atlantica 3, South Plaza 3, Arena 2, Slot Ranch 2,
  Food Court 3, Fortune Park 1, Platinum Strip 4, Silver Strip 3). Movie posters: Paddlesaw Silver Strip, Laser
  Sword Platinum Strip, Holy Arms Atlantica, Tenderizers Royal Flush, Freedom Bear Yucatan, Blambow Food Court,
  Snowball Cannon Palisades.

## Clean-up pass (2026-11-17, about 23:45; plugin 1.39)

- **Removed from the plugin:** the first "cases never expire" (stopping the clock at a case's deadline), its option
  `cases_clock_stop`, its state and its harness section. `kApCaseDeadlines` stays for the `clock` command's listing.
- **Gate logic checked.** APWorld: Menu -> Case 1 -> ... -> Case 7, each step needing that case's item, so later
  cases need every earlier gate; The Facts and Cases 7-x sit in Case 7's region. Plugin: `kApCaseStarts` for 2 to 6
  (clock stops 120 s before), Case 7 by its own means.
- **Logic fixes from that check:** "Zombrex Found" 5 to 8 were treated as free; they now wait for Cases 2 to 5 (the
  Underground dose and the ones people hand over). "Zombrex Poster Sprayed 33" now waits for Case 3: 35 posters
  exist, two backstage at the arena and one only reachable in Case 3-2, so 32 are sprayable from the start.
- **Options:** Butterfingers and Sickness weights are hidden (still accepted, so older YAML files load).
  `archipelago.json`: world 0.9.0, minimum Archipelago 0.6.0. Setup and game pages rewritten for the beta.
- **Tracker:** an area's checks are grouped (Cases, Psychopaths, Survivors to rescue, Movie posters, Also in this
  area), to-do before done, with the prefix dropped from names.
  out and no longer used by anything: `DR2AP.cpp`, `poptracker/`, `apworld/DeadRising2.yaml` (the old sample; the
  current one is `DeadRising2_beta.yaml`), `data/` (game files) and `save_backups/`.
- **Left in on purpose:** the research commands (`read`, `write`, `mcall`, `probe`, `watch`, `disasm` ...). They
  only act on lines put into `dr2_ap_in.txt` in the game folder by hand. Worth a "developer mode" switch before a
  wide release.

## Keys and pawnshops (2026-11-17, midnight; plugin 1.40, data file v15)

- **Asked for:** the Maintenance Room Key as an early progression item; all vehicle keys as items; the pawnshops
  emptied and restocked with Archipelago items, perhaps with a 3D Archipelago logo.
- **Built (1.40), not seen in game:** `Sports Car Key` (85022), `SUV Key` (85023), `Chopper Key` (85024) are items
  (option `vehicle_keys_as_items`, on), handed over with the routine used for Zombrex. Command `key <id>`.
  `tools/build_ap_mission.py` now sets their price to 0 in all four pawnshops (12 values), the game's own
  "not sold here". The resulting data file is `data/datafile_v15.big`; v14 differs only in those 12 prices.
- **Facts from the data:** each `PawnShop_N` mission lists 44 or 45 `cMissionPawnShopAddItem` entries (Item, Price,
  PriceInflation); price 0 appears for items a shop does not carry. Key items that exist as items: caseofqueens,
  photo, champagne, giftbasket, labsuit, bluetooth, usbdrive, Zombrex, undergroundkey, sportscar, commando,
  chopper, MasterKey, train, superbike.
- **Maintenance Room Key: id kept (85019), item defined as progression, NOT placed.** The game gives it in the
  `ComboIntro` mission with `cMissionSetChuckState { ChuckState = "20", Value = "85019" }` (three places), and the
  same mission tests for it (`ConditionParamater = "85019"`). `ComboPosters` (the movie posters) needs `ComboIntro`
  finished. So holding the key back may stall the combo lesson and with it the posters; that has to be tried in
  the game before the key becomes an item. Then: place one, as an early item (`multiworld.early_items`).
- **Pawnshops as Archipelago shops: not built.** Needs (1) a way to tell which thing was bought: buying a key item
  shows as "key item N received" (seen with the sports car key), so a shop slot could sell a spare key item, but
  only a few unused ones exist; buying an ordinary item has not been looked at; (2) stock changed by values only
  (same number of entries), since adding or removing parts of a game mission breaks saves; (3) reserved location
  ids are already there (`RESERVED_PAWNSHOP_LOCATIONS`). A custom 3D model is a separate, harder job (the model
  format has not been looked at).

## v25 (2026-11-18): builds 1.41 to 1.45, data files v16 and v17

Seen in game today (plugin 1.40, data v15, a true New Game, seed 70368680195384431814):
- New Game does not carry over level or stats (4, 4, 1, 0, 1). Loading another seed's save does.
- The vehicle keys are gone from the Palisades and Platinum Strip pawnshops (v15). The other two shops: not looked at.
- Zombrex posters can be sprayed before the Maintenance Room Key is in hand (four were).
- A Zombrex bought in a pawnshop arrives exactly like one picked up ("key item 85001 received") and was counted as
  "Zombrex Found 2". Fixed in 1.42 by where Chuck stands (see below); not yet seen working in game.
- An Ambush trap that arrives in the safe house runs its script but nothing spawns.
- Health and inventory upgrades are applied at once, but the HUD only redraws them after the pause menu is closed.
- **Case 1-3 failed the moment Case 1-2 was finished at 18:35.** Case 1-3's own time is 07:00 to 17:00, and full
  timers only covered missions that were running. A mission that is waiting (state 0, its start already passed)
  is failed by the game as soon as its turn comes if its time is over. 1.44 keeps the time of such a mission open
  (at least one game hour left) by moving the definition's start. Not yet seen in game; it assumes the game makes
  that decision from the definition's start and length.
- The watch showing black blocks for digits: seen once at 18:05, cleared on an area load, nothing in the log.

Katey's gifts: eleven, and the eleventh is Snowflake. The gift mission (`GiftsForKatie`) has ten "give item"
objectives and `WaitForSnowFlakeConvert`; all eleven pay through `ChuckState = "10"`, which is used nowhere else,
so the gift bonus notice (label 3145) should count Snowflake too (not yet seen). Gifts 10 and 11 need the Funny
Painting and Snowflake, so they never hold progression.

Which level is loaded (found 2026-11-18, read-only): the game keeps the names of the files it has open in a table
in its own data, between about `0x00E33000` and `0x00E37000` (slots are reused by any name). Every level opens its
own display settings files: `data/datafile/shader_settings/safehouse.csv` with `_medical`, `_security`,
`_basement` in the safe house; `royal_flush_mall`, `_roysmart`, `_utility`, `_stores` in Royal Flush Plaza, with
none of the safe house's left. `ApCurrentLevel()` scans `0x00E30000`-`0x00E38000` every two seconds and takes what
most of those names start with. Only those two levels have been seen; the plugin logs `level is now "..."`.
Uses: no trap runs in the safe house (it is owed and runs outside), and the live file's `level` line.
Positions do NOT tell levels apart: the safe house's coordinates overlap Atlantica and several boss arenas.

Pawnshops (from the data files):
- `PawnShop_1` to `_4` are the four DAYS, not the four shops: one price per item name per day, for every shop.
- The shelves are `cPawnShopDisplayItem ps_<shop>_<thing>` in items.txt (70 of them; `TubeToUse` names the shop:
  `pawntubenorth` = Silver Strip, `pawntubesouth` = Platinum Strip, `pawntuberoyal`, `palisadespawntube`, and
  `pawntubeprologue`). Each has `AssetFilename`, `MergedFilename`, `DisplayName` and `ItemToSpawn`; the price
  hangs on the `ItemToSpawn` name. Each day hides a few duplicates with prop command 17.
- Each shop keeps its Zombrex at a fixed place (`PAWNSHOP_PLACES` in Data.py). The nearest free Zombrex to any
  of them is 24 units away, so "within 12 units when a Zombrex arrives" means it was bought.
- Data v16 (`tools/build_ap_mission.py ... empty_shops`): all 177 shop lines at price 0. Never tried in game.
- Data v17 (`tools/build_ap_shops.py`): gift boxes. Twenty shelf props (five per shop, `PAWNSHOP_BOXES` in
  Data.py) are shown as the Gift Basket key item's model (`giftbox`, `data/dynamicprops/Key_giftbasket`, name
  85010) and priced $26,000 to $496,000 on all four days, every price different even after 10%/20%/19% off;
  everything else is not sold. `datafile_v17_plain.big` is the same without the model and name change.
  The plugin (1.45) knows a purchase by the money that leaves the wallet (`stats + 0x70`) between two ticks while
  Chuck is within 40 units of a pawnshop: `gift box bought for $N: <name>`. NOTHING of this has run in game.
  Known gaps: the old item still comes out of the box; a box can be bought again (no second check); whether the
  gift box model shows up on a shelf is unknown; prices are the same for every seed.
- The game's models are pairs of `.big` (mesh) and `.tex` files, most inside `streamedassets.big`; no way to bring
  in a custom mesh has been looked for.

## v26 (2026-11-20): builds 1.46 and 1.47, data v18, save swap, a full check of everything offline

Nothing below has run in game. Plugin 1.40 and data v15 are the last things seen working; the game folder now
holds data v18 and the v18 text table.

Built:
- **Save swap** (`apworld/dr2/Saves.py`, `/saveswap`): on connect, with the game closed, the player's
  `DR2SAVE.DR2S` is put away in `<game>\dr2_ap_saves\own` and the multiworld's own (`<seed>_<slot>`) takes its
  place; on closing the client they go back. `swap.json` marks a swap in place; every moved file is copied to
  `backups` (newest 20). Nothing is sent to the game before the swap is done. Windows only; if the save folder is
  not found the client warns and plays on without swapping. OPEN QUESTION: with no local file, Steam Cloud may
  fetch the player's own save back when the game starts. First real run: check that a new multiworld shows no saves.
- Level checks: slider up to 49 (level 50), default 25. Level checks now sit in case stretches (five levels each),
  and level-ups past the 25th never hold progression.
- Health bar refresh is retried for 15 seconds; "level N reached" is logged once.
- Gift boxes are named "Archipelago Gift Box" (text 88805, added by patch_game.py) -> data v18.
- `tools/patch_game.py` (the installer) now builds the gift box shops too, from `tools/shop_boxes.json`
  (written by gen_tables.py). Checked: from pristine files it gives exactly data v18, twice in a row, and
  `--restore` gives the originals back.

Found and fixed in the check:
- A waiting mission shorter than an hour would have had its start pushed in front of the clock and never begun
  (Case 2-1, 3-1, 5-1, 6-1 are exactly 3600 long; JaredsFate is 900). It now keeps half its length when short.
- Purchases: the wallet may count down over several ticks; drops are now added up and judged when it holds still.
- Upgrades (progression) could outnumber the places allowed to hold them once boxes were added; the pool now
  counts those places.
- The installer did not know about the gift boxes (a released build would have had the checks but no boxes).

Checked and found in order: every location name the apworld has is one the plugin can send, and every item name
is in Tables.h; all 20 box shelves stand within 10 units of their shop's Zombrex place and none is hidden by a
day's prop command; 450 random option sets generate and can be finished; the plugin's code builds clean with
warnings on and runs clean under the address and undefined-behaviour checkers in the offline harness; the
tracker page's script parses.

Known and open:
- Default pool holds about $581,000 in cash; the twenty boxes cost $3,850,000 together.
- Boxes can be bought again and still hand over the old weapon (needs research in game).
- Cutscene and pause are not told apart from play yet (snapshot test planned).
- Maintenance Room Key is not an item yet. Butterfingers and Sickness traps are not built.
- Level names other than safehouse and royal_flush are guesses in the tracker.
