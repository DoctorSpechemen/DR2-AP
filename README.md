# Dead Rising 2 for Archipelago

<img width="400" height="200" alt="image" src="https://github.com/user-attachments/assets/9a691570-b098-4149-848e-d556883e621a" />

An [Archipelago](https://archipelago.gg) multiworld randomizer for **Dead Rising 2** (PC, Steam).

**Status: Beta 1.0.** Solo and group games have been played. Please report any problems you find.

Not affiliated with Capcom. **No game files are included**: you need your own copy of Dead Rising 2 on Steam.

> [!IMPORTANT]
> **AI DISCLOSURE**
>
> **This project is made with heavy use of AI.** It was built by DoctorSpechemen working with Claude, an AI model
> made by Anthropic.
>
> - **Overall project: about 75% AI, 25% human.** The idea, the design decisions and all in-game testing are the
>   human's.
> - **Code: about 90% AI, 10% human.** The code, tools and tests were written by the AI.

## Install

**You need:** Dead Rising 2 on Steam and [Archipelago 0.6.8](https://github.com/ArchipelagoMW/Archipelago/releases).

1. **Turn off Steam Cloud** for Dead Rising 2 (right-click the game in Steam, Properties, General).
2. Download the zip from [Releases](../../releases) and copy everything in its `game` folder into your Dead Rising 2
   folder. ([ClownDR2Fix](https://github.com/Clownacy/ClownDR2Fix) is included.)
3. Double-click `dr2.apworld` to install it.

## Play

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

Dead Rising 2 runs on a 72-hour clock. This mod changes how it works so nothing important can run out on you:

- **Case gates:** six **Progressive Case Gate** items are hidden somewhere in the multiworld. Each one you receive
  opens the next case (the first opens Case 2, the next Case 3, and so on up to Case 7). They can be in your world
  or anyone else's.
- **The clock waits for you:** just before a case you haven't opened yet, the clock stops. It starts again the
  moment the next gate arrives. Until then, survivor and psychopath missions from that stretch of time keep coming
  up, so there's still something to do.
- **No timers run out:** cases, survivors and psychopaths keep a full timer until you finish them. Survivors can
  still die, so keep them safe. New missions show up as you finish the ones you have.
- **Katey still needs Zombrex** every morning between 7:00 and 8:00 AM, as in the normal game.

## What's randomized

- **Checks:** cases, psychopaths, survivors, Katey's gifts, movie posters, kill milestones, level-ups, Zombrex,
  Zombrex posters and pawnshop gift baskets
- **Items:** Progressive Case Gates, stat upgrades, vehicle keys, money, PP and Zombrex (combo cards and moves are
  optional)
- **Traps:** Naked, Ambush, Wrong Number
- **Goals:** The Facts or Overtime
- **DeathLink**, and a tracker page (type `/tracker` in the client)

## If something goes wrong

- **The client can't find the game:** type `/gamedir` followed by your Dead Rising 2 folder.
- **The game won't start after installing:** install the
  [Microsoft Visual C++ Redistributable (x86)](https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist),
  which ClownDR2Fix needs.
- **The client says the game's data file could not be read:** in Steam, verify the game's files, then open the client
  again.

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
