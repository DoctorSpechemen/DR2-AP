# Dead Rising 2 for Archipelago

<img width="400" height="200" alt="image" src="https://github.com/user-attachments/assets/9a691570-b098-4149-848e-d556883e621a" />

An [Archipelago](https://archipelago.gg) multiworld randomizer for **Dead Rising 2** (PC, Steam).

**Status: Beta 1.1.** Solo and group games have been played. Please report any problems you find.

Not affiliated with Capcom. **No game files are included**: you need your own copy of Dead Rising 2 on Steam.

> [!IMPORTANT]
> **AI DISCLOSURE**
>
> **This project is made with heavy use of AI.** It was built by me working with Claude, an AI model
> made by Anthropic.
>
> - **About 75% AI, 25% human.** The idea, the design decisions and all in-game testing are me.

## Install

**You need:** Dead Rising 2 on Steam and [Archipelago 0.6.8](https://github.com/ArchipelagoMW/Archipelago/releases).

1. **Turn off Steam Cloud** for Dead Rising 2 (right-click the game in Steam, Properties, General).
2. Download the zip from [Releases](../../releases) and copy everything in its `game` folder into your Dead Rising 2
   folder, including the `data` folder inside it. ([ClownDR2Fix](https://github.com/Clownacy/ClownDR2Fix) is
   included.)
3. Double-click `dr2.apworld` to install it.

## Play - please read the warning below

1. Edit `Dead Rising 2.yaml` (at least your name), then generate and host as usual.
2. **With the game closed**, open **Dead Rising 2 Client** from the Archipelago Launcher and connect. The first
   time, it sets the game up for you in a second or two.
3. Start the game and choose **New Game**.
4. When you're done, **close the game first, then the client.**

> [!WARNING]
> **Your saves:** each multiworld gets its own save file, and yours are put away while you play.
> - The first time, all three save slots show as **damaged/corrupt**. That's normal: start a New Game.
> - Your own saves come back when you close the client. If you closed the client while the game was still open,
>   just open the client again with the game closed.
> - Backups are kept in `dr2_ap_saves\backups` in the game folder.

## Case gates and timers

- **Case gates:** six **Progressive Case Gate** items are hidden in the multiworld. Each one opens the next case.
- **The clock waits for you:** it stops before a case you haven't opened yet, and before a case would run out of time.
  Side missions keep coming while you wait.
- **Missions don't time out**, but survivors can still die.
- **Katey still needs Zombrex** every morning between 7:00 and 8:00 AM.

## What's randomized

- **Checks:** cases, psychopaths, survivors, Katey's gifts, movie posters, zombie kills, level-ups, Zombrex, Zombrex
  posters and pawnshop gift baskets
- **Items:** case gates, stat upgrades, vehicle keys, money, PP and Zombrex. Optional: combo cards, moves and area keys
- **Collectible gates:** Katey's gifts, movie posters and Zombrex posters each need their gate item before they count
- **Traps:** Naked, Ambush, Wrong Number (Heavy Boots is off by default while it's tested)
- **Goals:** The Facts, Overtime, Savior (rescue survivors) or Psychopath Hunter
- **DeathLink** is supported

In the client, type `/tracker` for the tracker page and `/warp` to teleport.

# Co-op

Dead Rising 2's own online co-op works with the mod. It has been played for a few hours, with both players taking turns hosting.

## Setup

1. Both of you install the mod (same version).
2. Generate with **one** YAML.
3. Both open the Dead Rising 2 Client and connect with the **same slot name**.
4. Start the game, then have your friend join as usual.

## What works

- Either player can host
- Both players get the items
- The clock stops for both players
- Things the joining player does seem to count as checks too

## Good to know

- **Crash when joining?** Close the game and type `/gamedir` followed by your Dead Rising 2 folder in the client, then try again. This happens if your game isn't in the usual Steam folder.
- **DeathLink:** you share a slot, so one death can kill you both. Type `/deathlink off` in both clients to turn it off.
- **A check is already done?** If another player finishes and collects their items, any check holding one is marked done early.

Co-op is still new, so please report anything odd.


## If something goes wrong

- **The client can't find the game:** type `/gamedir` followed by your Dead Rising 2 folder.
- **Characters look like flat, solid colours:** the `data` folder from the zip's `game` folder wasn't copied. Copy the
  whole `game` folder into the game again.
- **The game won't start after installing:** install the
  [Microsoft Visual C++ Redistributable (x86)](https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist),
  which ClownDR2Fix needs.
- **The client says the game's data file is damaged or could not be read:** do what it says (usually: verify the
  game's files in Steam), then open the client again.

More help, client commands and known issues: [setup guide](apworld/dr2/docs/setup_en.md).

To uninstall, type `/unpatch` in the client with the game closed, then delete the files you copied from the `game`
folder.

## Credits

- DoctorSpechemen: project lead, design, and all in-game testing
- Claude, an AI model by [Anthropic](https://www.anthropic.com): the code and the tools
- ClownDR2Fix by Tervel1337, fork by Clownacy (MIT): controller support and fixes, and the base this plugin is
  loaded beside
- [safetyhook](https://github.com/cursey/safetyhook) and [Zydis](https://github.com/zyantific/zydis)
- [Ultimate ASI Loader](https://github.com/ThirteenAG/Ultimate-ASI-Loader)
- [Archipelago](https://github.com/ArchipelagoMW/Archipelago)
- The Dead Rising Wiki's modding pages

See [THIRD_PARTY.md](THIRD_PARTY.md) for licences.
