import io
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout

from game_iso_installer import cli
from game_iso_installer.redists import StaticRegistryReader
from game_iso_installer.runner import FakeRunner
from tests.helpers import TreeCase


def run(argv, runner=None):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = cli.main(argv, runner=runner or FakeRunner(), registry=StaticRegistryReader())
    return code, out.getvalue(), err.getvalue()


class CliTests(TreeCase):
    def test_scan_folder(self):
        self.touch("setup.exe"); self.touch("Redist/vcredist_x86.exe")
        code, out, _ = run(["scan", self.root])
        self.assertEqual(code, 0)
        self.assertIn("setup.exe", out)
        self.assertIn("redist: vc", out)

    def test_scan_empty(self):
        self.assertIn("No installer found", run(["scan", self.root])[1])

    def test_plan_folder_changes_nothing(self):
        self.touch("setup.exe")
        f = FakeRunner()
        code, out, _ = run(["plan", self.root], f)
        self.assertEqual(code, 0)
        self.assertEqual(f.calls, [])
        self.assertIn("Plan for", out)

    def test_install_simulate_iso_no_calls(self):
        f = FakeRunner()
        code, out, _ = run(["install", "C:\\x\\g.iso", "--simulate"], f)
        self.assertEqual(code, 0)
        self.assertEqual(f.calls, [])
        self.assertIn("Simulation only", out)

    def test_scan_simulate_iso_no_calls(self):
        f = FakeRunner()
        self.assertEqual(run(["scan", "g.iso", "--simulate"], f)[0], 0)
        self.assertEqual(f.calls, [])

    def test_verify_ok_and_mismatch(self):
        p = self.touch("a.bin", b"abc")
        import hashlib
        good = hashlib.sha256(b"abc").hexdigest()
        self.assertEqual(run(["verify", p, good])[0], 0)
        self.assertEqual(run(["verify", p, "0" * 64])[0], 1)
        self.assertEqual(run(["verify", p, "nothex"])[0], 2)

    def test_library_list_remove(self):
        lf = os.path.join(self.root, "lib.json")
        self.assertIn("empty", run(["library", "--library-file", lf])[1])
        from game_iso_installer.library import Library
        l = Library(lf); l.add("G", "g.iso", "D:\\G"); l.save()
        self.assertIn("G | D:\\G", run(["library", "list", "--library-file", lf])[1])
        self.assertEqual(run(["library", "remove", "G", "--library-file", lf])[0], 0)
        self.assertEqual(run(["library", "remove", "G", "--library-file", lf])[0], 1)

    def test_install_bad_source(self):
        self.assertEqual(run(["install", os.path.join(self.root, "missing"), "--yes"])[0], 2)

    def test_requires_command(self):
        with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
            cli.main([])
