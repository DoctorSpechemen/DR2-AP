import os
import tempfile
import unittest

from ..Saves import SAVE_NAME, SaveSwap, find_save_folder


class TestSaveSwap(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.game = os.path.join(self.tmp.name, "steamapps", "common", "Dead Rising 2")
        self.remote = os.path.join(self.tmp.name, "userdata", "1234", "45740", "remote")
        os.makedirs(self.game)
        os.makedirs(self.remote)
        self.is_running = False
        self.said = []
        self.swap = SaveSwap(self.game, save_folder=self.remote, running=lambda: self.is_running, log=self.said.append)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def write(self, text: str) -> None:
        with open(os.path.join(self.remote, SAVE_NAME), "w") as f:
            f.write(text)

    def read(self) -> str:
        path = os.path.join(self.remote, SAVE_NAME)
        return open(path).read() if os.path.isfile(path) else "<none>"

    def test_finds_the_save_folder_above_the_game(self) -> None:
        self.assertEqual(find_save_folder(self.game, roots=[self.tmp.name]), self.remote)
        self.assertIsNone(find_save_folder(self.game, roots=[self.game]))

    def test_round_trip_keeps_every_save_apart(self) -> None:
        self.write("own")
        self.assertTrue(self.swap.swap_in("seedA_1"))
        self.assertEqual(self.read(), "<none>")            # a new multiworld starts with no saves
        self.assertEqual(self.swap.active(), "seedA_1")
        self.write("A")
        self.assertTrue(self.swap.swap_in("seedA_1"))      # asked again: nothing moves
        self.assertEqual(self.read(), "A")
        self.assertTrue(self.swap.swap_out())
        self.assertEqual(self.read(), "own")
        self.assertIsNone(self.swap.active())
        self.write("own, played on")
        self.assertTrue(self.swap.swap_in("seedB_1"))
        self.assertEqual(self.read(), "<none>")
        self.write("B")
        self.assertTrue(self.swap.swap_in("seedA_1"))      # straight from one multiworld to another
        self.assertEqual(self.read(), "A")
        self.assertTrue(self.swap.swap_out())
        self.assertEqual(self.read(), "own, played on")
        self.assertTrue(self.swap.swap_in("seedB_1"))
        self.assertEqual(self.read(), "B")

    def test_nothing_moves_while_the_game_runs(self) -> None:
        self.write("own")
        self.is_running = True
        self.assertFalse(self.swap.swap_in("seedA_1"))
        self.assertEqual(self.read(), "own")
        self.is_running = False
        self.assertTrue(self.swap.swap_in("seedA_1"))
        self.write("A")
        self.is_running = True
        self.assertFalse(self.swap.swap_out())             # the client closes while the game still runs
        self.assertEqual(self.read(), "A")
        self.assertEqual(self.swap.active(), "seedA_1")
        self.is_running = False
        self.assertTrue(self.swap.swap_out())              # the next start puts things back
        self.assertEqual(self.read(), "own")

    def test_no_saves_of_your_own_and_backups(self) -> None:
        self.assertTrue(self.swap.swap_in("seedA_1"))      # the player had never saved
        self.write("A")
        self.assertTrue(self.swap.swap_out())
        self.assertEqual(self.read(), "<none>")
        self.assertTrue(self.swap.swap_in("seedA_1"))
        self.assertEqual(self.read(), "A")
        backups = os.listdir(os.path.join(self.game, "dr2_ap_saves", "backups"))
        self.assertEqual(len(backups), 1)                  # the multiworld's file, copied when it was put away

    def test_no_save_folder(self) -> None:
        lost = SaveSwap(self.game, save_folder="", running=lambda: False, log=self.said.append)
        self.assertFalse(lost.swap_in("seedA_1"))
        self.assertIn("save folder was not found", self.said[-1])
