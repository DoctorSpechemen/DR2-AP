"""Sets the game up for Archipelago, so players never run a patcher themselves.

The client calls `ensure` while the game is closed. It changes two of the game's files, keeping the untouched copy
of each beside it as "<name>.original" the first time:

    data/datafile.big          missions.txt gets the mod's hidden bridge mission (BridgeMission.py) and the pawnshops
                               sell the twenty gift baskets and nothing else; items.txt shows the baskets' model
    data/frontend/str_en.bcs   the mod's texts (GameText.py)

Every patch starts from the ".original" copies, so patching again is harmless. A small stamp file in the game
folder (dr2_ap_patch.txt) says which version of the patch is in place and which datafile.big it wrote. When either
no longer matches (a new mod version changed the shops, or Steam put the game's own files back) the game is
patched again. `restore` puts the originals back.

Only values are changed in the game's own missions, never their shape: a save stops loading ("corrupt") when parts
are added to or taken from one of them.
"""
import hashlib
import os
import re
import shutil
import struct
import typing
import zlib

from . import BridgeMission
from .Data import BOX_TEXT_BASE, GAME_TEXTS, PAWNSHOP_BOXES
from .GameText import TEXT_FILE, read_table, write_texts

DATA_FILE = os.path.join("data", "datafile.big")
STAMP_FILE = "dr2_ap_patch.txt"
PATCH_FORMAT = "1"   # raise when the way the files are built changes without the inputs below changing


class PatchError(Exception):
    """The game could not be set up; the message says what to do."""


# ------------------------------------------------------------------ the game's .big archive

def _entries(data: bytes) -> typing.List[typing.Tuple[str, typing.List[int]]]:
    """(file name, header fields) for each entry: name offset, hash, stored size, size, offset, alignment, flags."""
    count, index = struct.unpack_from("<II", data, 12)
    entries = []
    for i in range(count):
        fields = list(struct.unpack_from("<7I", data, index + i * 28))
        name = data[fields[0]:data.index(b"\0", fields[0])].decode("latin1").replace("\\", "/").rsplit("/", 1)[-1]
        entries.append((name, fields))
    return entries


def read_entry(data: bytes, name: str) -> bytes:
    for entry_name, (_no, _hash, stored, _size, offset, _align, flags) in _entries(data):
        if entry_name == name:
            raw = data[offset:offset + stored]
            if not flags:
                return raw
            raw = raw[4:]   # a compressed entry starts with its size
            try:
                return zlib.decompress(raw)
            except zlib.error:
                return zlib.decompress(raw, -15)
    raise PatchError(f"{name} was not found in {DATA_FILE}. Is this the Dead Rising 2 folder?")


def replace_entries(data: bytes, replacements: typing.Dict[str, bytes]) -> bytes:
    """The archive with the named entries replaced. Every other entry keeps its original bytes."""
    entries = _entries(data)
    first = min(fields[4] for _name, fields in entries)
    index = struct.unpack_from("<I", data, 16)[0]
    head, body, used = bytearray(data[:first]), bytearray(), set()
    for i, (name, (no, hash_, stored, size, offset, align, flags)) in enumerate(entries):
        blob = data[offset:offset + stored]
        if name in replacements:
            raw = replacements[name]
            used.add(name)
            if flags:
                packer = zlib.compressobj(9, zlib.DEFLATED, 12)
                blob = struct.pack(">I", len(raw)) + packer.compress(raw) + packer.flush()
            else:
                blob = raw
            size, stored = len(raw), len(blob)
        body += b"\0" * ((-(first + len(body))) % align if align else 0)
        offset = first + len(body)
        body += blob
        struct.pack_into("<7I", head, index + i * 28, no, hash_, stored, size, offset, align, flags)
    if used != set(replacements):
        raise PatchError(f"{DATA_FILE} is missing {sorted(set(replacements) - used)}")
    struct.pack_into("<I", head, 8, len(head) + len(body))
    return bytes(head + body)


# ------------------------------------------------------------------ the pawnshops

SHOP_LINE = re.compile(rb'(cMissionPawnShopAddItem \w+\s*\{\s*Item = ")([^"]+)("\s+Price = ")\d+("\s+PriceInflation = ")[^"]*(")')
GIFT_BASKET_LOOK = {b"AssetFilename": b"giftbox", b"MergedFilename": b"data/dynamicprops/Key_giftbasket"}


def shop_missions(missions: bytes) -> bytes:
    """Every pawnshop line sells nothing (price 0), except the twenty items behind the gift baskets, which cost the
    basket's price on all four days, with no price rise."""
    prices = {item.encode("ascii"): price for _zone, _name, _prop, item, price in PAWNSHOP_BOXES}
    priced = []

    def reprice(match):
        price = prices.get(match.group(2), 0)
        if price:
            priced.append(match.group(2))
        return match.group(1) + match.group(2) + match.group(3) + str(price).encode() + match.group(4) + b"0" + match.group(5)

    missions, lines = SHOP_LINE.subn(reprice, missions)
    if lines != 177 or len(priced) != 80 or any(priced.count(item) != 4 for item in prices):
        raise PatchError("The game's pawnshop list is not the one this mod knows (is the game up to date?).")
    return missions


def shop_items(items: bytes) -> bytes:
    """The twenty shelf props look like the game's gift basket and show a text of their own (BOX_TEXT_BASE + i)."""
    for index, (_zone, _name, prop, item, _price) in enumerate(PAWNSHOP_BOXES):
        block = re.search(rb'cPawnShopDisplayItem ' + prop.encode() + rb'\s*\{[^}]*\}', items)
        if not block or (b'ItemToSpawn = "' + item.encode() + b'"') not in block.group(0):
            raise PatchError("The game's pawnshop shelves are not the ones this mod knows (is the game up to date?).")
        text = block.group(0)
        for key, value in list(GIFT_BASKET_LOOK.items()) + [(b"DisplayName", str(BOX_TEXT_BASE + index).encode())]:
            text, count = re.subn(rb'(\t' + key + rb' = ")[^"]*(")', rb'\g<1>' + value + rb'\g<2>', text)
            if count != 1:
                raise PatchError("The game's pawnshop shelves are not the ones this mod knows (is the game up to date?).")
        items = items[:block.start()] + text + items[block.end():]
    return items


def build_data(original: bytes) -> bytes:
    """The patched datafile.big, made from the game's original one."""
    missions = read_entry(original, "missions.txt")
    if BridgeMission.MARKER in missions:
        raise PatchError(f"{DATA_FILE}.original is already patched. Use Steam's \"Verify integrity of game files\", "
                         f"delete {DATA_FILE}.original, and start the client again.")
    missions = shop_missions(BridgeMission.add_bridge(missions))
    items = shop_items(read_entry(original, "items.txt"))
    return replace_entries(original, {"missions.txt": missions, "items.txt": items})


# ------------------------------------------------------------------ setting up, checking, undoing

def version() -> str:
    """Changes whenever what the patch writes changes: a new bridge mission, new basket prices, new texts."""
    inputs = repr((PATCH_FORMAT, BridgeMission.build(), PAWNSHOP_BOXES, sorted(GAME_TEXTS.items())))
    return hashlib.sha1(inputs.encode("utf-8")).hexdigest()[:12]


def _stamp(game_dir: str) -> str:
    """What the stamp should say for the datafile.big in place now: the patch version, and that file's size and time."""
    info = os.stat(os.path.join(game_dir, DATA_FILE))
    return f"{version()} {info.st_size} {info.st_mtime_ns}\n"


def is_patched(game_dir: str) -> bool:
    try:
        with open(os.path.join(game_dir, STAMP_FILE), encoding="utf-8") as f:
            return f.read() == _stamp(game_dir)
    except OSError:
        return False


def _keep_original(path: str, is_mod_file: typing.Callable[[bytes], bool]) -> None:
    """Keeps the game's own copy of a file as "<path>.original" the first time."""
    original = path + ".original"
    if os.path.isfile(original):
        return
    with open(path, "rb") as f:
        if is_mod_file(f.read()):
            raise PatchError(f"{os.path.basename(path)} was already changed by an older version of this mod, and its "
                             f"original is gone. Use Steam's \"Verify integrity of game files\", then start the client again.")
    shutil.copy2(path, original)


DAMAGED = ("The game's data file could not be read. In Steam, right-click Dead Rising 2, Properties, Installed Files, "
           "\"Verify integrity of game files\", then start the client again.")


def patch(game_dir: str) -> None:
    """Sets the game up. The game must be closed. Raises PatchError (or OSError) when it cannot."""
    try:
        _patch(game_dir)
    except (struct.error, zlib.error, IndexError, KeyError, UnicodeDecodeError) as e:
        raise PatchError(DAMAGED) from e


def _patch(game_dir: str) -> None:
    data_path = os.path.join(game_dir, DATA_FILE)
    text_path = os.path.join(game_dir, TEXT_FILE)
    for path in (data_path, text_path):
        if not os.path.isfile(path):
            raise PatchError(f"{os.path.relpath(path, game_dir)} was not found. Is this the Dead Rising 2 folder?")
    _keep_original(data_path, lambda data: BridgeMission.MARKER in read_entry(data, "missions.txt"))
    _keep_original(text_path, lambda data: BOX_TEXT_BASE in read_table(data)[0])
    with open(data_path + ".original", "rb") as f:
        built = build_data(f.read())
    with open(data_path + ".tmp", "wb") as f:
        f.write(built)
    os.replace(data_path + ".tmp", data_path)
    write_texts(game_dir)
    with open(os.path.join(game_dir, STAMP_FILE), "w", encoding="utf-8") as f:
        f.write(_stamp(game_dir))


def restore(game_dir: str) -> int:
    """Puts the game's own files back. Returns how many were put back."""
    put_back = 0
    for path in (os.path.join(game_dir, DATA_FILE), os.path.join(game_dir, TEXT_FILE)):
        if os.path.isfile(path + ".original"):
            shutil.copyfile(path + ".original", path)
            put_back += 1
    try:
        os.remove(os.path.join(game_dir, STAMP_FILE))
    except OSError:
        pass
    return put_back
