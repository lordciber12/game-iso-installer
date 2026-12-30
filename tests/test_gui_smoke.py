"""Real-window smoke test. Skipped automatically when tkinter or a display is unavailable."""
import os
import tempfile
import time
import unittest

try:
    import tkinter
    HAVE_TK = True
except ImportError:
    HAVE_TK = False

HAVE_DISPLAY = bool(os.environ.get("DISPLAY")) or os.name == "nt"


@unittest.skipUnless(HAVE_TK and HAVE_DISPLAY, "needs tkinter and a display (e.g. xvfb-run)")
class WindowSmoke(unittest.TestCase):
    def test_wizard_walks_to_done_in_simulate_mode(self):
        from game_iso_installer.gui.app import App
        from game_iso_installer.redists import StaticRegistryReader
        from game_iso_installer.runner import FakeRunner
        tmp = tempfile.mkdtemp()
        iso = os.path.join(tmp, "Demo.iso")
        open(iso, "wb").close()
        runner = FakeRunner()
        app = App(library_path=os.path.join(tmp, "lib.json"), registry=StaticRegistryReader(), runner=runner)
        try:
            def wait(cond):
                end = time.time() + 15
                while time.time() < end and not cond():
                    app.update()
                    time.sleep(0.01)
                self.assertTrue(cond())
            app.screens["iso"].choose(iso)
            app.go_next()
            app.go_next()
            wait(lambda: app.state.plan_ready)
            app.state.options.simulate = True
            app.go_next()
            wait(lambda: app.state.install == "ok")
            self.assertEqual(runner.changing_calls, [])     # simulate never changes the system
            wait(lambda: app.state.key == "done")
        finally:
            app.destroy()


if __name__ == "__main__":
    unittest.main()
