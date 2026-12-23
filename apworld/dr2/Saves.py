"""Save swapping: every multiworld gets its own Dead Rising 2 save file, and the player's own saves are kept safe.

The game keeps ALL its save slots in one file, <Steam>/userdata/<steam id>/45740/remote/DR2SAVE.DR2S. So:

  swap in    (the client has connected, the game is closed) the player's file is moved to
             <game>/dr2_ap_saves/own/ and the multiworld's file, if it has one yet, takes its place. A multiworld
             without a file starts with no saves at all, so nothing from another run can leak in.
  swap out   (the client is closing, or connects to another multiworld, and the game is closed) the multiworld's
             file is put away in <game>/dr2_ap_saves/<seed>_<slot>/ and the player's own file is put back.

A small note file (swap.json) says a swap is in place, so a client that was closed while the game still ran, or
that crashed, puts things back the next time it starts. Nothing is ever deleted: every file that is replaced is
first copied to dr2_ap_saves/backups/ (the newest 20 are kept).

Files are only ever moved while the game is closed: the game writes its save while it runs, and Steam Cloud
compares the file when the game starts and stops. A file that is put in place gets the current time as its
"changed" time, so Steam sees it as the newer one and does not fetch the old one back from the cloud. Steam may
still ask which to keep ("Cloud conflict"): the local file is always the right answer.
"""
import filecmp
import json
import os
import shutil
import subprocess
import sys
import time
import typing

SAVE_NAME = "DR2SAVE.DR2S"
APP_ID = "45740"
SAVES_DIR = "dr2_ap_saves"
OWN_DIR = "own"
BACKUPS_DIR = "backups"
NOTE_FILE = "swap.json"
KEPT_BACKUPS = 20
EXE_NAME = "deadrising2.exe"


_seen_running = -100.0   # when the game was last seen running (time.monotonic)
_seen_closed = -100.0    # ... and seen closed


def game_running() -> bool:
    """Whether the game is running (Windows only; elsewhere the answer is "unknown", which counts as running)."""
    if sys.platform != "win32":
        return True
    global _seen_running, _seen_closed
    if time.monotonic() - _seen_running < 5:   # asked every second in places; "running" is good for a few seconds
        return True
    if time.monotonic() - _seen_closed < 2:     # and "closed" for a moment (a release can send dozens of messages)
        return False
    try:
        out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {EXE_NAME}", "/FO", "CSV", "/NH"], capture_output=True,
                             text=True, timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except (OSError, subprocess.SubprocessError):
        return True
    if EXE_NAME in out.lower():
        _seen_running = time.monotonic()
        return True
    _seen_closed = time.monotonic()
    return False


def steam_roots(game_dir: str) -> typing.List[str]:
    """Folders that may hold Steam's userdata: where Steam says it is installed, then three levels above the game."""
    roots: typing.List[str] = []
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
                roots.append(os.path.normpath(winreg.QueryValueEx(key, "SteamPath")[0]))
        except OSError:
            pass
    roots.append(os.path.normpath(os.path.join(game_dir, "..", "..", "..")))
    return roots


def active_steam_account() -> typing.Optional[str]:
    """The Steam account logged in right now (its userdata folder name), or None."""
    if sys.platform != "win32":
        return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam\ActiveProcess") as key:
            user = int(winreg.QueryValueEx(key, "ActiveUser")[0])
    except (OSError, ValueError):
        return None
    return str(user) if user else None


def find_save_folder(game_dir: str, roots: typing.Optional[typing.List[str]] = None,
                     active: typing.Optional[str] = "?") -> typing.Optional[str]:
    """The folder the game's save file lives in, or None. With several Steam accounts: the one logged in, else the
    one used last."""
    if active == "?":
        active = active_steam_account()
    found: typing.List[typing.Tuple[float, str]] = []
    for root in (roots if roots is not None else steam_roots(game_dir)):
        userdata = os.path.join(root, "userdata")
        if not os.path.isdir(userdata):
            continue
        for account in os.listdir(userdata):
            app = os.path.join(userdata, account, APP_ID)
            if not os.path.isdir(app):
                continue
            remote = os.path.join(app, "remote")
            save = os.path.join(remote, SAVE_NAME)
            used = os.path.getmtime(save) if os.path.isfile(save) else os.path.getmtime(app)
            if active is not None and account == active:
                return remote
            found.append((used, remote))
    return max(found)[1] if found else None


class SaveSwap:
    """All the moving of save files. `running` says whether the game is running; `log` takes one line of text."""

    def __init__(self, game_dir: str, save_folder: typing.Optional[str] = None,
                 running: typing.Callable[[], bool] = game_running, log: typing.Callable[[str], None] = print):
        self.store = os.path.join(game_dir, SAVES_DIR)
        self.save_folder = save_folder if save_folder is not None else find_save_folder(game_dir)
        self.running = running
        self.log = log

    # ------------------------------------------------------------------ small parts

    @property
    def save_file(self) -> str:
        return os.path.join(self.save_folder or "", SAVE_NAME)

    @property
    def note_file(self) -> str:
        return os.path.join(self.store, NOTE_FILE)

    def active(self) -> typing.Optional[str]:
        """The multiworld whose saves are in the game right now (its key), or None when the player's own are."""
        try:
            with open(self.note_file, encoding="utf-8") as f:
                return str(json.load(f)["key"])
        except (OSError, ValueError, KeyError):
            return None

    def _backup(self, path: str, label: str) -> None:
        if not os.path.isfile(path):
            return
        folder = os.path.join(self.store, BACKUPS_DIR)
        os.makedirs(folder, exist_ok=True)
        for name in os.listdir(folder):   # the very same file is kept once
            if filecmp.cmp(path, os.path.join(folder, name), shallow=False):
                return
        shutil.copy2(path, os.path.join(folder, f"{time.strftime('%Y%m%d-%H%M%S')}-{int(time.time() * 1000) % 1000:03d}-{label}.DR2S"))
        kept = sorted(os.listdir(folder))
        for name in kept[:-KEPT_BACKUPS]:
            os.remove(os.path.join(folder, name))

    def _put_away(self, folder_name: str, label: str) -> None:
        """The save file in the game goes to dr2_ap_saves/<folder_name>/ (replacing what is there, after a backup)."""
        if not os.path.isfile(self.save_file):
            return
        folder = os.path.join(self.store, folder_name)
        os.makedirs(folder, exist_ok=True)
        self._backup(self.save_file, label)
        target = os.path.join(folder, SAVE_NAME)
        if os.path.isfile(target):
            self._backup(target, label + "-replaced")   # never dropped without a copy
            os.remove(target)
        shutil.move(self.save_file, target)

    def _put_in_place(self, folder_name: str) -> bool:
        """dr2_ap_saves/<folder_name>/'s save file becomes the game's (a copy; the stored one stays). False if none."""
        source = os.path.join(self.store, folder_name, SAVE_NAME)
        if not os.path.isfile(source):
            return False
        os.makedirs(self.save_folder, exist_ok=True)
        shutil.copy2(source, self.save_file)
        os.utime(self.save_file)   # "changed just now": Steam Cloud then takes this file, and does not fetch the old one
        return True

    # ------------------------------------------------------------------ the two moves

    def ready(self) -> typing.Optional[str]:
        """None when files may be moved now, else the reason they may not."""
        if not self.save_folder:
            return "the game's save folder was not found (start the game once, or check the Steam folder)"
        if self.running():
            return "the game is running"
        return None

    def swap_in(self, key: str) -> bool:
        """Make `key`'s saves the game's. True when they are in place (also when they already were)."""
        if self.active() == key:
            return True
        why = self.ready()
        if why:
            self.log(f"Saves not swapped yet: {why}.")
            return False
        if self.active() is not None and not self.swap_out():
            return False
        os.makedirs(self.store, exist_ok=True)
        self._put_away(OWN_DIR, "own")
        # The note is written before the multiworld's file goes in: if anything stops here, the next start puts the
        # player's own saves back instead of taking a multiworld's file for theirs.
        with open(self.note_file + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"key": key, "since": time.strftime("%Y-%m-%d %H:%M:%S")}, f)
        os.replace(self.note_file + ".tmp", self.note_file)   # whole or not at all
        had = self._put_in_place(key)
        self.log("Saves swapped: your own saves are put away, and " +
                 ("this multiworld's saves are in the game." if had else "this multiworld starts with no saves (start a New Game)."))
        return True

    def swap_out(self) -> bool:
        """Put the multiworld's saves away and the player's own back. True when the player's own are in place."""
        key = self.active()
        if key is None:
            return True
        why = self.ready()
        if why:
            self.log(f"Your own saves are not back yet: {why}. They are put back the next time the client starts or closes "
                     f"with the game closed.")
            return False
        self._put_away(key, "multiworld")
        had = self._put_in_place(OWN_DIR)
        os.remove(self.note_file)
        self.log("Saves swapped back: " + ("your own saves are in the game again." if had else
                                           "you had no saves of your own before, so the game has none now."))
        return True
