import io
import os
import unittest
from contextlib import redirect_stdout

from game_iso_installer import plan as pl
from game_iso_installer import redists as rd
from game_iso_installer.library import Library
from game_iso_installer.runner import CommandResult, FakeRunner, ReadOnlyRunner
from tests.helpers import TreeCase

GB = 1024 ** 3
K15 = "SOFTWARE\\Microsoft\\VisualStudio\\14.0\\VC\\Runtimes\\"
ALL_INSTALLED = rd.StaticRegistryReader({(K15 + "x64", "Installed"): 1, (K15 + "x86", "Installed"): 1},
                                        files=["%SystemRoot%\\SysWOW64\\d3dx9_43.dll"])


def usage(path):
    return (500 * GB, 0, {"C": 20 * GB, "D": 400 * GB}.get(path[0].upper(), 0))


def build(source, **kw):
    kw.setdefault("registry", ALL_INSTALLED)
    kw.setdefault("drives", ["C", "D"])
    kw.setdefault("disk_usage", usage)
    return pl.build_plan(source, **kw)


class BuildPlanTests(TreeCase):
    def test_picks_biggest_drive_and_installer(self):
        self.touch("setup.exe")
        p = build(self.root, name="My Game")
        self.assertEqual(p.install_dir, "D:\\Games\\My Game")
        self.assertEqual(p.drive.letter, "D")
        kinds = [s.kind for s in p.steps]
        self.assertEqual(kinds, ["run_installer", "create_shortcut", "library_add"])

    def test_install_dir_override(self):
        self.touch("setup.exe")
        self.assertEqual(build(self.root, install_dir="E:\\X").install_dir, "E:\\X")

    def test_missing_runtimes_planned_when_registry_empty(self):
        self.touch("setup.exe")
        p = build(self.root, registry=rd.StaticRegistryReader())
        ids = [s.params["entry"].id for s in p.steps if s.kind == "download"]
        self.assertEqual(sorted(ids), ["directx-jun2010", "vc2015-2022-x64", "vc2015-2022-x86"])

    def test_no_download_when_installed(self):
        self.touch("setup.exe")
        self.assertFalse([s for s in build(self.root).steps if s.kind == "download"])

    def test_bundled_redists_run_before_installer_and_replace_downloads(self):
        self.touch("setup.exe")
        self.touch("_CommonRedist/vc_redist.x64.exe")
        p = build(self.root, registry=rd.StaticRegistryReader())
        kinds = [s.kind for s in p.steps]
        self.assertLess(kinds.index("run_redist"), kinds.index("run_installer"))
        dl = [s.params["entry"].id for s in p.steps if s.kind == "download"]
        self.assertNotIn("vc2015-2022-x64", dl)
        self.assertIn("vc2015-2022-x86", dl)

    def test_bundled_directx_package_uses_extract_then_dxsetup(self):
        self.touch("setup.exe")
        self.touch("DirectX/directx_Jun2010_redist.exe")
        p = build(self.root, registry=rd.StaticRegistryReader())
        kinds = [s.kind for s in p.steps]
        self.assertEqual(kinds.count("dx_extract"), 1)
        self.assertEqual(kinds.count("dx_setup"), 1)
        self.assertFalse([s for s in p.steps if s.kind == "download" and s.params["entry"].family == "directx"])

    def test_no_redists_flag(self):
        self.touch("setup.exe")
        p = build(self.root, registry=rd.StaticRegistryReader(), include_redists=False)
        self.assertEqual([s.kind for s in p.steps], ["run_installer", "create_shortcut", "library_add"])

    def test_extra_runtime_and_unknown(self):
        self.touch("setup.exe")
        p = build(self.root, extra_runtimes=["dotnet-fx-4.8", "nope"])
        self.assertIn("dotnet-fx-4.8", [s.params["entry"].id for s in p.steps if s.kind == "download"])
        self.assertTrue(any("nope" in w for w in p.warnings))

    def test_missing_url_becomes_warning(self):
        self.touch("setup.exe")
        p = build(self.root, extra_runtimes=["vc2005-x86"])
        self.assertTrue(any("vc2005-x86" in w or "2005" in w for w in p.warnings))
        self.assertFalse([s for s in p.steps if s.kind == "download" and "2005" in s.description])

    def test_no_installer_warning(self):
        p = build(self.root)
        self.assertTrue(any("no installer" in w for w in p.warnings))

    def test_msi_and_inno_args(self):
        self.touch("game.msi")
        argv = build(self.root, install_dir="D:\\G").steps[0].params["argv"]
        self.assertEqual(argv[:2], ["msiexec", "/i"])
        self.assertIn("INSTALLDIR=D:\\G", argv)

    def test_abstract_iso_plan_lists_mount_and_dismount(self):
        p = build("C:\\isos\\Cool Game.iso")
        self.assertTrue(p.abstract)
        self.assertEqual(p.name, "Cool Game")
        self.assertEqual(p.steps[0].kind, "mount")
        self.assertEqual(p.steps[-1].kind, "dismount")
        self.assertIn("CHANGES SYSTEM", p.render())

    def test_every_non_readonly_step_is_flagged(self):
        self.touch("setup.exe")
        p = build(self.root, registry=rd.StaticRegistryReader())
        for s in p.steps:
            if s.kind in ("download", "run_redist", "dx_extract", "dx_setup", "run_installer", "create_shortcut", "library_add"):
                self.assertTrue(s.changes_system, s.kind)


class SimulateTests(TreeCase):
    def test_simulate_iso_makes_no_runner_calls(self):
        fake = FakeRunner()
        out = io.StringIO()
        plan, results = pl.run_install("C:\\isos\\g.iso", fake, simulate=True, out=out.write, registry=rd.StaticRegistryReader(),
                                       drives=["C"], disk_usage=usage)
        self.assertEqual(fake.calls, [])
        self.assertEqual(results, [])
        self.assertIn("Simulation only", out.getvalue())

    def test_simulate_dir_makes_no_runner_calls(self):
        self.touch("setup.exe")
        fake = FakeRunner()
        pl.run_install(self.root, fake, simulate=True, out=lambda s: None, registry=rd.StaticRegistryReader())
        self.assertEqual(fake.calls, [])

    def test_simulate_through_readonly_runner_does_not_raise(self):
        self.touch("setup.exe")
        pl.run_install(self.root, ReadOnlyRunner(FakeRunner()), simulate=True, out=lambda s: None)

    def test_execute_abstract_plan_refused(self):
        with self.assertRaises(ValueError):
            pl.execute_plan(build("a.iso"), FakeRunner())


class ExecuteTests(TreeCase):
    def test_install_from_iso_end_to_end_with_fakes(self):
        # A "mounted" drive is simulated by a folder; the fake runner answers Mount-DiskImage with a letter.
        self.touch("setup.exe")
        fake = FakeRunner(responses={"Mount-DiskImage": CommandResult(0, "Z\n")})
        # drive Z: does not exist on this host, so plan from the folder but flow through run_install's ISO path
        import game_iso_installer.plan as plmod
        orig = plmod.build_plan
        plmod.build_plan = lambda src, **kw: orig(src, **dict(kw, root=self.root))
        try:
            lib = Library(os.path.join(self.root, "lib.json"))
            out = []
            plan, results = pl.run_install("C:\\g\\Game.iso", fake, library=lib, out=out.append, registry=ALL_INSTALLED,
                                           drives=["C", "D"], disk_usage=usage, install_dir=os.path.join(self.root, "inst"))
        finally:
            plmod.build_plan = orig
        self.assertEqual([r.status for r in results if r.step.kind == "run_installer"], ["ok"])
        self.assertEqual(results[-1].step.kind, "dismount")
        self.assertTrue(any("Dismount-DiskImage" in str(c.payload) for c in fake.calls))
        self.assertEqual([g["name"] for g in Library(lib.path).load().games], ["Game"])

    def test_installer_failure_skips_shortcut_and_library_but_dismounts(self):
        self.touch("setup.exe")
        fake = FakeRunner(default=CommandResult(5, "", "no"), responses={"Dismount": CommandResult(0), "Mount": CommandResult(0, "Q\n")})
        plan = build(self.root)
        plan.iso_path = "C:\\x.iso"
        plan.steps.append(pl.Step("dismount", "d", True, {"iso": "C:\\x.iso"}))
        lib = Library(os.path.join(self.root, "l.json"))
        res = pl.execute_plan(plan, fake, library=lib, out=lambda s: None)
        st = {r.step.kind: r.status for r in res}
        self.assertEqual(st["run_installer"], "failed")
        self.assertEqual(st["create_shortcut"], "skipped")
        self.assertEqual(st["library_add"], "skipped")
        self.assertEqual(st["dismount"], "ok")
        self.assertFalse(os.path.exists(lib.path))

    def test_download_failure_skips_install_step(self):
        self.touch("setup.exe")
        plan = build(self.root, registry=rd.StaticRegistryReader(), include_redists=True)

        def bad_fetch(url):
            raise pl.DownloadError("offline")
        fake = FakeRunner()
        res = pl.execute_plan(plan, fake, fetcher=bad_fetch, out=lambda s: None)
        self.assertTrue(all(r.status == "failed" for r in res if r.step.kind == "download"))
        self.assertTrue(all(r.status == "skipped" for r in res if r.step.kind in ("run_redist", "dx_extract")))
        # only the interactive installer (and nothing from the failed downloads) reached the runner
        procs = [c.payload for c in fake.calls if c.kind == "process"]
        self.assertEqual(len(procs), 1)

    def test_redist_accepts_reboot_code(self):
        self.touch("_CommonRedist/vc_redist.x64.exe")
        plan = build(self.root, include_redists=True)
        fake = FakeRunner(default=CommandResult(3010))
        res = pl.execute_plan(plan, fake, out=lambda s: None)
        self.assertEqual([r.status for r in res if r.step.kind == "run_redist"], ["ok"])
