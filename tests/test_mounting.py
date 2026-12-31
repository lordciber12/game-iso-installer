import unittest

from game_iso_installer import mounting as m
from game_iso_installer.runner import CommandResult, FakeRunner


class MountTests(unittest.TestCase):
    def test_mount_returns_letter(self):
        f = FakeRunner(responses={"Mount-DiskImage": CommandResult(0, "e\r\n")})
        self.assertEqual(m.mount_iso(f, r"C:\Games\My Game.iso"), "E")
        call = f.calls[0]
        self.assertTrue(call.changes_system)
        self.assertIn("'C:\\Games\\My Game.iso'", call.payload)

    def test_mount_path_injection_quoted(self):
        f = FakeRunner(responses={"Mount-DiskImage": CommandResult(0, "F\n")})
        m.mount_iso(f, "a'; calc; '.iso")
        self.assertIn("'a''; calc; ''.iso'", f.calls[0].payload)

    def test_mount_rejects_non_iso(self):
        with self.assertRaises(m.MountError):
            m.mount_iso(FakeRunner(), "evil.exe")

    def test_mount_failure(self):
        f = FakeRunner(default=CommandResult(1, "", "access denied"))
        with self.assertRaises(m.MountError):
            m.mount_iso(f, "a.iso")

    def test_mount_no_letter(self):
        f = FakeRunner(default=CommandResult(0, "\n"))
        with self.assertRaises(m.MountError):
            m.mount_iso(f, "a.iso")

    def test_dismount(self):
        f = FakeRunner()
        m.dismount_iso(f, "a.iso")
        self.assertIn("Dismount-DiskImage -ImagePath 'a.iso'", f.calls[0].payload)

    def test_dismount_failure(self):
        with self.assertRaises(m.MountError):
            m.dismount_iso(FakeRunner(default=CommandResult(1, "", "x")), "a.iso")
