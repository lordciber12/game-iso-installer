"""Headless tests for the GUI view-model, easing and layout maths. No display and no tkinter needed."""
import os
import subprocess
import sys
import unittest

from game_iso_installer.gui import anim, layout, theme
from game_iso_installer.gui.viewmodel import (INSTALL_FAILED, INSTALL_OK, INSTALL_RUNNING, STEPS, VERIFY_BAD, VERIFY_OK,
                                              VERIFY_RUNNING, VERIFY_SKIPPED, Options, ProgressTracker, WizardState,
                                              apply_options, disk_rows, make_plan_view, short_name)
from game_iso_installer.plan import build_plan
from game_iso_installer.redists import RedistEntry, StaticRegistryReader
from tests.helpers import TreeCase


class WizardStateTests(unittest.TestCase):
    def test_five_steps_in_order(self):
        self.assertEqual([s.key for s in STEPS], ["iso", "verify", "plan", "install", "done"])

    def test_cannot_leave_first_step_without_source(self):
        s = WizardState()
        self.assertFalse(s.can_next())
        self.assertFalse(s.next())
        self.assertEqual(s.index, 0)
        self.assertFalse(s.can_back())

    def test_happy_path(self):
        s = WizardState()
        s.set_source("C:\\g.iso")
        self.assertTrue(s.next())
        self.assertEqual(s.key, "verify")
        self.assertEqual(s.next_label(), "Skip")
        self.assertTrue(s.next())
        self.assertEqual(s.verify, VERIFY_SKIPPED)       # skipping is recorded
        self.assertEqual(s.key, "plan")
        self.assertFalse(s.can_next())                   # plan must be built first
        s.plan_ready = True
        self.assertTrue(s.next())
        self.assertEqual(s.key, "install")
        self.assertFalse(s.can_next())
        s.install = INSTALL_OK
        self.assertTrue(s.next())
        self.assertEqual(s.key, "done")
        self.assertFalse(s.can_next())
        self.assertFalse(s.can_back())

    def test_verify_blocks_on_mismatch_and_while_running(self):
        s = WizardState(index=1, source="x.iso")
        s.verify = VERIFY_RUNNING
        self.assertFalse(s.can_next())
        self.assertFalse(s.can_back())
        s.verify = VERIFY_BAD
        self.assertFalse(s.can_next())
        self.assertTrue(s.can_back())
        s.verify = VERIFY_OK
        self.assertTrue(s.can_next())
        self.assertEqual(s.next_label(), "Next")

    def test_no_back_while_installing_and_failure_allows_back_only(self):
        s = WizardState(index=3, source="x.iso", plan_ready=True, install=INSTALL_RUNNING)
        self.assertFalse(s.can_back())
        self.assertFalse(s.can_next())
        s.install = INSTALL_FAILED
        self.assertTrue(s.can_back())
        self.assertFalse(s.can_next())
        self.assertTrue(s.back())
        self.assertEqual(s.key, "plan")

    def test_changing_source_resets_progress(self):
        s = WizardState(source="a.iso", verify=VERIFY_OK, plan_ready=True, install=INSTALL_OK)
        s.set_source("a.iso")
        self.assertTrue(s.plan_ready)
        s.set_source("b.iso")
        self.assertEqual((s.verify, s.plan_ready, s.install), ("idle", False, "idle"))

    def test_next_label_reflects_simulate(self):
        s = WizardState(index=2, source="a.iso", plan_ready=True)
        self.assertEqual(s.next_label(), "Install")
        s.options.simulate = True
        self.assertEqual(s.next_label(), "Simulate")

    def test_restart_keeps_options(self):
        s = WizardState(index=4, source="a.iso", plan_ready=True, install=INSTALL_OK)
        s.options.simulate = True
        s.restart()
        self.assertEqual((s.index, s.source, s.install), (0, "", "idle"))
        self.assertTrue(s.options.simulate)


class EasingTests(unittest.TestCase):
    def test_endpoints_and_clamp(self):
        for f in (anim.ease_out_cubic, anim.ease_in_out_cubic, anim.ease_out_back):
            self.assertAlmostEqual(f(0), 0.0, places=6)
            self.assertAlmostEqual(f(1), 1.0, places=6)
            self.assertAlmostEqual(f(5), f(1), places=6)
            self.assertAlmostEqual(f(-2), f(0), places=6)

    def test_ease_out_is_fast_then_slow_and_monotonic(self):
        vals = [anim.ease_out_cubic(i / 20) for i in range(21)]
        self.assertEqual(vals, sorted(vals))
        self.assertGreater(vals[10], 0.8)
        self.assertAlmostEqual(anim.ease_in_out_cubic(0.5), 0.5)

    def test_back_overshoots(self):
        self.assertGreater(max(anim.ease_out_back(i / 50) for i in range(51)), 1.0)

    def test_smooth_toward_converges_without_overshoot(self):
        v = 0.0
        for _ in range(600):
            nv = anim.smooth_toward(v, 1.0, 1 / 60, 6)
            self.assertGreaterEqual(nv, v)
            self.assertLessEqual(nv, 1.0)
            v = nv
        self.assertEqual(v, 1.0)
        self.assertEqual(anim.smooth_toward(0.3, 0.9, 0), 0.3)

    def test_tween_with_fake_widget(self):
        class W:
            def __init__(self):
                self.jobs = []

            def after(self, ms, fn):
                self.jobs.append(fn)
                return len(self.jobs)

            def after_cancel(self, j):
                pass
        t = [0.0]
        seen, done = [], []
        w = W()
        anim.Tween(w, 1.0, seen.append, on_done=lambda: done.append(1), clock=lambda: t[0])
        for step in (0.25, 0.5, 1.2):
            t[0] = step
            w.jobs.pop()()
        self.assertEqual(done, [1])
        self.assertEqual(seen[-1], 1.0)
        self.assertEqual(seen, sorted(seen))


class ProgressTests(unittest.TestCase):
    def test_counts_core_log_lines(self):
        p = ProgressTracker(4)
        p.feed("Mounted x.iso as E:")
        p.feed("4 step(s) change the system.")
        self.assertEqual(p.total, 5)
        p.feed("  [ok] Download thing")
        p.feed("  [skipped] Something")
        self.assertAlmostEqual(p.target(), 3 / 5)
        p.feed("  [failed] Run installer - exit code 1")
        self.assertEqual(p.failed, 1)

    def test_total_grows_and_never_reaches_one_until_finished(self):
        p = ProgressTracker(1)
        for _ in range(5):
            p.feed("  [ok] step")
        self.assertLessEqual(p.target(), ProgressTracker.CAP)
        p.finish()
        self.assertEqual(p.target(), 1.0)

    def test_display_eases_toward_target(self):
        p = ProgressTracker(2)
        p.feed("  [ok] a")
        first = p.tick(0.016)
        self.assertTrue(0 < first < 0.5)
        for _ in range(300):
            p.tick(0.016)
        self.assertAlmostEqual(p.display, 0.5, places=3)


class LayoutTests(unittest.TestCase):
    def test_rounded_rect(self):
        pts = layout.rounded_rect_points(0, 0, 100, 40, 12)
        self.assertEqual(len(pts) % 2, 0)
        xs, ys = pts[0::2], pts[1::2]
        self.assertEqual((min(xs), max(xs), min(ys), max(ys)), (0, 100, 0, 40))
        big = layout.rounded_rect_points(0, 0, 100, 20, 99)   # radius clamps to half the height
        self.assertEqual(max(big[0::2]), 100)
        self.assertEqual(big[0], 10)

    def test_step_positions(self):
        xs = layout.step_positions(900, 5, 70)
        self.assertEqual(xs[0], 70)
        self.assertEqual(xs[-1], 830)
        gaps = {round(b - a, 6) for a, b in zip(xs, xs[1:])}
        self.assertEqual(len(gaps), 1)
        self.assertEqual(layout.step_positions(300, 1), [150])
        self.assertEqual(layout.step_positions(300, 0), [])

    def test_fill_width_and_disk_fraction(self):
        self.assertEqual(layout.fill_width(200, 0), 0)
        self.assertEqual(layout.fill_width(200, 0.01, 18), 18)
        self.assertEqual(layout.fill_width(200, 0.5), 100)
        self.assertEqual(layout.fill_width(200, 9), 200)
        self.assertAlmostEqual(layout.disk_fraction(25, 100), 0.75)
        self.assertEqual(layout.disk_fraction(0, 0), 0.0)
        self.assertEqual(layout.disk_fraction(200, 100), 0.0)

    def test_flow_layout_wraps(self):
        pos, h = layout.flow_layout([100, 100, 100], 250, gap=10, row_height=30)
        self.assertEqual(pos, [(0, 0), (110, 0), (0, 40)])
        self.assertEqual(h, 70)
        self.assertEqual(layout.flow_layout([], 100), ([], 0.0))
        pos, _ = layout.flow_layout([500], 100)   # an oversized item still gets placed
        self.assertEqual(pos, [(0, 0)])

    def test_grid(self):
        self.assertEqual(layout.grid_columns(900, 288, 14), 3)
        self.assertEqual(layout.grid_columns(100, 288, 14), 1)
        self.assertEqual(layout.grid_position(4, 3, 288, 78, 14), (302, 92))

    def test_text_helpers(self):
        self.assertEqual(layout.fit_text("short", 20), "short")
        t = layout.fit_text("C:\\Games\\Very Long Folder Name\\Game.iso", 20)
        self.assertEqual(len(t), 20)
        self.assertTrue(t.endswith("Game.iso"))
        self.assertEqual(layout.fmt_bytes(512), "512 B")
        self.assertEqual(layout.fmt_bytes(1536 * 1024 ** 2), "1.5 GB")


class ThemeTests(unittest.TestCase):
    def test_spec_colours(self):
        self.assertEqual((theme.BG, theme.CARD, theme.ACCENT, theme.ACCENT2), ("#0f1115", "#171a21", "#7c5cff", "#22d3ee"))
        self.assertEqual(theme.FOOTER_TEXT, "Only your own legally obtained ISOs. No keys, no cracks.")

    def test_lerp_and_gradient(self):
        self.assertEqual(theme.lerp_color("#000000", "#ffffff", 0.5), "#808080")
        self.assertEqual(theme.lerp_color("#102030", "#ffffff", -3), "#102030")
        g = theme.gradient(theme.ACCENT, theme.ACCENT2, 5)
        self.assertEqual((g[0], g[-1], len(g)), (theme.ACCENT, theme.ACCENT2, 5))
        with self.assertRaises(ValueError):
            theme.hex_to_rgb("red")


def _entry(i, url, family="vc", default=True):
    return RedistEntry(i, "Microsoft Visual C++ 2015-2022 Redistributable (x64)", family, "x64", url, i + ".exe", None,
                       "authenticode", "Microsoft Corporation", ("/q",), {"type": "uninstall", "contains": ["zzz-%s" % i]},
                       default)


class PlanViewTests(TreeCase):
    def usage(self, path):
        return {"C:\\": (500 * 1024 ** 3, 450 * 1024 ** 3, 50 * 1024 ** 3),
                "D:\\": (1000 * 1024 ** 3, 100 * 1024 ** 3, 900 * 1024 ** 3)}[path]

    def test_short_name(self):
        self.assertEqual(short_name(_entry("a", None)), "VC++ 2015-2022 x64")

    def test_disk_rows_sorted_with_recommendation(self):
        rows = disk_rows(["C", "D"], self.usage)
        self.assertEqual([r.label for r in rows], ["D:", "C:"])
        self.assertEqual([r.recommended for r in rows], [True, False])

    def test_plan_view_for_folder(self):
        self.touch("setup.exe")
        pv = make_plan_view(self.root, registry=StaticRegistryReader(), drives=["C", "D"], disk_usage=self.usage,
                            catalog=[_entry("vc-ok", "https://example.invalid/x.exe"), _entry("vc-manual", None),
                                     _entry("vc-opt", "https://example.invalid/y.exe", default=False)])
        status = {b.id: b.status for b in pv.badges}
        self.assertEqual(status, {"vc-ok": "download", "vc-manual": "manual"})
        self.assertEqual(pv.optional_hidden, 1)
        self.assertIn("setup.exe", pv.installer_text)
        self.assertEqual(pv.disks[0].label, "D:")
        self.assertTrue(pv.install_dir.startswith("D:\\Games\\"))
        self.assertGreater(pv.changing, 0)
        self.assertFalse(pv.is_iso)

    def test_plan_view_for_iso_is_abstract_and_touches_nothing(self):
        iso = os.path.join(self.root, "Game.iso")
        open(iso, "wb").close()
        pv = make_plan_view(iso, registry=StaticRegistryReader(), drives=["D"], disk_usage=self.usage, catalog=[])
        self.assertTrue(pv.plan.abstract)
        self.assertIn("mounted", pv.installer_text)
        self.assertEqual(pv.plan.steps[0].kind, "mount")

    def test_runtimes_option_off_removes_badges(self):
        self.touch("setup.exe")
        pv = make_plan_view(self.root, registry=StaticRegistryReader(), drives=["D"], disk_usage=self.usage,
                            catalog=[_entry("vc-ok", "https://example.invalid/x.exe")],
                            options=Options(install_runtimes=False))
        self.assertEqual([b.id for b in pv.badges], [])

    def test_apply_options_drops_unwanted_steps(self):
        self.touch("setup.exe")
        plan = build_plan(self.root, drives=["D"], disk_usage=self.usage, catalog=[])
        kinds = {s.kind for s in plan.steps}
        self.assertTrue({"create_shortcut", "library_add"} <= kinds)
        apply_options(plan, Options(desktop_shortcut=False, remember=True))
        kinds = {s.kind for s in plan.steps}
        self.assertNotIn("create_shortcut", kinds)
        self.assertIn("library_add", kinds)
        apply_options(plan, Options(remember=False))
        self.assertNotIn("library_add", {s.kind for s in plan.steps})


class ImportTests(unittest.TestCase):
    def test_pure_modules_do_not_import_tkinter(self):
        code = ("import sys, game_iso_installer.gui, game_iso_installer.gui.viewmodel, game_iso_installer.gui.layout;"
                "sys.exit(1 if 'tkinter' in sys.modules else 0)")
        self.assertEqual(subprocess.run([sys.executable, "-c", code]).returncode, 0)

    def test_gui_command_is_registered(self):
        from game_iso_installer import cli
        self.assertEqual(cli._parser().parse_args(["gui"]).command, "gui")


if __name__ == "__main__":
    unittest.main()
