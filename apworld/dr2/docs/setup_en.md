# Dead Rising 2 (PC) setup guide

**Beta 1.0.** Solo and group multiworlds have been played from new saves.

## What you need

- Dead Rising 2 on Steam (PC).
- Archipelago 0.6.8.
- ClownDR2Fix installed in the game folder (it brings `dinput8.dll`, the plugin loader).
- The DR2AP files in the game folder: `DR2Fix.asi`, `DR2AP.asi`, `DR2AP_core.dll`, `dr2_ap_chime.wav`.
- Your game files patched once with `tools\patch_game.bat` from the DR2AP release.

## Playing

1. Install `dr2.apworld` (double-click it, or "Install APWorld" in the Launcher) and generate a game as usual.
2. With the game closed, open the Archipelago Launcher and start **Dead Rising 2 Client**. Connect to your room.
3. Wait for "Saves swapped" in the client, then start the game and choose **New Game**.
4. When you are done, **close the game first, then the client**. That is when your own saves are put back.

## Your saves

The game keeps all its save slots in one file. When the client connects it puts your own save file away and gives
the multiworld its own, so nothing from another run or from your normal game can mix in. When you close the client
your own saves are put back. This only happens while the game is closed. If you closed the client with the game
still running, your own saves come back the next time you open the client with the game closed (it does not need to
connect). Every file that is moved is also copied to `dr2_ap_saves\backups` in the game folder.

**Turn off Steam Cloud for Dead Rising 2** (Steam, right-click the game, Properties, General). With it on, Steam can
put the wrong save file back when the game starts.

If Steam asks which save to keep ("Cloud conflict"), keep the one on this computer. `/saveswap off` turns the
swap off; then use a new save for every multiworld yourself.

Keep the client open while you play: the game only sends checks and takes items while the client is running, so a normal
playthrough is never touched.

## What changes in the game

- Chuck's five stats come from items. Levelling up still teaches moves and combo cards.
- Cases, rescues and psychopaths do not run out of time; survivors can still die. New rescues arrive as you finish the
  ones you have.
- With case gate items, six Progressive Case Gates are in the multiworld. Each one opens the next case, and the
  clock stops just before a case that is not open yet.
- Katey still needs her Zombrex between 7:00 and 8:00 AM every day.
- The pawnshops sell gift baskets in place of their usual stock, five in each shop, from $24,000 to $447,000. Buying
  a basket is a check, and its label says whose item is inside. The vehicle keys are items now and are no longer
  sold.

## Client commands

- `/tracker`: open the tracker page in your browser.
- `/gamedir <path>`: set the game folder if it is not the default Steam one.
- `/saveswap [on|off]`: show where your saves are, or turn the save swap on or off.
- `/deathlink [on|off]`: turn DeathLink on or off for this client until it is closed, whatever your YAML says.
- `/sendcheck <name>`: send a check the game missed. Part of the name is enough.
- `/resync`: send every check the game has found again.
- `/regive <n>`: hand out the last n received items again, after loading an older save.

## Known issues

- **Inventory Slot upgrades:** the new slot is yours at once, but it only shows on screen after you open the pause
  menu and close it again.
- **The watch** sometimes shows black boxes instead of digits for a moment. This is normal and clears by itself (or
  on the next area load); the clock keeps running underneath.
- **"Corrupt" or damaged save slots** on the load screen the first time you play a new multiworld: it has no save
  file yet, so the game shows all three slots as corrupt. This is expected. Start a New Game; your own saves are
  safe and come back when you close the client.

## Credits

Controller support and fixes come from ClownDR2Fix by Tervel1337 and Clownacy (MIT), loaded through Ultimate ASI Loader.
