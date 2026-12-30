import hashlib
import json
import os
import unittest

from game_iso_installer import checksum, disks, library, shortcuts
from game_iso_installer.runner import CommandResult, FakeRunner
from tests.helpers import TreeCase

GB = 1024 ** 3


def usage(table):
    def f(path):
        letter = path[0].upper()
        if letter not in table:
            raise OSError("not ready")
        free = table[letter]
        return (500 * GB, 500 * GB - free, free)
    return f


class DiskTests(unittest.TestCase):
    def test_most_free_space(self):
        best = disks.choose_install_drive(["C", "D", "E"], usage({"C": 10 * GB, "D": 300 * GB, "E": 50 * GB}))
        self.assertEqual((best.letter, best.free), ("D", 300 * GB))

    def test_excludes_mounted_iso_drive(self):
        best = disks.choose_install_drive(["C", "E"], usage({"C": 10 * GB, "E": 900 * GB}), exclude=["E:"])
        self.assertEqual(best.letter, "C")

    def test_unreadable_skipped_and_none(self):
        self.assertEqual(disks.choose_install_drive(["C", "D"], usage({"C": GB}), min_free=0).letter, "C")
        self.assertIsNone(disks.choose_install_drive(["D"], usage({})))

    def test_min_free(self):
        self.assertIsNone(disks.choose_install_drive(["C"], usage({"C": GB}), min_free=5 * GB))

    def test_tie_break_by_letter_and_lowercase(self):
        self.assertEqual(disks.choose_install_drive(["d", "c"], usage({"C": GB, "D": GB})).letter, "C")

    def test_default_dir_sanitised(self):
        d = disks.DriveInfo("D", GB, GB)
        self.assertEqual(disks.default_install_dir(d, 'My: Game?'), "D:\\Games\\My_ Game_")


class ShortcutTests(TreeCase):
    def test_script_quotes_everything(self):
        s = shortcuts.build_shortcut_script("D:\\G ames\\a'b.exe", 'Name"; calc; "')
        self.assertIn("'D:\\G ames\\a''b.exe'", s)
        self.assertIn("WScript.Shell", s)
        self.assertNotIn('Name"; calc; "', s.replace("_", ""))  # name only used sanitised in file name

    def test_create_runs_changing_call(self):
        f = FakeRunner()
        shortcuts.create_shortcut(f, "D:\\g\\game.exe", "Game")
        self.assertTrue(f.calls[0].changes_system)

    def test_create_failure(self):
        with self.assertRaises(shortcuts.ShortcutError):
            shortcuts.create_shortcut(FakeRunner(default=CommandResult(1, "", "x")), "a.exe", "G")

    def test_find_game_exe_largest_non_uninstaller(self):
        self.touch("unins000.exe", b"x" * 500)
        self.touch("launcher.exe", b"x" * 10)
        self.touch("bin/game.exe", b"x" * 100)
        self.assertEqual(os.path.basename(shortcuts.find_game_exe(self.root)), "game.exe")

    def test_find_game_exe_none(self):
        self.assertIsNone(shortcuts.find_game_exe(os.path.join(self.root, "missing")))


class LibraryTests(TreeCase):
    def lib(self):
        return library.Library(os.path.join(self.root, "sub", "library.json"))

    def test_roundtrip(self):
        a = self.lib()
        a.add("Game One ñ", "C:\\iso\\one.iso", "D:\\Games\\One")
        a.save()
        b = self.lib().load()
        self.assertEqual(b.games[0]["name"], "Game One ñ")
        self.assertIsNone(b.recovered_from)

    def test_upsert_by_iso(self):
        a = self.lib()
        a.add("A", "x.iso", "d1"); a.add("A2", "x.iso", "d2")
        self.assertEqual(len(a.games), 1)
        self.assertEqual(a.games[0]["install_dir"], "d2")

    def test_missing_file_is_empty(self):
        self.assertEqual(self.lib().load().games, [])

    def test_corrupt_without_backup(self):
        a = self.lib(); a.add("A", "x.iso"); a.save()
        with open(a.path, "w") as f:
            f.write("{not json")
        b = self.lib().load()
        self.assertEqual(b.games, [])
        self.assertEqual(b.recovered_from, "empty")
        self.assertTrue(any(".corrupt-" in n for n in os.listdir(os.path.dirname(a.path))))

    def test_corrupt_recovers_from_backup(self):
        a = self.lib(); a.add("A", "x.iso"); a.save()
        a.add("B", "y.iso"); a.save()  # backup now holds the library with A only
        with open(a.path, "w") as f:
            f.write("garbage")
        b = self.lib().load()
        self.assertEqual(b.recovered_from, "backup")
        self.assertEqual([g["name"] for g in b.games], ["A"])

    def test_wrong_structure_treated_as_corrupt(self):
        a = self.lib(); a.save()
        with open(a.path, "w") as f:
            json.dump([1, 2], f)
        self.assertEqual(self.lib().load().recovered_from, "empty")

    def test_invalid_entries_dropped(self):
        a = self.lib(); a.save()
        with open(a.path, "w") as f:
            json.dump({"games": [{"name": "ok"}, {"nope": 1}, "x"]}, f)
        self.assertEqual([g["name"] for g in self.lib().load().games], ["ok"])

    def test_remove_and_find(self):
        a = self.lib(); a.add("Zed", "z.iso")
        self.assertIsNotNone(a.find("zed"))
        self.assertTrue(a.remove("ZED"))
        self.assertFalse(a.remove("zed"))

    def test_default_path_uses_localappdata(self):
        old = os.environ.get("LOCALAPPDATA")
        os.environ["LOCALAPPDATA"] = self.root
        try:
            self.assertEqual(library.default_library_path(), os.path.join(self.root, "GameIsoInstaller", "library.json"))
        finally:
            if old is None:
                del os.environ["LOCALAPPDATA"]
            else:
                os.environ["LOCALAPPDATA"] = old


class ChecksumTests(TreeCase):
    def setUp(self):
        super().setUp()
        self.p = self.touch("f.bin", b"hello world")
        self.s = hashlib.sha256(b"hello world").hexdigest()
        self.m = hashlib.md5(b"hello world").hexdigest()

    def test_sha256_match(self):
        r = checksum.verify_file(self.p, self.s)
        self.assertTrue(r.match)
        self.assertEqual(r.algorithm, "sha256")

    def test_md5_match(self):
        self.assertEqual(checksum.verify_file(self.p, self.m).algorithm, "md5")

    def test_uppercase_and_whitespace(self):
        self.assertTrue(checksum.verify_file(self.p, "  " + self.s.upper() + "\n").match)

    def test_mismatch(self):
        self.assertFalse(checksum.verify_file(self.p, "0" * 64).match)

    def test_bad_digest(self):
        for bad in ("xyz", "", "abcd"):
            with self.assertRaises(checksum.ChecksumError):
                checksum.verify_file(self.p, bad)

    def test_forced_algorithm_length_mismatch(self):
        with self.assertRaises(checksum.ChecksumError):
            checksum.verify_file(self.p, self.m, "sha256")

    def test_missing_file(self):
        with self.assertRaises(OSError):
            checksum.hash_file(os.path.join(self.root, "nope"))
