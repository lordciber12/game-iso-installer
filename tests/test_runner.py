import unittest
from unittest import mock

from game_iso_installer import runner as r


class QuoteTests(unittest.TestCase):
    def test_plain(self):
        self.assertEqual(r.ps_quote("abc"), "'abc'")

    def test_spaces(self):
        self.assertEqual(r.ps_quote(r"C:\Program Files\My Game\a.iso"), r"'C:\Program Files\My Game\a.iso'")

    def test_single_quote_doubled(self):
        self.assertEqual(r.ps_quote("it's"), "'it''s'")

    def test_unicode_smart_quotes_doubled(self):
        # PowerShell treats curly quotes as single quotes; they must not terminate the literal
        self.assertEqual(r.ps_quote("a\u2019b"), "'a\u2019\u2019b'")
        self.assertEqual(r.ps_quote("\u2018x\u201a\u201b"), "'\u2018\u2018x\u201a\u201a\u201b\u201b'")

    def test_unicode_text_kept(self):
        self.assertEqual(r.ps_quote("Juego ñandú 日本"), "'Juego ñandú 日本'")

    def test_double_quote_injection_stays_inside_literal(self):
        q = r.ps_quote('"; calc; "')
        self.assertEqual(q, "'\"; calc; \"'")

    def test_single_quote_injection_is_neutralised(self):
        q = r.ps_quote("x'; calc; '")
        self.assertEqual(q, "'x''; calc; '''")
        # the only unescaped quotes are the outer ones
        inner = q[1:-1].replace("''", "")
        self.assertNotIn("'", inner)

    def test_subexpression_not_expanded(self):
        self.assertEqual(r.ps_quote("$(calc) `n $env:X"), "'$(calc) `n $env:X'")

    def test_nul_rejected(self):
        with self.assertRaises(ValueError):
            r.ps_quote("a\x00b")

    def test_array(self):
        self.assertEqual(r.ps_array(["a b", "c'd"]), "@('a b', 'c''d')")

    def test_argv_shape(self):
        argv = r.powershell_argv("Get-Date")
        self.assertEqual(argv[:6], ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command"])
        self.assertEqual(argv[6:], ["Get-Date"])

    def test_script_is_single_argv_element(self):
        argv = r.powershell_argv('Write-Output "a b"; calc')
        self.assertEqual(len(argv), 7)


class RunnerTests(unittest.TestCase):
    def test_fake_records_and_answers(self):
        f = r.FakeRunner(responses={"Mount": r.CommandResult(0, "E\n")})
        self.assertEqual(f.run_powershell("Mount-DiskImage x").stdout, "E\n")
        f.run_process(["a.exe", "/q"], changes_system=False, cwd="C:\\")
        self.assertEqual(len(f.calls), 2)
        self.assertEqual(len(f.changing_calls), 1)
        self.assertEqual(f.calls[1].payload, ("a.exe", "/q"))

    def test_readonly_blocks_changes(self):
        f = r.FakeRunner()
        ro = r.ReadOnlyRunner(f)
        with self.assertRaises(r.SimulationViolation):
            ro.run_powershell("x")
        with self.assertRaises(r.SimulationViolation):
            ro.run_process(["x.exe"])
        self.assertEqual(f.calls, [])

    def test_readonly_allows_reads(self):
        f = r.FakeRunner()
        ro = r.ReadOnlyRunner(f)
        ro.run_powershell("Get-Date", changes_system=False)
        self.assertEqual(len(f.calls), 1)

    def test_result_check(self):
        with self.assertRaises(r.CommandError):
            r.CommandResult(1, "", "boom").check()
        self.assertTrue(r.CommandResult(0).check().ok)

    def test_real_runner_uses_no_shell_and_list_argv(self):
        with mock.patch("subprocess.run") as run:
            run.return_value = mock.Mock(returncode=0, stdout="o", stderr="")
            res = r.WindowsPowerShellRunner().run_powershell('"; calc;')
        args, kwargs = run.call_args
        self.assertIsInstance(args[0], list)
        self.assertFalse(kwargs["shell"])
        self.assertEqual(args[0][-1], '"; calc;')
        self.assertEqual(res.stdout, "o")

    def test_real_runner_missing_binary(self):
        with mock.patch("subprocess.run", side_effect=FileNotFoundError("nope")):
            with self.assertRaises(r.CommandError):
                r.WindowsPowerShellRunner().run_process(["x.exe"])
