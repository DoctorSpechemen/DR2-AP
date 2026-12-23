"""Dead Rising 2 (PC) Archipelago client. TEST BUILD.

Bridges the Archipelago server and the DR2AP plugin through plain files in the game folder:

  dr2_ap_items.txt    written here (whole list every second): "seed <name>", "option <name> <value>" lines,
                      "tally <label>|<done>|<total>" lines, then "<index>|<item name>|<sender>" for every received item,
                      in order. The plugin only acts while this file is fresh, so nothing happens in a normal game.
  dr2_ap_seeds/<seed>/dr2_ap_outbox.txt  written by the plugin: one location name per line (and "GOAL: ..." lines).
                      Read here and sent as LocationChecks. Each multiworld has its own folder, so old runs never leak in.
  dr2_ap_deaths.txt   written by the plugin when Chuck dies; each line is sent as a DeathLink, then the file is deleted.
  dr2_ap_in.txt       the plugin's command file. A received DeathLink is written here as "deathlink <text>".
  dr2_ap_live.txt     written by the plugin every two seconds while the game is live: Chuck's stats, for the tracker page.

Saves (Saves.py): once connected, and with the game closed, the player's own save file is put away and the
multiworld's own takes its place; when the client closes they are put back. Nothing is sent to the game before
the multiworld's saves are in place. /saveswap shows the state and turns it on or off.

The tracker page (Tracker.py) is served on this computer only; /tracker opens it in the web browser.

Setting up (Patch.py): the first time the client starts with the game closed, it patches the game's data (the
mod's hidden mission, the gift basket shops, the texts), keeping the originals; it patches again by itself when a new
version of the mod changes them. /unpatch puts the originals back.

Start it from the Archipelago Launcher ("Dead Rising 2 Client"). Set the game folder with /gamedir <path> if the game
is not in the default Steam folder.
"""
import asyncio
import collections
import os
import time
import sys
import typing

import Utils
from CommonClient import CommonContext, ClientCommandProcessor, get_base_parser, gui_enabled, logger, server_loop
from MultiServer import mark_raw
from NetUtils import ClientStatus

from .Data import (AREA_KEY_NAMES, CASE_AREAS, GAME_NAME, GATE_COUNT, PAWNSHOP_BOXES, PAWNSHOP_PLACES, PROGRESSIVE_GATE, WARP_POINTS,
                   ZOMBREX_ITEM, open_areas)
from . import Patch
from .GameText import box_label, weapon_labels, write_texts
from .Locations import location_name_to_id, location_table
from .Saves import SaveSwap, game_running
from .Tracker import FEED_LENGTH, TrackerServer, build_state, feed_item_entry, feed_text_entry, find_logo, read_live

DEFAULT_GAME_DIR = r"C:\Program Files (x86)\Steam\steamapps\common\Dead Rising 2"
GAME_DIR_HELP = ("Game folder not found. Type /gamedir followed by the Dead Rising 2 folder (the one with deadrising2.exe "
                 "and DR2AP.asi), for example: /gamedir D:\\SteamLibrary\\steamapps\\common\\Dead Rising 2")

SAVE_SWAP_WORKS_HERE = sys.platform == "win32"   # the "is the game running" check is Windows only

ITEMS_FILE = "dr2_ap_items.txt"
IN_FILE = "dr2_ap_in.txt"
DEATHS_FILE = "dr2_ap_deaths.txt"
DEATH_MAX_AGE = 15.0   # seconds: an older death is not sent on as a DeathLink
OUTBOX_FILE = "dr2_ap_outbox.txt"
SEEDS_DIR = "dr2_ap_seeds"

TALLY_LABELS = [("case", "Cases"), ("psychopath", "Psychopaths"), ("survivor", "Survivors"), ("gift", "Katey's Gifts"),
                ("poster", "Movie Posters"), ("kills", "Kill Milestones"), ("level", "Levels"), ("zombrex", "Zombrex"),
                ("spray", "Zombrex Posters"), ("box", "Gift Baskets")]
LOCATION_CATEGORY = {data.code: data.category for data in location_table.values()}
HINT_REACH = 25.0   # how close to a pawnshop's middle Chuck must come for its basket hints (the shop's own room)
GOAL_LINES = {0: ("GOAL: The Facts", "GOAL: Overtime"), 1: ("GOAL: Overtime",)}   # Overtime can only follow The Facts


def game_folder_ok(folder: str) -> bool:
    """The game folder is set right when it has the game or the plugin in it."""
    return os.path.isfile(os.path.join(folder, "deadrising2.exe")) or os.path.isfile(os.path.join(folder, "DR2AP.asi"))


def clean_seed(seed: object) -> str:
    """The folder name the plugin uses for a multiworld (dr2_ap_seeds/<seed>/, same character rule as the plugin)."""
    return "".join(c if (c.isalnum() or c in "-_") else "_" for c in str(seed))


class DR2CommandProcessor(ClientCommandProcessor):
    def _cmd_deathlink(self, switch: str = "") -> bool:
        """Turn DeathLink on or off for this client, whatever the YAML says: /deathlink [on|off] (no word: toggle).
        Off means Chuck's deaths are not sent and other players' deaths do not reach him. Lasts until the client
        is closed."""
        ctx = self.ctx
        if switch.lower() in ("on", "off"):
            wanted = switch.lower() == "on"
        else:
            wanted = "DeathLink" not in ctx.tags
        ctx.death_link_choice = wanted
        if ctx.server:
            asyncio.create_task(ctx.update_death_link(wanted))
        logger.info(f"DeathLink is now {'on' if wanted else 'off'} for this client"
                    + ("." if ctx.server else " (it takes effect when you connect)."))
        return True

    def _cmd_saveswap(self, switch: str = "") -> bool:
        """Show the save swap, or turn it on or off: /saveswap [on|off]"""
        ctx = self.ctx
        if switch.lower() in ("on", "off"):
            ctx.save_swap = switch.lower() == "on"
            Utils.persistent_store("client", "dr2_save_swap", ctx.save_swap)
            if not ctx.save_swap:
                ctx.saves().swap_out()
        saves = ctx.saves()
        active = saves.active()
        logger.info(f"Save swap is {'on' if ctx.save_swap else 'off'}. In the game now: "
                    + (f"the saves of multiworld {active}" if active else "your own saves")
                    + f". Save file: {saves.save_file if saves.save_folder else 'NOT FOUND'}. Stored in: {saves.store}")
        return True

    @mark_raw
    def _cmd_gamedir(self, path: str = "") -> bool:
        """Show or set the game folder (the one with deadrising2.exe): /gamedir <path>"""
        # mark_raw: the whole rest of the line is the path, so folders with spaces and backslashes work with or without quotes
        path = path.strip().strip('"\'').strip()
        if path:
            if os.path.isfile(path):                                        # pasted the path to the exe: use its folder
                path = os.path.dirname(path)
            self.ctx.game_dir = os.path.normpath(path)
            Utils.persistent_store("client", "dr2_game_dir", self.ctx.game_dir)
            # the items file and the outbox position belong to the old folder: start over in the new one
            self.ctx.last_items_text = ""
            self.ctx.sent_lines = 0
            self.ctx.wrote_once = False
        folder = self.ctx.game_dir
        if not os.path.isdir(folder):
            state = "NOT FOUND"
        elif not os.path.isfile(os.path.join(folder, "DR2AP.asi")):
            state = "found, but DR2AP.asi is not in it"
        else:
            state = "found"
        logger.info(f"Game folder: {folder} ({state})")
        return True

    def _cmd_unpatch(self) -> bool:
        """Put the game's own files back, to play Dead Rising 2 without the mod: /unpatch"""
        ctx = self.ctx
        if SAVE_SWAP_WORKS_HERE and game_running():
            logger.warning("Close the game first, then type /unpatch again.")
            return False
        try:
            put_back = Patch.restore(ctx.game_dir)
        except OSError as e:
            logger.error(f"The game's files could not be put back: {e}")
            return False
        ctx.auto_patch, ctx.patched_dir = False, None
        ctx.box_labels_written = {}   # the game's own texts are back: nothing of ours to reset when the client closes
        logger.info(("The game's own files are back. " if put_back else "Nothing to put back. ")
                    + "To remove the mod completely, also delete the files you copied into the game folder. "
                      "The client sets the game up again the next time it starts.")
        return True

    def _cmd_warp(self, *place: str) -> bool:
        """Teleport to another area you can reach: /warp lists them, /warp yucatan goes there."""
        ctx = self.ctx
        if ctx.slot is None or not ctx.game_ready():
            logger.info("Connect to a multiworld and start the game first.")
            return False
        open_places = ctx.warp_places()
        wanted = " ".join(place).strip().lower()
        if not wanted:
            logger.info("Teleport to: " + ", ".join(open_places) + ". For example: /warp " + open_places[-1].split()[0].lower())
            return True
        found = [name for name in open_places if name.lower() == wanted] or \
                [name for name in open_places if wanted in name.lower()]
        if not found:
            locked = [name for name, *_rest in WARP_POINTS if wanted in name.lower()]
            logger.info(f"{locked[0]} is locked until you can reach it." if locked else f"No place called \"{wanted}\".")
            return False
        if len(found) > 1:
            logger.info("Which one? " + ", ".join(found))
            return False
        index = [name for name, *_rest in WARP_POINTS].index(found[0])
        if not game_is_open():
            return False
        ctx.game_command(f"warp {index}")
        logger.info(f"Teleporting to {found[0]} (not while survivors are following you).")
        return True

    @mark_raw
    def _cmd_sendcheck(self, name: str = "") -> bool:
        """Send a check the game missed. Part of the name is enough: /sendcheck esther"""
        name = name.strip().strip('"\'').strip()
        if not name:
            logger.info("Usage: /sendcheck <check name>, for example /sendcheck Rescue Esther Alwin")
            return False
        names = list(location_name_to_id)
        if self.ctx.slot is not None:   # connected: only the checks that exist in this multiworld
            here = set(self.ctx.checked_locations) | set(self.ctx.missing_locations)
            names = [n for n in names if location_name_to_id[n] in here]
        low = name.lower()
        found = [n for n in names if n.lower() == low] or [n for n in names if low in n.lower()]
        if not found:
            logger.info(f"No check matches '{name}'.")
            return False
        if len(found) > 1:
            logger.info(f"'{name}' matches {len(found)} checks. Be more exact: " + "; ".join(sorted(found)[:8]))
            return False
        loc = found[0]
        self.ctx.game_command("sendcheck " + loc)   # the plugin keeps it in its own list (outbox)
        unlock = self.ctx.unlock_needed(location_name_to_id[loc]) if self.ctx.slot is not None else None
        if unlock:
            logger.info(f"{loc} is saved until {unlock} arrives, then sent.")
        elif self.ctx.slot is not None:
            asyncio.create_task(self.ctx.send_msgs([{"cmd": "LocationChecks", "locations": [location_name_to_id[loc]]}]))
            logger.info(f"Sent: {loc}")
        elif game_is_open():
            logger.info(f"{loc} will be sent once you connect.")
        return True

    def _cmd_tracker(self) -> bool:
        """Open the tracker page (map, items, stats and the checks left in each area) in your web browser."""
        tracker = self.ctx.tracker
        if not tracker.port:
            logger.warning("The tracker page could not be started on this computer.")
            return False
        import webbrowser
        webbrowser.open(tracker.url)
        logger.info(f"Tracker: {tracker.url}")
        return True

    def _cmd_resync(self) -> bool:
        """Send every check the game has found again. Safe to use any time."""
        self.ctx.sent_lines = 0
        logger.info("Sending every check the game has found again.")
        return True

    def _cmd_regive(self, count: str = "") -> bool:
        """Hand out the last received items again, after loading an older save: /regive 5 (traps are skipped)"""
        if not count.isdigit() or int(count) < 1:
            logger.info("Usage: /regive <how many of the latest items>, for example /regive 5")
            return False
        if not game_is_open():
            return False
        self.ctx.game_command(f"regive {int(count)}")
        logger.info(f"Asked the game to hand out the last {int(count)} item(s) again.")
        return True


def game_is_open() -> bool:
    """For commands that need the game: says so when it is closed."""
    if SAVE_SWAP_WORKS_HERE and not game_running():
        logger.info("Start Dead Rising 2 first.")
        return False
    return True


class DR2Context(CommonContext):
    game = GAME_NAME
    items_handling = 0b111  # every item, including our own and the starting items
    command_processor = DR2CommandProcessor

    def __init__(self, server_address: typing.Optional[str], password: typing.Optional[str]):
        super().__init__(server_address, password)
        self.game_dir: str = Utils.persistent_load().get("client", {}).get("dr2_game_dir", DEFAULT_GAME_DIR)
        self.slot_data: typing.Dict[str, typing.Any] = {}
        self.sent_lines = 0
        self.goal_sent = False
        self.goal_lines_seen: typing.Set[str] = set()
        self.last_items_text = ""
        self.wrote_once = False
        self.dr2_seed_name: typing.Optional[str] = None
        self.tracker = TrackerServer()
        self.death_link_choice: typing.Optional[bool] = None   # set by /deathlink; None = what the YAML says
        self.feed: typing.Deque[dict] = collections.deque(maxlen=FEED_LENGTH)   # the tracker's activity box
        self.box_labels: typing.Dict[int, str] = {}      # gift box index -> what is inside, from the server
        self.box_labels_written: typing.Optional[typing.Dict[int, str]] = None
        self.box_labels_said = False
        self.save_swap: bool = bool(Utils.persistent_load().get("client", {}).get("dr2_save_swap", True))
        self.saves_said: typing.Tuple[str, float] = ("", 0.0)
        self.auto_patch = True                       # off after /unpatch, until the client is restarted
        self.patched_dir: typing.Optional[str] = None   # the game folder known to be set up
        self.patched_with: typing.Optional[typing.List[int]] = None   # ... and the basket prices it has
        self.held: typing.Dict[int, str] = {}        # checks waiting for their unlock item: location id -> item
        self.caught_up = False                       # the outbox has been read once since connecting
        self.hinted_shops: typing.Set[str] = set()
        self.said: typing.Set[str] = set()

    def wanted_prices(self) -> typing.Optional[typing.List[int]]:
        """This multiworld's gift basket prices, once connected; None before (any prices do then)."""
        if not (self.server and self.slot is not None and self.slot_data):
            return None
        prices = self.slot_data.get("gift_basket_prices")
        if isinstance(prices, list) and len(prices) == len(PAWNSHOP_BOXES):
            return [int(p) for p in prices]
        return Patch.basket_prices()   # a multiworld made with 1.0 has no list: the normal prices

    def game_ready(self) -> bool:
        """True when the game is set up for Archipelago, patching it first if it needs it and is closed. Once
        connected, the gift baskets must also have this multiworld's prices."""
        wanted = self.wanted_prices()
        if self.patched_dir == self.game_dir and (wanted is None or wanted == self.patched_with):
            return True
        if not self.auto_patch or not game_folder_ok(self.game_dir):
            return False
        current = Patch.patched_prices(self.game_dir)
        if current is not None and (wanted is None or current == wanted):
            self.patched_dir, self.patched_with = self.game_dir, current
            return True
        if SAVE_SWAP_WORKS_HERE and game_running():
            if current is not None:   # set up, but with other basket prices: keep playing, fix them when it closes
                self.patched_dir, self.patched_with = self.game_dir, current   # the plugin goes by the prices in the shops
                self.say_once("price-wait", "The pawnshops still have the gift basket prices of another multiworld. They "
                              "change the next time you close Dead Rising 2; buying a basket still counts until then.")
                return True
            self.say_once("patch-wait", "Close Dead Rising 2 so the client can set it up for Archipelago (only needed once).")
            return False
        try:
            Patch.patch(self.game_dir, wanted)
        except PermissionError:
            self.say_once("patch-denied", "Windows did not let the client change the game's files. Make sure the game is "
                          "closed; if it is, close the client and run the Archipelago Launcher as administrator once.", error=True)
            return False
        except Exception as e:   # never stop the client over this: say what went wrong, once
            self.say_once(f"patch-error {e}", f"The game could not be set up: {e}", error=True)
            return False
        self.patched_dir, self.patched_with = self.game_dir, wanted or Patch.basket_prices()
        self.box_labels_written = None   # the patch wrote the plain basket texts: the labels go in again
        if current is None:
            logger.info("The game is set up for Archipelago.")
        else:
            logger.info("Gift basket prices set for this multiworld.")
        return True

    def say_once(self, key: str, text: str, error: bool = False) -> None:
        if key not in self.said:
            self.said.add(key)
            (logger.error if error else logger.info)(text)

    def path(self, name: str) -> str:
        return os.path.join(self.game_dir, name)

    # ------------------------------------------------------------------ saves

    def saves_log(self, text: str) -> None:
        """Say it once, and again only after half a minute: the swap is tried every second while it waits."""
        import time
        said, when = self.saves_said
        if text != said or time.time() - when > 30:
            self.saves_said = (text, time.time())
            logger.info(text)

    def saves(self) -> SaveSwap:
        """The save mover for the current game folder (kept, so the save folder is only looked up once)."""
        kept = getattr(self, "_saves", None)
        if kept is None or kept[0] != self.game_dir or not kept[1].save_folder:
            kept = (self.game_dir, SaveSwap(self.game_dir, log=self.saves_log))
            self._saves = kept
        return kept[1]

    def saves_key(self) -> str:
        return f"{clean_seed(self.room_seed)}_{self.slot}"

    def saves_ready(self) -> bool:
        """True when the game may be given this multiworld's items: its saves are in place, or the swap is off."""
        if not self.save_swap:
            return True
        if not SAVE_SWAP_WORKS_HERE:
            self.saves_log("Save swap only works on Windows: your saves are NOT kept apart. Use a new save for every multiworld.")
            return True
        saves = self.saves()
        if not saves.save_folder:
            # Never lock a player out of their game over this: play goes on, with a plain warning.
            self.saves_log("The game's save folder was not found, so saves are NOT kept apart for this multiworld. "
                           "Use a new save for it. (Start the game once so the folder exists, then restart the client.)")
            return True
        return saves.swap_in(self.saves_key())

    def seed_path(self, name: str) -> str:
        return os.path.join(self.game_dir, SEEDS_DIR, self.saves_key(), name)

    def seed_folder_ready(self) -> bool:
        """The plugin keeps a folder per multiworld and slot (what it has handed out, what was found). Up to 1.0 the
        folder was named after the multiworld alone, so two Dead Rising 2 slots of one multiworld on the same PC
        shared it. A run in progress keeps its folder: it is renamed once. False if that could not be done yet."""
        key = self.saves_key()
        if getattr(self, "seed_folder_checked", None) == (self.game_dir, key):
            return True
        old = os.path.join(self.game_dir, SEEDS_DIR, clean_seed(self.room_seed))
        new = os.path.join(self.game_dir, SEEDS_DIR, key)
        if os.path.isdir(old) and not os.path.exists(new):
            try:
                os.rename(old, new)
            except OSError as e:
                if not getattr(self, "seed_folder_said", False):
                    self.seed_folder_said = True
                    logger.warning(f"This multiworld's folder could not be renamed yet ({e}); trying again.")
                return False
        self.seed_folder_checked = (self.game_dir, key)
        return True

    async def server_auth(self, password_requested: bool = False):
        if password_requested and not self.password:
            await super().server_auth(password_requested)
        await self.get_username()
        await self.send_connect()

    def on_package(self, cmd: str, args: dict):
        if cmd == "RoomInfo":
            self.dr2_seed_name = args.get("seed_name")
        if cmd == "LocationInfo":
            self.note_box_contents(args.get("locations", []))
        if cmd == "Connected":
            self.slot_data = args.get("slot_data", {}) or {}
            self.box_labels, self.box_labels_said = {}, False
            asyncio.create_task(self.scout_boxes())
            self.sent_lines = 0
            self.goal_sent = False
            self.goal_lines_seen = set()
            self.held, self.hinted_shops, self.caught_up = {}, set(), False
            self.last_items_text = ""
            wanted = self.death_link_choice if self.death_link_choice is not None else bool(self.slot_data.get("death_link", False))
            asyncio.create_task(self.update_death_link(wanted))
            logger.info(f"Connected. Game folder: {self.game_dir}")
            if self.tracker.port:
                logger.info("Type /tracker to open the tracker page.")
            if not self.room_seed:
                logger.error("The server did not report a seed name, so the game cannot be linked. Please report this.")
            elif not game_folder_ok(self.game_dir):
                logger.warning(GAME_DIR_HELP)

    # ------------------------------------------------------------------ gift box labels

    BOX_LOCATIONS = {location_name_to_id[name]: index for index, (_z, name, _p, _i, _c) in enumerate(PAWNSHOP_BOXES)
                     if name in location_name_to_id}

    async def scout_boxes(self) -> None:
        """Asks the server what each of this world's gift boxes holds (quietly: no hints are made). With gift
        boxes off, the boxes are labelled with the weapon they still hold instead."""
        await asyncio.sleep(0)   # let the Connected handling finish first, so the location lists are filled
        if not self.slot_data.get("pawnshop_gift_boxes", 0):
            try:
                self.box_labels = weapon_labels(self.game_dir)
            except OSError:
                self.box_labels = {}
            return
        wanted = [code for code in self.BOX_LOCATIONS if code in self.server_locations]
        if wanted:
            await self.send_msgs([{"cmd": "LocationScouts", "locations": wanted, "create_as_hint": 0}])

    def note_box_contents(self, items: typing.List[typing.Any]) -> None:
        for item in items:
            index = self.BOX_LOCATIONS.get(getattr(item, "location", None))
            if index is None:
                continue
            try:
                name = self.item_names.lookup_in_slot(item.item, item.player)
            except Exception:
                name = "Archipelago item"
            self.box_labels[index] = box_label(name, self.player_names.get(item.player, "Someone"), item.player == self.slot)

    def update_box_labels(self, reset: bool = False) -> None:
        """Writes the gift box labels into the game's text, which the game only reads when it starts: so only
        while it is closed. `reset` puts the plain "Archipelago Gift Basket" back (when the client closes)."""
        labels = {} if reset else dict(self.box_labels)
        if not self.auto_patch:   # after /unpatch: the game's files are left alone
            return
        if not SAVE_SWAP_WORKS_HERE or labels == self.box_labels_written or not os.path.isdir(self.game_dir):
            return
        if not reset and not labels:
            return
        if game_running():
            if not self.box_labels_said and not reset:
                self.box_labels_said = True
                logger.info("Gift basket labels are ready; they show from the next time the game starts.")
            return
        try:
            write_texts(self.game_dir, labels)
        except (OSError, ValueError) as e:
            if not self.box_labels_said:
                self.box_labels_said = True
                logger.warning(f"The gift box labels could not be written ({e}); the baskets keep their plain name.")
            self.box_labels_written = labels   # do not try again every second
            return
        self.box_labels_written = labels
        if labels:
            logger.info("Gift basket labels written: the pawnshop baskets show what is inside.")

    # ------------------------------------------------------------------ game commands and "found" pop-ups

    def game_command(self, line: str) -> None:
        if SAVE_SWAP_WORKS_HERE and not game_running():
            return   # nobody to tell: it would only pile up and all show at the next start of the game
        line = line.replace("\n", " ").replace("\r", " ")
        try:
            with open(self.path(IN_FILE), "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except OSError as e:
            logger.error(f"Could not pass a message to the game: {e}")

    def feed_note(self, args: dict) -> None:
        """Keeps what the server says for the tracker's activity box. Never lets a bad message stop the client."""
        try:
            kind = args.get("type")
            now = time.time()
            if kind in ("ItemSend", "ItemCheat") and args.get("item") is not None:
                item = args["item"]
                receiving = args.get("receiving", self.slot)
                finder = item.player
                name = self.item_names.lookup_in_slot(item.item, receiving)
                location = self.location_names.lookup_in_slot(item.location, finder) if item.location > 0 else "Server"
                self.feed.append(feed_item_entry(self.player_names.get(finder, "?"), self.player_names.get(receiving, "?"),
                                                 name, location, int(item.flags), finder == self.slot,
                                                 receiving == self.slot, now))
            elif kind == "Hint" and args.get("item") is not None:
                item = args["item"]
                receiving = args.get("receiving", self.slot)
                name = self.item_names.lookup_in_slot(item.item, receiving)
                location = self.location_names.lookup_in_slot(item.location, item.player)
                text = (f"{self.player_names.get(receiving, '?')}'s {name} is at {location} "
                        f"in {self.player_names.get(item.player, '?')}'s world" + (" (found)" if args.get("found") else ""))
                self.feed.append(feed_text_entry("hint", text, now, mine=self.slot in (receiving, item.player)))
            elif kind in ("Chat", "ServerChat"):
                who = self.player_names.get(args.get("slot"), "Server") if kind == "Chat" else "Server"
                self.feed.append(feed_text_entry("chat", f"{who}: {args.get('message', '')}", now,
                                                 mine=args.get("slot") == self.slot))
            elif kind in ("Join", "Part", "Goal", "Release", "Collect", "Countdown"):
                text = "".join(str(part.get("text", "")) for part in args.get("data", []) if isinstance(part, dict))
                self.feed.append(feed_text_entry("server", text, now, mine=args.get("slot") == self.slot))
        except Exception as e:   # the activity box is a nicety: a message it does not understand is skipped
            logger.debug(f"Activity box skipped a message: {e}")

    def on_print_json(self, args: dict) -> None:
        super().on_print_json(args)
        self.feed_note(args)
        if args.get("type") != "ItemSend" or self.slot is None:
            return
        item = args.get("item")
        receiving = args.get("receiving")
        if item is None or receiving is None or getattr(item, "player", None) != self.slot or receiving == self.slot:
            return
        try:
            name = self.item_names.lookup_in_slot(item.item, receiving)
        except Exception:
            name = "an item"
        who = self.player_names.get(receiving, "someone")
        self.game_command(f"found Found {name} for {who}")

    def on_deathlink(self, data: typing.Dict[str, typing.Any]) -> None:
        super().on_deathlink(data)
        self.feed.append(feed_text_entry("deathlink", data.get("cause") or f"{data.get('source', 'Someone')} died.", time.time()))
        self.game_command("deathlink " + (data.get("cause") or f"{data.get('source', 'Someone')} died."))

    def leave_game_folder(self) -> None:
        """On exit: remove the items file, so the plugin stops acting and a normal game is left alone, and put the
        player's own saves back (if the game still runs they go back the next time the client starts)."""
        for name in (ITEMS_FILE, IN_FILE):   # (messages not yet read are old news by the next start)
            try:
                os.remove(self.path(name))
            except OSError:
                pass
        try:
            self.update_box_labels(reset=True)
        except Exception as e:
            logger.error(f"Gift basket labels could not be reset: {e}")
        try:
            if SAVE_SWAP_WORKS_HERE and os.path.isdir(self.game_dir):
                self.saves().swap_out()
        except OSError as e:
            logger.error(f"Saves could not be swapped back: {e}")

    # ------------------------------------------------------------------ file bridge

    @property
    def room_seed(self) -> typing.Optional[str]:
        # The multiworld's seed name. Released Archipelago (0.6.7 and older) never stores it for a client without a patch
        # file, so it is taken from the server's RoomInfo in on_package; newer Archipelago also keeps it in
        # server_seed_name.
        return self.dr2_seed_name or getattr(self, "server_seed_name", None) or self.seed_name

    def option_lines(self) -> typing.List[str]:
        data = self.slot_data

        def on_off(key: str, default: bool) -> str:
            return "on" if data.get(key, default) else "off"

        return [
            f"option goal {'overtime' if data.get('goal', 0) == 1 else 'the_facts'}",
            f"option timer_mode {data.get('timer_mode', 'vanilla')}",
            f"option case_gates {on_off('case_gate_items', False)}",
            f"option area_keys {on_off('area_keys', False)}",
            f"option second_clock {on_off('second_clock', True)}",
            f"option cases_never_expire {on_off('cases_never_expire', True)}",
            f"option survivors_never_expire {on_off('survivors_never_expire', True)}",
            f"option psychopaths {on_off('include_psychopaths', True)}",
            f"option survivors {on_off('include_survivors', True)}",
            f"option katey_gifts {on_off('include_katey_gifts', True)}",
            f"option movie_posters {on_off('include_movie_posters', True)}",
            f"option kill_milestones {data.get('kill_milestones', 10)}",
            f"option level_checks {data.get('level_checks', 20)}",
            f"option zombrex_checks {data.get('zombrex_checks', 4)}",
            f"option spray_checks {data.get('zombrex_poster_checks', 0)}",
            f"option gift_boxes {data.get('pawnshop_gift_boxes', 0)}",
            f"option level_up_stats {on_off('level_up_stats', False)}",
            f"option combo_cards_as_items {on_off('combo_cards_as_items', False)}",
            f"option moves_as_items {on_off('moves_as_items', False)}",
            f"option collectible_gates {','.join(sorted(self.slot_data.get('collectible_unlocks') or {})) or '-'}",
        ] + ([f"option box_prices {','.join(str(p) for p in self.patched_with)}"] if self.patched_with else [])

    def write_items(self) -> None:
        if not self.wrote_once:
            logger.info(f"Linked to the game in {self.game_dir}")
            self.wrote_once = True
        lines = [f"seed {self.saves_key()}"]   # the plugin's folder name: multiworld and slot
        lines += self.option_lines()
        lines += self.tally_lines()
        for index, item in enumerate(self.items_received, start=1):
            name = self.item_names.lookup_in_game(item.item)
            sender = self.player_names.get(item.player, "") if item.player != self.slot else ""
            lines.append(f"{index}|{name}|{sender}")
        text = "\n".join(lines) + "\n"
        if text == self.last_items_text and os.path.isfile(self.path(ITEMS_FILE)):   # (gone: another client window removed it)
            return
        tmp = self.path("dr2_ap_items.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, self.path(ITEMS_FILE))  # atomic: the plugin never sees half a file
        self.last_items_text = text

    def tally_lines(self) -> typing.List[str]:
        """Checks done / total for each category of this seed, and all checks. A held check counts as done."""
        done = set(self.checked_locations) | set(self.held)
        every = done | set(self.missing_locations)
        lines = []
        for category, label in TALLY_LABELS:
            ids = [i for i in every if LOCATION_CATEGORY.get(i) == category]
            if ids:
                lines.append(f"tally {label}|{sum(1 for i in ids if i in done)}|{len(ids)}")
        if every:
            lines.append(f"tally All checks|{len(done & every)}|{len(every)}")
        progress = self.goal_progress()
        if progress is not None:
            label, done, needed, _ready = progress
            lines.append(f"tally {label}|{min(done, needed)}|{needed}")
        names = [self.item_names.lookup_in_game(item.item) for item in self.items_received]
        lines.append(f"tally Zombrex received|{names.count(ZOMBREX_ITEM)}|{max(names.count(ZOMBREX_ITEM), 4)}")
        return lines

    def update_tracker(self) -> None:
        """Hands the tracker page its data for this second."""
        linked = self.server is not None and self.slot is not None
        names = [self.item_names.lookup_in_game(item.item) for item in self.items_received] if linked else []
        self.tracker.logo_path = find_logo(self.game_dir)
        self.tracker.set_state(build_state(
            set(self.checked_locations) | set(self.held) if linked else set(),
            set(self.missing_locations) - set(self.held) if linked else set(), names,
            self.slot_data if linked else {}, (self.player_names.get(self.slot) or self.auth or "") if linked else "",
            read_live(self.game_dir), self.feed if linked else ()))

    async def read_outbox(self) -> None:
        try:
            with open(self.seed_path(OUTBOX_FILE), encoding="utf-8") as f:
                lines = [line.strip() for line in f if line.strip()]
        except FileNotFoundError:
            lines = []            # nothing found yet in this game folder; a counted goal may still be met already
        except OSError:
            return                # busy this second (the plugin is writing): next time
        if len(lines) < self.sent_lines:
            self.sent_lines = 0  # the file was replaced: send everything again (the server ignores repeats)
        new = lines[self.sent_lines:]
        self.sent_lines = len(lines)
        ids = []
        for line in new:
            if line.startswith("GOAL:"):
                self.goal_lines_seen.add(line)
                continue
            loc = location_name_to_id.get(line)
            if loc is None and "Gift Box " in line:   # a plugin built before the baskets were renamed (2026-11-24)
                loc = location_name_to_id.get(line.replace("Gift Box ", "Gift Basket "))
            if loc is None:
                logger.info(f"Game reported '{line}', which is not a location (ignored).")
            elif loc in self.missing_locations:
                unlock = self.unlock_needed(loc)
                if unlock:
                    if loc not in self.held and self.caught_up:   # (right after a connect the items may not be in yet)
                        logger.info(f"{line} is saved until {unlock} arrives, then sent.")
                        self.game_command(f"found {line}: needs {unlock}")
                    self.held[loc] = unlock
                else:
                    ids.append(loc)
        # Held checks whose unlock item has arrived since.
        for loc in [loc for loc in self.held if not self.unlock_needed(loc)]:
            del self.held[loc]
            if loc in self.missing_locations:
                ids.append(loc)
        if ids:
            await self.send_msgs([{"cmd": "LocationChecks", "locations": ids}])
        self.caught_up = True
        await self.check_goal()

    def unlock_needed(self, loc: int) -> typing.Optional[str]:
        """The unlock item this check still waits for (Collectible Unlocks), or None."""
        unlock = (self.slot_data.get("collectible_unlocks") or {}).get(LOCATION_CATEGORY.get(loc))
        if not unlock:
            return None
        return None if any(self.item_names.lookup_in_game(item.item) == unlock for item in self.items_received) else unlock

    def warp_places(self) -> typing.List[str]:
        """The /warp places this player can reach now (with Area Keys: only the areas their keys open)."""
        if not self.slot_data.get("area_keys"):
            return [name for name, *_rest in WARP_POINTS]
        received = {self.item_names.lookup_in_game(item.item) for item in self.items_received}
        reach = open_areas(key for key in AREA_KEY_NAMES if key in received)
        return [name for name, area, *_rest in WARP_POINTS if area in reach]

    def rescued(self) -> int:
        return sum(1 for loc in self.checked_locations if LOCATION_CATEGORY.get(loc) == "survivor")

    def goal_progress(self) -> typing.Optional[typing.Tuple[str, int, int, bool]]:
        """For the counted goals: (tally label, count so far, target, done). None for The Facts and Overtime."""
        goal, data = self.slot_data.get("goal", 0), self.slot_data
        if goal == 2:
            needed = int(data.get("survivors_needed", 40))
            return "Savior goal", self.rescued(), needed, self.rescued() >= needed
        if goal == 3:
            needed = int(data.get("psychopaths_needed", 8))
            beaten = sum(1 for loc in self.checked_locations if LOCATION_CATEGORY.get(loc) == "psychopath")
            return "Psychopath Hunter goal", beaten, needed, beaten >= needed
        return None

    async def hint_shop(self) -> None:
        """Gift Basket Hints: when Chuck walks into a pawnshop, hint what its baskets hold (once per connection)."""
        if not self.slot_data.get("gift_basket_hints") or not self.slot_data.get("pawnshop_gift_boxes"):
            return
        try:
            x, z = (float(v) for v in read_live(self.game_dir).get("pos", "").split()[:2])
        except ValueError:
            return
        for zone, shop_x, _y, shop_z in PAWNSHOP_PLACES:
            if zone in self.hinted_shops or (x - shop_x) ** 2 + (z - shop_z) ** 2 > HINT_REACH ** 2:
                continue
            self.hinted_shops.add(zone)
            ids = [code for code, index in self.BOX_LOCATIONS.items()
                   if PAWNSHOP_BOXES[index][0] == zone and code in self.missing_locations]
            if ids:
                await self.send_msgs([{"cmd": "LocationScouts", "locations": ids, "create_as_hint": 2}])
                shop = PAWNSHOP_BOXES[self.BOX_LOCATIONS[ids[0]]][1].split(" Pawnshop")[0]
                logger.info(f"Hints sent for the {shop} pawnshop's gift baskets.")

    async def check_goal(self) -> None:
        """Goal 0 The Facts, 1 Overtime (from the plugin's goal lines); 2 to 4 are counted here. The outbox is read from the top after every connect, so a goal line from an
        earlier session counts too."""
        if self.goal_sent or not self.slot_data:
            return
        progress = self.goal_progress()
        if progress is not None:   # Savior, Psychopath Hunter: a count reaches its target
            _label, done, needed, ready = progress
            if ready:
                self.goal_sent = True
                await self.send_msgs([{"cmd": "StatusUpdate", "status": ClientStatus.CLIENT_GOAL}])
                logger.info("Goal complete!")
            return
        wanted = GOAL_LINES.get(self.slot_data.get("goal", 0), GOAL_LINES[0])
        if self.goal_lines_seen & set(wanted):
            self.goal_sent = True
            await self.send_msgs([{"cmd": "StatusUpdate", "status": ClientStatus.CLIENT_GOAL}])
            logger.info("Goal complete!")

    async def send_deaths(self) -> None:
        """One DeathLink for a death the plugin has just noted. Deaths from while the server was away are old news
        by the time the link is back, and are dropped."""
        path = self.path(DEATHS_FILE)
        try:
            age = time.time() - os.path.getmtime(path)
            os.remove(path)
        except OSError:
            return
        if "DeathLink" in self.tags and age < DEATH_MAX_AGE:
            await self.send_death(f"{self.player_names.get(self.slot, 'Chuck')} died in Fortune City.")


async def game_loop(ctx: DR2Context) -> None:
    await asyncio.sleep(1.0)   # let the window open first, so what happens next shows in it
    try:   # a client that was closed while the game still ran left a multiworld's saves in the game
        if SAVE_SWAP_WORKS_HERE and os.path.isdir(ctx.game_dir) and ctx.saves().active() is not None:
            ctx.saves().swap_out()
    except OSError as e:
        logger.error(f"Saves could not be swapped back: {e}")
    while not ctx.exit_event.is_set():
        try:
            ready = ctx.game_ready()
            linked = ready and ctx.server and ctx.slot is not None and ctx.room_seed and ctx.saves_ready() \
                and ctx.seed_folder_ready()
            if linked:
                ctx.write_items()
                ctx.linked_this_session = True
            if ready and (linked or getattr(ctx, "linked_this_session", False)):
                # Keep the items file fresh, also while the server is gone for a moment: the plugin only acts (holds
                # the clock, keeps timers, writes what Chuck does to the outbox) while a client is alive, and what it
                # wrote is sent once the link is back.
                try:
                    os.utime(ctx.path(ITEMS_FILE))
                except OSError:
                    pass
            if linked:
                await ctx.read_outbox()
                await ctx.send_deaths()
                await ctx.hint_shop()
            if ready and ctx.server and ctx.slot is not None:
                ctx.update_box_labels()
            ctx.update_tracker()
        except Exception as e:  # keep the bridge alive whatever happens
            logger.exception(f"Bridge error: {e}")
        await asyncio.sleep(1.0)


def launch(*args: str) -> None:
    async def main(args) -> None:
        ctx = DR2Context(args.connect, args.password)
        ctx.server_task = asyncio.create_task(server_loop(ctx), name="server loop")
        loop = asyncio.create_task(game_loop(ctx), name="DR2 game loop")
        ctx.tracker.start()
        if gui_enabled:
            ctx.run_gui()
        ctx.run_cli()
        await ctx.exit_event.wait()
        loop.cancel()
        ctx.tracker.stop()
        ctx.leave_game_folder()
        await ctx.shutdown()

    import colorama

    parser = get_base_parser(description="Dead Rising 2 Archipelago client.")
    parsed = parser.parse_args(args)
    colorama.just_fix_windows_console()
    asyncio.run(main(parsed))
    colorama.deinit()
