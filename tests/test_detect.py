from game_iso_installer.detect import detect_installers
from tests.helpers import TreeCase


class DetectTests(TreeCase):
    def names(self):
        return [c.relative for c in detect_installers(self.root)]

    def test_empty(self):
        self.assertEqual(detect_installers(self.root), [])

    def test_setup_exe(self):
        self.touch("Setup.exe")
        c = detect_installers(self.root)
        self.assertEqual(c[0].relative, "Setup.exe")
        self.assertEqual(c[0].kind, "setup")

    def test_install_exe_below_setup(self):
        self.touch("install.exe"); self.touch("setup.exe")
        self.assertEqual(self.names(), ["setup.exe", "install.exe"])

    def test_autorun_open_wins(self):
        self.touch("autorun.inf", "[autorun]\r\nopen=launcher\\Go.exe /x\r\n")
        self.touch("launcher/go.exe"); self.touch("setup.exe")
        c = detect_installers(self.root)
        self.assertEqual(c[0].kind, "autorun")
        self.assertEqual(c[0].relative, "launcher/go.exe")

    def test_autorun_quoted_with_spaces(self):
        self.touch("AUTORUN.INF", '[AutoRun]\nOPEN="My Setup.exe" -a\n')
        self.touch("my setup.exe")
        self.assertEqual(detect_installers(self.root)[0].relative, "my setup.exe")

    def test_autorun_missing_target_ignored(self):
        self.touch("autorun.inf", "[autorun]\nopen=ghost.exe\n")
        self.touch("setup.exe")
        self.assertEqual(self.names(), ["setup.exe"])

    def test_autorun_traversal_blocked(self):
        self.touch("autorun.inf", "[autorun]\nopen=..\\evil.exe\n")
        self.assertEqual(detect_installers(self.root), [])

    def test_setup_dir_exes(self):
        self.touch("Setup/launcher.exe")
        c = detect_installers(self.root)
        self.assertEqual(c[0].kind, "setup-dir")

    def test_msi(self):
        self.touch("game.msi")
        c = detect_installers(self.root)
        self.assertEqual((c[0].kind, c[0].relative), ("msi", "game.msi"))

    def test_installshield_layout(self):
        self.touch("setup.exe"); self.touch("data1.cab"); self.touch("setup.ini")
        self.assertEqual(detect_installers(self.root)[0].kind, "installshield")

    def test_inno_layout(self):
        self.touch("setup.exe"); self.touch("setup-1.bin")
        self.assertEqual(detect_installers(self.root)[0].kind, "inno")

    def test_gog_layout(self):
        self.touch("setup_cool_game_1.0.exe"); self.touch("goggame-1234.info")
        c = detect_installers(self.root)
        self.assertEqual((c[0].kind, c[0].relative), ("gog", "setup_cool_game_1.0.exe"))

    def test_redist_folders_and_uninstallers_skipped(self):
        self.touch("_CommonRedist/vcredist/setup.exe")
        self.touch("DirectX/DXSETUP.exe")
        self.touch("unins000.exe")
        self.touch("Support/install.exe")
        self.assertEqual(detect_installers(self.root), [])

    def test_case_insensitive(self):
        self.touch("SETUP.EXE")
        self.assertEqual(len(detect_installers(self.root)), 1)

    def test_depth_penalty_and_limit(self):
        self.touch("setup.exe"); self.touch("a/setup.exe"); self.touch("a/b/c/d/setup.exe")
        self.assertEqual(self.names(), ["setup.exe", "a/setup.exe"])

    def test_deterministic_order(self):
        self.touch("b.msi"); self.touch("a.msi")
        self.assertEqual(self.names(), ["a.msi", "b.msi"])
