# Dead Rising 2 setup guide

## What you need

- Dead Rising 2 on Steam (PC), with **Steam Cloud turned off** for it (right-click the game, Properties, General)
- Archipelago 0.6.8
- The DR2AP release zip

## Install

1. Copy everything in the zip's `game` folder into your Dead Rising 2 folder, including the `data` folder inside it.
   ClownDR2Fix is included.
2. Double-click `dr2.apworld` to install it.

## Play

1. Edit `Dead Rising 2.yaml` (at least your name), then generate and host as usual.
2. **With the game closed**, open **Dead Rising 2 Client** from the Archipelago Launcher and connect. The first
   time, it sets the game up for you (a second or two). If your game isn't in the usual Steam folder, type
   `/gamedir` followed by the game's folder.
3. Wait for "Saves swapped" in the client, then start the game and choose **New Game**.
4. Keep the client open while you play. When you're done, **close the game first, then the client.**

## Your saves

Each multiworld gets its own save file, and your own saves are put away while you play.

- The first time, all three save slots show as damaged/corrupt. That's normal: start a New Game.
- Your own saves come back when you close the client. If the game was still open then, open the client again with
  the game closed (it doesn't need to connect).
- If Steam asks which save to keep, keep the one on this computer.
- Every moved file is backed up in `dr2_ap_saves\backups` in the game folder.

## What changes in the game

- **Case gates:** six Progressive Case Gates are hidden in the multiworld. Each one opens the next case, and the
  clock stops just before a case that isn't open yet.
- **No timers run out:** cases, survivors and psychopaths wait until you finish them. Survivors can still die.
  If a case's own time is nearly up, the clock stops until you finish it.
- **Stats come from items:** health, inventory slots, attack, speed and throw. Levelling up still teaches moves and
  combo cards.
- **Pawnshops** sell gift baskets instead of their usual stock (price set in your YAML). Each label says whose item
  is inside, and walking into a pawnshop hints all five. If you change seeds to one with other prices, close the
  game once so the client can update them. The vehicle keys are items now.
- **Katey** still needs Zombrex every morning between 7:00 and 8:00 AM. She takes gifts until Case 7 ends.
- **Collectible gates:** Katey's gifts, movie posters and Zombrex posters found early count once their gate arrives.
- **Area keys** (optional): locked areas open when their key arrives. Case 1 waits for three keys (the streets, South
  Plaza, Americana), which are always early in your own world.

## Client commands

| Command | What it does |
|---|---|
| `/tracker` | Open the tracker page in your browser |
| `/warp <place>` | Teleport to an area you can reach (`/warp` lists them); not while survivors follow you |
| `/gamedir <path>` | Set the game folder, if it isn't the usual Steam one |
| `/saveswap [on\|off]` | Show where your saves are, or turn the save swap on or off |
| `/deathlink [on\|off]` | Turn DeathLink on or off until the client closes |
| `/sendcheck <name>` | Send a check the game missed (part of the name is enough) |
| `/resync` | Send every check the game has found again |
| `/regive <n>` | Hand out the last n items again, after loading an older save |
| `/unpatch` | Put the game's own files back, to play without the mod (game closed) |

## If something goes wrong

- **The client can't find the game:** type `/gamedir` followed by your Dead Rising 2 folder.
- **Characters look like flat, solid colours:** the `data` folder from the zip's `game` folder wasn't copied. Copy the
  whole `game` folder into the game again.
- **The game won't start after installing:** install the Microsoft Visual C++ Redistributable (x86), which
  ClownDR2Fix needs.
- **The client says the game's data file is damaged or could not be read:** do what it says (usually: verify the
  game's files in Steam), then open the client again.

## Known issues

- A new inventory slot only shows after you open and close the pause menu.
- The watch sometimes shows black boxes for a moment. This is normal; the clock keeps running.
- The Case 7 gate and the goal haven't been seen in a full run yet.

## Credits

Controller support, fixes and improved shaders come from ClownDR2Fix by Tervel1337 and Clownacy (MIT), loaded through
Ultimate ASI Loader by ThirteenAG (MIT). Both are included in the release.
