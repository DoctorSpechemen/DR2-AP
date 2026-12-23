"""Setting the game up (Patch.py). The full patch needs the game's own data, which cannot be kept here; it was checked
byte for byte against the old installer on the real game files. These tests cover the archive, the stamp and undo."""
import os
import shutil
import struct
import tempfile
import unittest
import zlib

from .. import Patch


def make_big(files):
    """A small archive in the game's .big layout: (name, data, compressed) entries."""
    count = len(files)
    index = 24
    names_at = index + 28 * count
    names = b"".join(name.encode() + b"\0" for name, _data, _packed in files)
    body_at = names_at + len(names)
    head = bytearray(struct.pack("<6I", 0x42494721, 0, 0, count, index, names_at)) + bytes(28 * count) + names
    body = bytearray()
    name_offset = names_at
    for i, (name, data, packed) in enumerate(files):
        blob = struct.pack(">I", len(data)) + zlib.compress(data) if packed else data
        struct.pack_into("<7I", head, index + 28 * i, name_offset, 0, len(blob), len(data), body_at + len(body), 0, int(packed))
        body += blob
        name_offset += len(name) + 1
    struct.pack_into("<I", head, 8, len(head) + len(body))
    return bytes(head + body)


class TestArchive(unittest.TestCase):
    files = [("missions.txt", b"mission text " * 50, True), ("items.txt", b"item list", False), ("other.bin", b"\x01\x02", True)]

    def test_read_every_entry(self):
        big = make_big(self.files)
        for name, data, _packed in self.files:
            self.assertEqual(Patch.read_entry(big, name), data)

    def test_replace_keeps_the_rest(self):
        big = make_big(self.files)
        new = Patch.replace_entries(big, {"missions.txt": b"new missions", "items.txt": b"new items, longer than before"})
        self.assertEqual(Patch.read_entry(new, "missions.txt"), b"new missions")
        self.assertEqual(Patch.read_entry(new, "items.txt"), b"new items, longer than before")
        self.assertEqual(Patch.read_entry(new, "other.bin"), b"\x01\x02")
        self.assertEqual(struct.unpack_from("<I", new, 8)[0], len(new))
        self.assertEqual(Patch.replace_entries(big, {}), big)   # nothing replaced: the same bytes

    def test_missing_entry_is_a_clear_error(self):
        with self.assertRaises(Patch.PatchError):
            Patch.read_entry(make_big(self.files), "nope.txt")
        with self.assertRaises(Patch.PatchError):
            Patch.replace_entries(make_big(self.files), {"nope.txt": b""})


class TestStampAndRestore(unittest.TestCase):
    def setUp(self):
        self.game = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.game, "data", "frontend"))
        for path, data in ((Patch.DATA_FILE, b"patched data"), (Patch.TEXT_FILE, b"patched text")):
            with open(os.path.join(self.game, path), "wb") as f:
                f.write(data)
            with open(os.path.join(self.game, path + ".original"), "wb") as f:
                f.write(b"original")

    def tearDown(self):
        shutil.rmtree(self.game, ignore_errors=True)

    def test_stamp_follows_version_and_file(self):
        self.assertFalse(Patch.is_patched(self.game))                  # no stamp yet
        with open(os.path.join(self.game, Patch.STAMP_FILE), "w", encoding="utf-8") as f:
            f.write(Patch._stamp(self.game, Patch.basket_prices()))
        self.assertTrue(Patch.is_patched(self.game))
        with open(os.path.join(self.game, Patch.DATA_FILE), "ab") as f:   # Steam put another file back
            f.write(b"!")
        self.assertFalse(Patch.is_patched(self.game))
        self.assertEqual(len(Patch.version()), 12)

    def test_stamp_knows_the_prices(self):
        normal, cheap = Patch.basket_prices(), Patch.basket_prices(25)
        with open(os.path.join(self.game, Patch.STAMP_FILE), "w", encoding="utf-8") as f:
            f.write(Patch._stamp(self.game, cheap))
        self.assertEqual(Patch.patched_prices(self.game), cheap)
        self.assertTrue(Patch.is_patched(self.game))                 # set up, whatever the prices
        self.assertTrue(Patch.is_patched(self.game, cheap))
        self.assertFalse(Patch.is_patched(self.game, normal))        # but not with these prices
        self.assertNotEqual(Patch.version(cheap), Patch.version(normal))
        with open(os.path.join(self.game, Patch.STAMP_FILE), "w", encoding="utf-8") as f:
            f.write("abcdef 1 2\n")                                  # a stamp from 1.0 has no prices: patch again
        self.assertIsNone(Patch.patched_prices(self.game))

    def test_restore_puts_originals_back(self):
        with open(os.path.join(self.game, Patch.STAMP_FILE), "w", encoding="utf-8") as f:
            f.write(Patch._stamp(self.game, Patch.basket_prices()))
        self.assertEqual(Patch.restore(self.game), 2)
        for path in (Patch.DATA_FILE, Patch.TEXT_FILE):
            with open(os.path.join(self.game, path), "rb") as f:
                self.assertEqual(f.read(), b"original")
        self.assertFalse(os.path.exists(os.path.join(self.game, Patch.STAMP_FILE)))

    def test_missing_game_files_are_a_clear_error(self):
        empty = tempfile.mkdtemp()
        try:
            with self.assertRaises(Patch.PatchError):
                Patch.patch(empty)
        finally:
            shutil.rmtree(empty)


class TestDamagedGame(unittest.TestCase):
    def test_a_damaged_data_file_gives_one_clear_message(self):
        game = tempfile.mkdtemp()
        try:
            os.makedirs(os.path.join(game, "data", "frontend"))
            with open(os.path.join(game, Patch.DATA_FILE), "wb") as f:
                f.write(b"junk")
            with open(os.path.join(game, Patch.TEXT_FILE), "wb") as f:
                f.write(b"junk")
            with self.assertRaises(Patch.PatchError) as caught:
                Patch.patch(game)
            self.assertIn("Verify integrity", str(caught.exception))
        finally:
            shutil.rmtree(game, ignore_errors=True)
