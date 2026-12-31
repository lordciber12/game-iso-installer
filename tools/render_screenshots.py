"""Render REAL screenshots of the GUI (needs tkinter, Pillow and a display such as Xvfb).

    xvfb-run -a -s "-screen 0 1100x800x24" python3 tools/render_screenshots.py docs/screenshots

The wizard is the real application. Inputs are synthetic: an empty placeholder .iso, a tiny fake
"game folder" and a temporary library with sample entries. The runner is a FakeRunner, so nothing is
mounted or installed. The progress bar on the install screenshot is posed at 62%.
"""
import hashlib
import json
import os
import shutil
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from PIL import ImageGrab  # noqa: E402

from game_iso_installer.gui.app import App  # noqa: E402
from game_iso_installer.redists import StaticRegistryReader  # noqa: E402
from game_iso_installer.runner import CommandResult, FakeRunner  # noqa: E402


def pump(app, seconds=0.0, until=None, timeout=15.0):
    end = time.time() + (timeout if until else seconds)
    while time.time() < end:
        app.update()
        if until and until():
            break
        time.sleep(0.01)
    app.update()


def grab(app, path):
    app.update_idletasks()
    x, y, w, h = app.winfo_rootx(), app.winfo_rooty(), app.winfo_width(), app.winfo_height()
    ImageGrab.grab(bbox=(x, y, x + w, y + h), xdisplay=os.environ.get("DISPLAY")).save(path)
    print("wrote", path)


def main(out):
    os.makedirs(out, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="gii-shots-")
    try:
        iso = os.path.join(tmp, "Neon Drift (placeholder).iso")
        open(iso, "wb").close()
        game = os.path.join(tmp, "Skyline Tactics")
        os.makedirs(game)
        open(os.path.join(game, "setup.exe"), "wb").write(b"MZ")
        lib = os.path.join(tmp, "library.json")
        games = [{"name": n, "iso_path": "D:\\ISOs\\%s.iso" % n.replace(" ", "_"), "install_dir": "D:\\Games\\" + n}
                 for n in ("Starfall Arena", "Iron Harbor", "Cobalt Rally")]
        json.dump({"version": 1, "games": games}, open(lib, "w"))
        runner = FakeRunner(default=CommandResult(0, "", ""))
        app = App(library_path=lib, registry=StaticRegistryReader(), runner=runner)
        app.geometry("+0+0")
        pump(app, .8)

        app.screens["iso"].choose(iso)
        app.screens["iso"].cards[0].select(False)
        pump(app, .6)
        grab(app, os.path.join(out, "1-choose-iso.png"))

        app.go_next()
        pump(app, .8)
        scr = app.screens["verify"]
        scr.entry.insert(0, hashlib.sha256(b"").hexdigest())   # SHA-256 of the empty placeholder file
        scr.start()
        pump(app, until=lambda: app.state.verify == "ok")
        pump(app, .4)
        grab(app, os.path.join(out, "2-verify.png"))

        app.go_next()
        pump(app, until=lambda: app.state.plan_ready)
        pump(app, 1.8)
        grab(app, os.path.join(out, "3-plan.png"))

        app.state.options.simulate = True
        app.go_next()
        pump(app, until=lambda: app.state.install in ("ok", "failed"))
        inst = app.screens["install"]
        inst.set_progress_preview(.62)
        pump(app, .5)
        grab(app, os.path.join(out, "4-install.png"))

        # real (not simulated) run against a fake runner for the Done screen
        app.restart()
        pump(app, .5)
        app.state.options.simulate = False
        app.state.options.install_runtimes = False
        app.screens["iso"].choose(game)
        app.go_next(); pump(app, .5)
        app.go_next(); pump(app, until=lambda: app.state.plan_ready); pump(app, .4)
        app.go_next()
        pump(app, until=lambda: app.state.install in ("ok", "failed"))
        pump(app, 2.8)
        grab(app, os.path.join(out, "5-done.png"))
        app.destroy()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "docs/screenshots")
