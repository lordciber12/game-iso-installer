"""The wizard window. All logic comes from plan/runner/checksum/library; this file only draws and wires."""
from __future__ import annotations

import os
import queue
import shutil
import subprocess
import threading
import tkinter as tk
from tkinter import filedialog, messagebox
from typing import Callable, List, Optional

from .. import __version__
from ..checksum import ChecksumError, verify_file
from ..library import Library
from ..mounting import MountError, dismount_iso
from ..plan import is_iso, run_install
from ..redists import RegistryReader, StaticRegistryReader, WindowsRegistryReader
from ..runner import CommandRunner, ReadOnlyRunner, WindowsPowerShellRunner
from ..shortcuts import find_game_exe
from . import icons, theme as T
from .anim import Tween, ease_out_back, ease_out_cubic
from .layout import fit_text, grid_columns, grid_position
from .viewmodel import (INSTALL_FAILED, INSTALL_OK, INSTALL_RUNNING, STEPS, VERIFY_BAD, VERIFY_IDLE, VERIFY_OK,
                        VERIFY_RUNNING, ProgressTracker, WizardState, apply_options, make_plan_view)
from .widgets import BadgeFlow, Button, Card, DiskBar, GradientProgress, StepIndicator, Toggle, font

W, BODY_H = 900, 430
MONO = "Consolas" if os.name == "nt" else "DejaVu Sans Mono"


def open_path(path: str) -> None:
    if os.name == "nt":
        os.startfile(path)  # type: ignore[attr-defined]
    elif shutil.which("xdg-open"):
        subprocess.Popen(["xdg-open", path])


class App(tk.Tk):
    def __init__(self, library_path: Optional[str] = None, registry: Optional[RegistryReader] = None,
                 runner: Optional[CommandRunner] = None):
        super().__init__()
        self.title("Game ISO Installer")
        self.configure(bg=T.BG)
        self.geometry("980x720")
        self.minsize(980, 720)
        self.library_path = library_path
        self.registry = registry or (WindowsRegistryReader() if os.name == "nt" else StaticRegistryReader())
        self.runner = runner
        self.state = WizardState()
        self.plan_view = None
        self.results: list = []
        self._q: "queue.Queue[Callable[[], None]]" = queue.Queue()
        self._build_chrome()
        self.screens = {"iso": IsoScreen(self), "verify": VerifyScreen(self), "plan": PlanScreen(self),
                        "install": InstallScreen(self), "done": DoneScreen(self)}
        self._current = None
        self.after(30, self._pump)
        self.show_step(0, animate=False)

    # --- threading helpers: workers call post(); the Tk thread runs it
    def post(self, fn: Callable[[], None]) -> None:
        self._q.put(fn)

    def _pump(self) -> None:
        try:
            while True:
                self._q.get_nowait()()
        except queue.Empty:
            pass
        self.after(40, self._pump)

    # --- chrome
    def _build_chrome(self) -> None:
        pad = tk.Frame(self, bg=T.BG)
        pad.pack(fill="both", expand=True, padx=40, pady=(14, 0))
        head = tk.Canvas(pad, width=W, height=60, bg=T.BG, highlightthickness=0)
        head.pack()
        icons.draw(head, "disc", 30, 30, 40, T.ACCENT, "logo", T.BG)
        icons.draw(head, "play", 33, 30, 14, T.ACCENT2, "logo")
        head.create_text(62, 22, anchor="w", text="Game ISO Installer", fill=T.TEXT, font=font(17, True))
        head.create_text(62, 43, anchor="w", text="mount · detect · install · done", fill=T.MUTED, font=font(9))
        head.create_text(W, 22, anchor="e", text="v" + __version__, fill=T.MUTED, font=font(9))
        head.create_text(W, 43, anchor="e", text="by ElementX", fill=T.ACCENT, font=font(9, True))
        self.stepper = StepIndicator(pad, [s.short for s in STEPS], W, 66)
        self.stepper.pack(pady=(4, 6))
        self.body = tk.Frame(pad, bg=T.BG, width=W, height=BODY_H)
        self.body.pack_propagate(False)
        self.body.pack()
        nav = tk.Frame(pad, bg=T.BG, width=W, height=56)
        nav.pack_propagate(False)
        nav.pack(pady=(8, 0))
        self.back_btn = Button(nav, "Back", self.go_back, "ghost", 110, 40)
        self.back_btn.pack(side="left")
        self.next_btn = Button(nav, "Next", self.go_next, "primary", 150, 40)
        self.next_btn.pack(side="right")
        self.status = tk.Label(nav, text="", bg=T.BG, fg=T.MUTED, font=font(9))
        self.status.pack(side="left", padx=20)
        foot = tk.Canvas(self, width=980, height=34, bg=T.BG, highlightthickness=0)
        foot.pack(side="bottom")
        foot.create_line(40, 2, 940, 2, fill=T.BORDER)
        icons.draw(foot, "shield", 200, 18, 14, T.OK, "f", T.BG)
        foot.create_text(490, 18, text=T.FOOTER_TEXT, fill=T.MUTED, font=font(9))

    # --- navigation
    def refresh_nav(self) -> None:
        s = self.state
        self.back_btn.set_enabled(s.can_back())
        self.next_btn.set_enabled(s.can_next())
        self.next_btn.set_text(s.next_label() or "Next")
        if s.key == "done":
            self.back_btn.pack_forget()
            self.next_btn.pack_forget()
        elif not self.back_btn.winfo_ismapped():
            self.back_btn.pack(side="left")
            self.next_btn.pack(side="right")

    def show_step(self, i: int, animate: bool = True) -> None:
        self.state.index = i
        if animate:
            self.stepper.set_current(i)
        else:
            self.stepper.current = i
            self.stepper._at(i)
        if self._current is not None:
            self._current.frame.place_forget()
        scr = self.screens[STEPS[i].key]
        self._current = scr
        scr.on_show()
        if animate:
            Tween(self, .35, lambda t: scr.frame.place(x=int(50 * (1 - t)), y=0), easing=ease_out_cubic)
        else:
            scr.frame.place(x=0, y=0)
        self.refresh_nav()
        if STEPS[i].key == "install" and self.state.install == "idle":
            self.after(350, self.screens["install"].start)

    def go_next(self) -> None:
        if self.state.can_next():
            self.state.next()
            self.show_step(self.state.index)

    def go_back(self) -> None:
        if self.state.can_back():
            self.state.back()
            self.show_step(self.state.index)

    def restart(self) -> None:
        self.state.restart()
        self.plan_view = None
        self.screens["iso"].refresh_library()
        self.show_step(0)


class Screen:
    def __init__(self, app: App):
        self.app = app
        self.frame = tk.Frame(app.body, bg=T.BG, width=W, height=BODY_H)
        self.frame.pack_propagate(False)
        self.build()

    def build(self) -> None: ...
    def on_show(self) -> None: ...


class IsoScreen(Screen):
    CARD_W, CARD_H, GAP = 288, 78, 18

    def build(self):
        self.hero = Card(self.frame, W, 150)
        self.hero.pack()
        icons.draw(self.hero, "disc", 70, 75, 66, T.ACCENT, "h")
        icons.draw(self.hero, "play", 74, 75, 22, T.ACCENT2, "h")
        self.hero.create_text(130, 38, anchor="w", text="Pick the game ISO you own", fill=T.TEXT, font=font(15, True))
        self.path_id = self.hero.create_text(130, 66, anchor="w", text="No file selected yet", fill=T.MUTED, font=font(10))
        self.hero.embed(Button(self.hero, "Browse ISO…", self.browse, "primary", 150, 38, T.CARD), 130, 92)
        self.hero.embed(Button(self.hero, "Folder instead…", self.browse_dir, "ghost", 160, 38, T.CARD), 296, 92)
        tk.Label(self.frame, text="Your library", bg=T.BG, fg=T.TEXT, font=font(11, True)).pack(anchor="w", pady=(16, 6))
        self.lib = tk.Frame(self.frame, bg=T.BG, width=W, height=190)
        self.lib.pack_propagate(False)
        self.lib.pack(anchor="w")
        self.cards: List[Card] = []
        self.refresh_library()

    def refresh_library(self):
        for c in self.lib.winfo_children():
            c.destroy()
        self.cards = []
        games = []
        try:
            games = list(Library(self.app.library_path).load().games)[:9]
        except OSError:
            pass
        if not games:
            c = Card(self.lib, W, 84, hoverable=False)
            c.place(x=0, y=0)
            icons.draw(c, "sparkle", 40, 42, 26, T.MUTED, "e")
            c.create_text(70, 32, anchor="w", text="Nothing here yet", fill=T.TEXT, font=font(10, True))
            c.create_text(70, 54, anchor="w", text="Games you install are remembered here for one-click re-installs.",
                          fill=T.MUTED, font=font(9))
            return
        cols = grid_columns(W, self.CARD_W, self.GAP)
        for i, g in enumerate(games):
            src = g.get("iso_path") or g.get("install_dir") or ""
            c = Card(self.lib, self.CARD_W, self.CARD_H, command=(lambda s=src: self.choose(s)) if src else None)
            x, y = grid_position(i, cols, self.CARD_W, self.CARD_H, self.GAP - 4)
            c.place(x=x, y=y)
            icons.draw(c, "disc", 38, 39, 36, T.ACCENT2 if i % 2 else T.ACCENT, "g")
            c.create_text(70, 29, anchor="w", text=fit_text(g["name"], 24), fill=T.TEXT, font=font(10, True))
            c.create_text(70, 52, anchor="w", text=fit_text(os.path.basename(src) or "no ISO path", 30), fill=T.MUTED, font=font(9))
            c.source = src
            self.cards.append(c)

    def browse(self):
        p = filedialog.askopenfilename(title="Choose a game ISO", filetypes=[("Disc images", "*.iso"), ("All files", "*.*")])
        if p:
            self.choose(p)

    def browse_dir(self):
        p = filedialog.askdirectory(title="Choose a folder with the installer (mounted ISO or extracted game)")
        if p:
            self.choose(p)

    def choose(self, path: str):
        self.app.state.set_source(path)
        self.app.plan_view = None
        self.on_show()
        self.app.refresh_nav()

    def on_show(self):
        src = self.app.state.source
        self.hero.itemconfigure(self.path_id, text=fit_text(src, 78) if src else "No file selected yet",
                                fill=T.ACCENT2 if src else T.MUTED)
        for c in self.cards:
            c.select(bool(src) and getattr(c, "source", None) == src)


class VerifyScreen(Screen):
    def build(self):
        self.card = Card(self.frame, W, 250)
        self.card.pack()
        c = self.card
        c.title("Verify the download (optional)", 24, 30, "shield")
        c.create_text(24, 62, anchor="w", fill=T.MUTED, font=font(10),
                      text="Paste the SHA-256 (or MD5) your publisher lists. It must match your ISO exactly.")
        self.entry = tk.Entry(c, width=70, bg="#0f1115", fg=T.TEXT, insertbackground=T.ACCENT2, relief="flat",
                              font=(MONO, 11), highlightthickness=1, highlightbackground=T.BORDER, highlightcolor=T.ACCENT)
        c.embed(self.entry, 24, 90)
        self.verify_btn = Button(c, "Verify", self.start, "primary", 120, 38, T.CARD)
        c.embed(self.verify_btn, 24, 140)
        self.msg = c.create_text(24, 159, anchor="w", text="", fill=T.MUTED, font=font(10, True))
        c.create_text(24, 222, anchor="w", fill=T.MUTED, font=font(9),
                      text="Skipping is fine: use Skip to continue without checking.")

    def on_show(self):
        s = self.app.state
        ok = is_iso(s.source)
        self.verify_btn.set_enabled(ok)
        if not ok:
            self.set_status("warning", T.WARN, "Checksums apply to .iso files; this source is a folder.")
        elif s.verify == VERIFY_IDLE:
            self.set_status(None, T.MUTED, "")

    def set_status(self, icon, color, text):
        self.card.delete("st")
        if icon:
            icons.draw(self.card, icon, 152, 159, 22, color, "st")
        self.card.itemconfigure(self.msg, text=text, fill=color)
        self.card.coords(self.msg, 172 if icon else 24, 159)

    def start(self):
        s, a = self.app.state, self.app
        exp = self.entry.get().strip()
        if s.verify == VERIFY_RUNNING:
            return
        if not exp:
            self.set_status("warning", T.WARN, "Paste a checksum first.")
            return
        s.verify = VERIFY_RUNNING
        self.set_status("sparkle", T.ACCENT2, "Reading the ISO… this can take a minute for big images.")
        a.refresh_nav()
        src = s.source

        def work():
            try:
                r = verify_file(src, exp)
                text = ("%s matches." % r.algorithm.upper()) if r.match else \
                    "%s does NOT match (got %s…)." % (r.algorithm.upper(), r.actual[:16])
                a.post(lambda: self.done(r.match, text))
            except (ChecksumError, OSError) as exc:
                a.post(lambda: self.done(None, str(exc)))
        threading.Thread(target=work, daemon=True).start()

    def done(self, match, text):
        self.app.state.verify = VERIFY_OK if match else VERIFY_BAD if match is False else VERIFY_IDLE
        self.set_status("check" if match else "cross" if match is False else "warning",
                        T.OK if match else T.ERR if match is False else T.WARN, text)
        self.app.refresh_nav()


class PlanScreen(Screen):
    def build(self):
        self.left = tk.Frame(self.frame, bg=T.BG, width=440, height=BODY_H)
        self.right = tk.Frame(self.frame, bg=T.BG, width=440, height=BODY_H)
        self.left.place(x=0, y=0)
        self.right.place(x=460, y=0)
        self.msg = tk.Label(self.frame, text="Analysing…", bg=T.BG, fg=T.MUTED, font=font(11))
        self._gen = 0

    def on_show(self):
        a = self.app
        a.state.plan_ready = False
        for f in (self.left, self.right):
            for w in f.winfo_children():
                w.destroy()
        self.msg.configure(text="Analysing…", fg=T.MUTED)
        self.msg.place(x=380, y=200)
        a.refresh_nav()
        self._gen += 1
        gen, src, opts = self._gen, a.state.source, a.state.options

        def work():
            try:
                pv = make_plan_view(src, registry=a.registry, options=opts)
                a.post(lambda: self.render(pv, gen))
            except Exception as exc:  # shown to the user, never swallowed silently
                a.post(lambda: self.msg.configure(text="Could not build the plan: %s" % exc, fg=T.ERR))
        threading.Thread(target=work, daemon=True).start()

    def render(self, pv, gen):
        if gen != self._gen:
            return
        a = self.app
        a.plan_view = pv
        self.msg.place_forget()
        c = Card(self.left, 440, 124)
        c.place(x=0, y=0)
        c.title("Installer", 20, 22, "disc")
        c.create_text(20, 52, anchor="w", text=fit_text(pv.name, 34), fill=T.TEXT, font=font(14, True))
        c.create_text(20, 76, anchor="w", text=fit_text(pv.installer_text, 62), fill=T.MUTED, font=font(9))
        c.create_text(20, 98, anchor="w", text="Install to  " + fit_text(pv.install_dir, 52), fill=T.ACCENT2, font=font(9))
        d = Card(self.left, 440, 292)
        d.place(x=0, y=138)
        d.title("Disk space", 20, 22, "drive")
        if not pv.disks:
            d.create_text(20, 60, anchor="w", text="No drive information available.", fill=T.MUTED, font=font(10))
        for i, row in enumerate(pv.disks[:4]):
            d.embed(DiskBar(d, row.label, row.free, row.total, row.recommended, 400, 58), 20, 52 + i * 66)
        r = Card(self.right, 440, 212)
        r.place(x=0, y=0)
        r.title("Missing runtimes", 20, 22, "download")
        if pv.badges:
            r.embed(BadgeFlow(r, pv.badges[:10], 400), 20, 52)
        else:
            icons.draw(r, "check", 34, 80, 26, T.OK, "n")
            r.create_text(56, 80, anchor="w", fill=T.OK, font=font(10, True),
                          text="Nothing to add" if a.state.options.install_runtimes else "Runtimes switched off")
        foot = "%d more optional runtime(s) not needed by default" % pv.optional_hidden if pv.optional_hidden else ""
        if pv.warnings:
            foot = pv.warnings[0]
        r.create_text(20, 194, anchor="w", text=fit_text(foot, 70), fill=T.WARN if pv.warnings else T.MUTED, font=font(8))
        o = Card(self.right, 440, 204)
        o.place(x=0, y=226)
        o.title("Options", 20, 22, "sparkle")
        opts = a.state.options

        def setter(name, rebuild=False):
            def f(v):
                setattr(opts, name, v)
                a.refresh_nav()
                if rebuild:
                    self.on_show()
            return f
        rows = (("Desktop shortcut", "desktop_shortcut", "", False),
                ("Remember in my library", "remember", "", False),
                ("Install missing runtimes", "install_runtimes", "", True),
                ("Simulate (change nothing)", "simulate", "Dry run: prints the plan, mounts and installs nothing", False))
        for i, (label, attr, hint, rebuild) in enumerate(rows):
            o.embed(Toggle(o, label, getattr(opts, attr), setter(attr, rebuild), 400, T.CARD, hint), 20, 44 + i * 34 + (4 if i == 3 else 0))
        a.state.plan_ready = True
        a.status.configure(text="%d step(s) change the system" % pv.changing)
        a.refresh_nav()


class InstallScreen(Screen):
    def build(self):
        self.card = Card(self.frame, W, BODY_H)
        self.card.pack()
        c = self.card
        c.title("Installing", 24, 28, "download")
        self.pct = c.create_text(W - 24, 28, anchor="e", text="0%", fill=T.ACCENT2, font=font(16, True))
        self.bar = GradientProgress(c, W - 48, 18, T.CARD)
        c.embed(self.bar, 24, 54)
        self.now = c.create_text(24, 94, anchor="w", text="", fill=T.MUTED, font=font(9))
        self.logw = tk.Text(c, width=104, height=17, bg="#0f1115", fg="#c9cfdb", relief="flat", wrap="word", bd=0,
                            font=(MONO, 9), padx=10, pady=8, highlightthickness=1, highlightbackground=T.BORDER,
                            state="disabled")
        self.logw.tag_configure("ok", foreground=T.OK)
        self.logw.tag_configure("bad", foreground=T.ERR)
        self.logw.tag_configure("skip", foreground=T.WARN)
        c.embed(self.logw, 24, 112)
        self.tracker = ProgressTracker()

    def log(self, line: str):
        tag = "ok" if "[ok]" in line else "bad" if ("[failed]" in line or line.startswith("error")) else \
            "skip" if "[skipped]" in line else ""
        self.logw.configure(state="normal")
        self.logw.insert("end", line + "\n", tag)
        self.logw.see("end")
        self.logw.configure(state="disabled")
        self.tracker.feed(line)
        if line.strip():
            self.card.itemconfigure(self.now, text=fit_text(line.strip(), 120))
        self.bar.set_target(self.tracker.target())

    def update_pct(self):
        self.card.itemconfigure(self.pct, text="%d%%" % round(self.bar.value * 100))

    def set_progress_preview(self, value: float):
        """Used by the screenshot tool to pose the bar mid-way."""
        self.bar.set_active(True)
        self.bar.set_value(value, animate=False)
        self.update_pct()

    def start(self):
        a, st = self.app, self.app.state
        if st.install == INSTALL_RUNNING:
            return
        st.install = INSTALL_RUNNING
        a.refresh_nav()
        self.logw.configure(state="normal")
        self.logw.delete("1.0", "end")
        self.logw.configure(state="disabled")
        opts = st.options
        self.tracker = ProgressTracker(len(a.plan_view.plan.changing_steps()) if a.plan_view else 8)
        self.bar.set_value(0, animate=False)
        self.bar.set_active(True)
        self.card.itemconfigure(self.pct, fill=T.ACCENT2)
        self.app.after(100, self._tick)
        runner = a.runner or WindowsPowerShellRunner()
        if opts.simulate:
            runner = ReadOnlyRunner(runner)
        lib = Library(a.library_path) if opts.remember else None

        def out(text):
            for ln in str(text).splitlines():
                a.post(lambda ln=ln: self.log(ln))

        def confirm_download(entry, details):
            ev, box = threading.Event(), []

            def ask():
                box.append(messagebox.askyesno("Unpinned download", "%s\n\n%s\n\nURL: %s\n\nInstall this file?" %
                                               (entry.name, details, entry.url), parent=a))
                ev.set()
            a.post(ask)
            ev.wait()
            return bool(box and box[0])

        def work():
            try:
                _plan, results = run_install(st.source, runner, simulate=opts.simulate,
                                             confirm_plan=lambda p: (apply_options(p, opts), True)[1],
                                             confirm_download=confirm_download, library=lib, out=out,
                                             registry=a.registry, include_redists=opts.install_runtimes)
                a.post(lambda: self.finished(results, None))
            except Exception as exc:
                a.post(lambda: self.finished([], exc))
        threading.Thread(target=work, daemon=True).start()

    def _tick(self):
        self.update_pct()
        if self.app.state.install == INSTALL_RUNNING:
            self.app.after(100, self._tick)

    def finished(self, results, exc):
        a, st = self.app, self.app.state
        a.results = results
        failed = exc is not None or any(r.status == "failed" for r in results)
        if exc is not None:
            self.log("error: %s" % exc)
        st.install = INSTALL_FAILED if failed else INSTALL_OK
        self.tracker.finish()
        if not failed:
            self.bar.set_target(1.0)
        self.bar.set_active(False)
        self.card.itemconfigure(self.pct, fill=T.ERR if failed else T.OK)
        self.app.after(900, self.update_pct)
        a.refresh_nav()
        if failed:
            a.status.configure(text="Something failed - see the log. Use Back to review the plan.")
        else:
            self.app.after(1300, a.go_next)


class DoneScreen(Screen):
    def build(self):
        self.card = Card(self.frame, W, 330)
        self.card.pack(pady=(10, 0))
        self.btns: list = []
        self.note = self.card.create_text(W / 2, 306, text="", fill=T.MUTED, font=font(9))

    def on_show(self):
        a, c = self.app, self.card
        c.delete("dyn")
        c.delete("pop")
        for b in self.btns:
            b.destroy()
        self.btns = []
        c.itemconfigure(self.note, text="")
        sim = a.state.options.simulate
        failed = a.state.install == INSTALL_FAILED
        counts = {k: sum(1 for r in a.results if r.status == k) for k in ("ok", "failed", "skipped")}
        col = T.WARN if sim else T.ERR if failed else T.OK
        c.create_oval(W / 2 - 44, 38, W / 2 + 44, 126, outline=col, width=3, tags="dyn")
        Tween(a, .7, lambda t: self._pop(t, col, sim), easing=ease_out_back)
        c.create_text(W / 2, 160, fill=T.TEXT, font=font(17, True), tags="dyn",
                      text="Simulation finished - nothing was changed" if sim else "Your game is installed")
        c.create_text(W / 2, 192, fill=T.MUTED, font=font(10), tags="dyn",
                      text="This was a dry run. Untick Simulate on the plan screen to install for real." if sim else
                      "%d step(s) ok · %d skipped · %d failed" % (counts["ok"], counts["skipped"], counts["failed"]))
        pv = a.plan_view
        install_dir = pv.plan.install_dir if pv else None
        iso = a.state.source if is_iso(a.state.source) else None
        specs = [("Open folder", lambda: self.open_folder(install_dir), "ghost", not sim and bool(install_dir)),
                 ("Launch game", lambda: self.launch(install_dir), "primary", not sim and bool(install_dir)),
                 ("Unmount ISO", lambda: self.unmount(iso), "ghost", not sim and bool(iso)),
                 ("Install another", a.restart, "ghost", True)]
        x0 = (W - (4 * 190 + 3 * 14)) / 2
        for i, (t, fn, kind, en) in enumerate(specs):
            b = Button(c, t, fn, kind, 190, 42, T.CARD)
            b.set_enabled(en)
            c.create_window(x0 + i * 204, 238, anchor="nw", window=b, tags="dyn")
            self.btns.append(b)

    def _pop(self, t, col, sim):
        c = self.card
        c.delete("pop")
        r = 28 * t
        if sim:
            c.create_oval(W / 2 - r * .5, 82 - r * .5, W / 2 + r * .5, 82 + r * .5, fill=col, outline="", tags="pop")
        else:
            c.create_line(W / 2 - r * .8, 84 + r * .05, W / 2 - r * .2, 84 + r * .65, W / 2 + r * .9, 84 - r * .6,
                          fill=col, width=7, capstyle="round", joinstyle="round", tags="pop")

    def say(self, text, ok=True):
        self.card.itemconfigure(self.note, text=text, fill=T.OK if ok else T.ERR)

    def open_folder(self, path):
        if path and os.path.isdir(path):
            open_path(path)
        else:
            self.say("Folder not found: %s" % path, False)

    def launch(self, path):
        exe = find_game_exe(path) if path else None
        if not exe:
            self.say("Game executable not found in %s" % path, False)
            return
        try:
            open_path(exe)
            self.say("Launched " + os.path.basename(exe))
        except OSError as exc:
            self.say(str(exc), False)

    def unmount(self, iso):
        try:
            dismount_iso(self.app.runner or WindowsPowerShellRunner(), iso)
            self.say("ISO unmounted.")
        except MountError as exc:
            self.say(str(exc), False)
