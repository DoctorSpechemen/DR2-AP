"""The game's English text table (data/frontend/str_en.bcs), and the gift box labels the client writes into it.

Layout: uint32 count, then count ids (ascending), then count offsets from the start of the file, then the texts
(UTF-8, each ended by a zero byte), then zero padding. Every language's table is the same size, so new texts use
up padding and the file keeps its size. The game reads this file once, when it starts: it may only be written
while the game is closed.

The installer (tools/patch_game.py) keeps the untouched table as str_en.bcs.original; every write here starts
from that copy, so writing again and again never piles anything up.
"""
import os
import struct
import typing

from .Data import BOX_TEXT_BASE, BOX_WEAPON_TEXTS, GAME_TEXTS, PAWNSHOP_BOXES

TEXT_FILE = os.path.join("data", "frontend", "str_en.bcs")
LABEL_LENGTH = 40   # a shelf label longer than this is cut, so it stays on screen


def read_table(data: bytes) -> typing.Tuple[typing.Dict[int, bytes], int]:
    count = struct.unpack_from("<I", data, 0)[0]
    ids = struct.unpack_from(f"<{count}I", data, 4)
    offsets = struct.unpack_from(f"<{count}I", data, 4 + 4 * count)
    texts, end_of_texts = {}, 0
    for text_id, offset in zip(ids, offsets):
        end = data.index(b"\0", offset)
        texts[text_id] = data[offset:end]
        end_of_texts = max(end_of_texts, end + 1)
    return texts, len(data) - end_of_texts


def build_table(texts: typing.Dict[int, bytes], size: int) -> bytes:
    ids = sorted(texts)
    count = len(ids)
    offset = 4 + 8 * count
    offsets, body = [], bytearray()
    for text_id in ids:
        offsets.append(offset + len(body))
        body += texts[text_id] + b"\0"
    table = struct.pack(f"<I{count}I{count}I", count, *ids, *offsets) + bytes(body)
    if len(table) > size:
        raise ValueError("the texts do not fit in the game's text table")
    return table + b"\0" * (size - len(table))


def clean(text: str) -> bytes:
    """The game's font only has plain letters: anything else becomes '?', and long labels are cut."""
    text = " ".join(text.split())
    if len(text) > LABEL_LENGTH:
        text = text[:LABEL_LENGTH - 3].rstrip() + "..."
    return text.encode("ascii", "replace")


def box_label(item: str, owner: str, mine: bool) -> str:
    return f"Your {item}" if mine else f"{owner}'s {item}"


def weapon_labels(game_dir: str) -> typing.Dict[int, str]:
    """With gift boxes off: each box is labelled with the weapon it still holds ("Dynameat Gift Basket"), read from
    the game's own (untouched) text table. Raises OSError when that table cannot be read."""
    with open(os.path.join(game_dir, TEXT_FILE + ".original"), "rb") as f:
        texts, _padding = read_table(f.read())
    labels = {}
    for index, text_id in enumerate(BOX_WEAPON_TEXTS):
        if text_id in texts:
            labels[index] = texts[text_id].decode("utf-8", "replace") + " Gift Basket"
    return labels


def write_texts(game_dir: str, labels: typing.Optional[typing.Dict[int, str]] = None) -> None:
    """Writes the mod's texts into the game, with the given gift box labels (box index -> text); boxes without
    one say "Archipelago Gift Basket". Raises OSError when the file cannot be read or written."""
    path = os.path.join(game_dir, TEXT_FILE)
    with open(path + ".original", "rb") as f:
        source = f.read()
    texts, _padding = read_table(source)
    for text_id, text in GAME_TEXTS.items():
        texts[text_id] = clean(text)
    for index in range(len(PAWNSHOP_BOXES)):
        texts[BOX_TEXT_BASE + index] = clean((labels or {}).get(index, GAME_TEXTS[BOX_TEXT_BASE + index]))
    table = build_table(texts, len(source))
    try:
        with open(path, "rb") as f:
            if f.read() == table:
                return
    except OSError:
        pass
    with open(path + ".tmp", "wb") as f:
        f.write(table)
    os.replace(path + ".tmp", path)
