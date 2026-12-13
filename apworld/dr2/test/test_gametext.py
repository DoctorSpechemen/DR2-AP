import os
import tempfile
import unittest

from ..Data import BOX_TEXT_BASE, GAME_TEXTS, PAWNSHOP_BOXES
from ..GameText import TEXT_FILE, box_label, build_table, clean, read_table, weapon_labels, write_texts


class TestGameText(unittest.TestCase):
    def make_game(self) -> str:
        self.tmp = tempfile.TemporaryDirectory()
        game = self.tmp.name
        os.makedirs(os.path.join(game, "data", "frontend"))
        original = build_table({100: b"Hello", 85010: b"Gift Basket", 50737: b"Dynameat", 50352: b"Rocket Launcher"}, 4000)
        with open(os.path.join(game, TEXT_FILE + ".original"), "wb") as f:
            f.write(original)
        with open(os.path.join(game, TEXT_FILE), "wb") as f:
            f.write(original)
        return game

    def tearDown(self) -> None:
        if hasattr(self, "tmp"):
            self.tmp.cleanup()

    def test_table_round_trip(self) -> None:
        data = build_table({5: b"a", 2: b"bb"}, 200)
        texts, padding = read_table(data)
        self.assertEqual(texts, {2: b"bb", 5: b"a"})
        self.assertEqual(build_table(texts, 200), data)
        with self.assertRaises(ValueError):
            build_table({1: b"x" * 300}, 200)

    def test_labels_are_written_and_reset(self) -> None:
        game = self.make_game()
        write_texts(game, {0: "Ann's Hookshot", 3: "Your Case 3 Missions"})
        with open(os.path.join(game, TEXT_FILE), "rb") as f:
            data = f.read()
        self.assertEqual(len(data), 4000)   # the file keeps its size
        texts, _ = read_table(data)
        self.assertEqual(texts[100], b"Hello")
        self.assertEqual(texts[88801], b"Mr. Archipelago")
        self.assertEqual(texts[BOX_TEXT_BASE], b"Ann's Hookshot")
        self.assertEqual(texts[BOX_TEXT_BASE + 3], b"Your Case 3 Missions")
        self.assertEqual(texts[BOX_TEXT_BASE + 1], b"Archipelago Gift Basket")
        self.assertEqual(len([t for t in texts if BOX_TEXT_BASE <= t < BOX_TEXT_BASE + len(PAWNSHOP_BOXES)]), 20)
        write_texts(game, None)
        texts, _ = read_table(open(os.path.join(game, TEXT_FILE), "rb").read())
        self.assertEqual(texts[BOX_TEXT_BASE], b"Archipelago Gift Basket")
        self.assertEqual(set(GAME_TEXTS) - set(texts), set())

    def test_labels_are_tidy(self) -> None:
        self.assertEqual(box_label("Hookshot", "Ann", False), "Ann's Hookshot")
        self.assertEqual(box_label("Inventory Slot", "Chuck", True), "Your Inventory Slot")
        self.assertEqual(clean("Zoë's  Sword"), b"Zo?'s Sword")
        long = clean("A" * 80)
        self.assertEqual(len(long), 40)
        self.assertTrue(long.endswith(b"..."))


    def test_weapon_labels_when_boxes_are_off(self) -> None:
        game = self.make_game()
        labels = weapon_labels(game)
        self.assertEqual(labels[0], "Rocket Launcher Gift Basket")
        self.assertEqual(labels[5], "Dynameat Gift Basket")
        self.assertNotIn(1, labels)   # a text the table lacks keeps the plain name
