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

    def test_a_stored_save_is_never_replaced_without_a_copy(self) -> None:
        # The note of whose saves are in the game is lost while a multiworld's are: the next swap takes that file for
        # the player's own and stores it over the real one. The real one must still exist in the backups.
        self.write("my own save")
        self.assertTrue(self.swap.swap_in("seedA_1"))
        self.write("multiworld save")
        os.remove(self.swap.note_file)
        self.assertTrue(self.swap.swap_in("seedB_1"))
        backups = os.path.join(self.swap.store, "backups")
        kept = [open(os.path.join(backups, name)).read() for name in os.listdir(backups)]
        self.assertIn("my own save", kept)
        self.assertEqual(len(kept), len(set(kept)))   # and the same file is kept once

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


class TestLoggedInSteamAccount(unittest.TestCase):
    """With two Steam accounts that own the game, the logged-in one's saves are used, not the one played last."""

    def test_logged_in_account_wins(self):
        import os
        import tempfile
        import time
        from ..Saves import APP_ID, SAVE_NAME, find_save_folder
        with tempfile.TemporaryDirectory() as root:
            for account in ("111", "222"):
                remote = os.path.join(root, "userdata", account, APP_ID, "remote")
                os.makedirs(remote)
                open(os.path.join(remote, SAVE_NAME), "wb").write(b"x")
            old = time.time() - 3600
            os.utime(os.path.join(root, "userdata", "111", APP_ID, "remote", SAVE_NAME), (old, old))
            self.assertTrue(find_save_folder("", [root], active=None).endswith(os.path.join("222", APP_ID, "remote")))
            self.assertTrue(find_save_folder("", [root], active="111").endswith(os.path.join("111", APP_ID, "remote")))
            self.assertTrue(find_save_folder("", [root], active="999").endswith(os.path.join("222", APP_ID, "remote")))
