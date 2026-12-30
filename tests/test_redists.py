import copy
import json
import unittest

from game_iso_installer import redists as rd
from game_iso_installer.downloader import ALLOWED_HOSTS
from tests.helpers import TreeCase

K15 = "SOFTWARE\\Microsoft\\VisualStudio\\14.0\\VC\\Runtimes\\x64"


class BundledTests(TreeCase):
    def test_none(self):
        self.touch("setup.exe")
        self.assertEqual(rd.find_bundled_redists(self.root), [])

    def test_vcredist_in_commonredist(self):
        self.touch("_CommonRedist/vcredist/2015/vc_redist.x64.exe")
        self.touch("_CommonRedist/vcredist/2015/vc_redist.x86.exe")
        b = rd.find_bundled_redists(self.root)
        self.assertEqual(sorted((x.kind, x.arch) for x in b), [("vc", "x64"), ("vc", "x86")])
        self.assertEqual(b[0].args, rd.VC_SILENT)

    def test_directx_dir(self):
        self.touch("DirectX/DXSETUP.exe")
        self.touch("Redist/DirectX/directx_Jun2010_redist.exe")
        kinds = sorted(x.kind for x in rd.find_bundled_redists(self.root))
        self.assertEqual(kinds, ["directx-package", "dxsetup"])

    def test_dotnet_and_openal(self):
        self.touch("Support/dotnetfx35.exe")
        self.touch("redist/oalinst.exe")
        kinds = sorted(x.kind for x in rd.find_bundled_redists(self.root))
        self.assertEqual(kinds, ["dotnet-fx", "openal"])

    def test_vcredist_outside_redist_folder_ignored(self):
        self.touch("vcredist_x86.exe")
        self.assertEqual(rd.find_bundled_redists(self.root), [])

    def test_case_insensitive_folder(self):
        self.touch("REDIST/VCREDIST_X64.EXE")
        self.assertEqual(rd.find_bundled_redists(self.root)[0].arch, "x64")


class CatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(rd.DEFAULT_CATALOG, encoding="utf-8") as f:
            cls.data = json.load(f)

    def test_shipped_catalog_valid(self):
        self.assertEqual(rd.validate_catalog(self.data), [])

    def test_loads(self):
        ids = {e.id for e in rd.load_catalog()}
        for want in ("vc2005-x86", "vc2008-x64", "vc2010-x86", "vc2012-x64", "vc2013-x86", "vc2015-2022-x64",
                     "vc2015-2022-x86", "directx-jun2010", "dotnet-fx-4.8", "dotnet-desktop-6-x64", "dotnet-desktop-8-x64"):
            self.assertIn(want, ids)

    def test_all_urls_https_allowlisted_or_null(self):
        for e in self.data["redists"]:
            if e["url"] is not None:
                self.assertTrue(e["url"].startswith("https://"), e["id"])
                host = e["url"].split("/")[2]
                self.assertTrue(any(host == h or host.endswith("." + h) for h in ALLOWED_HOSTS), e["id"])

    def test_sha256_hex_or_null_and_verify_method(self):
        for e in self.data["redists"]:
            if e["sha256"] is None:
                self.assertEqual(e["verify"], "authenticode")
            else:
                self.assertRegex(e["sha256"], r"^[0-9a-fA-F]{64}$")

    def test_required_urls_present(self):
        urls = {e["id"]: e["url"] for e in self.data["redists"]}
        self.assertEqual(urls["vc2015-2022-x64"], "https://aka.ms/vs/17/release/vc_redist.x64.exe")
        self.assertEqual(urls["vc2015-2022-x86"], "https://aka.ms/vs/17/release/vc_redist.x86.exe")
        self.assertEqual(urls["directx-jun2010"],
                         "https://download.microsoft.com/download/8/4/A/84A35BF1-DAFE-4AE8-82AF-AD2AE20B6B14/directx_Jun2010_redist.exe")

    def _bad(self, **changes):
        d = copy.deepcopy(self.data)
        d["redists"][0].update(changes)
        return rd.validate_catalog(d)

    def test_rejects_http(self):
        self.assertTrue(self._bad(url="http://download.microsoft.com/x.exe"))

    def test_rejects_foreign_host(self):
        self.assertTrue(self._bad(url="https://evil.example.com/x.exe"))
        self.assertTrue(self._bad(url="https://aka.ms.evil.com/x.exe"))

    def test_rejects_bad_sha(self):
        self.assertTrue(self._bad(sha256="abc123"))
        self.assertTrue(self._bad(sha256="z" * 64))

    def test_accepts_good_sha(self):
        self.assertEqual(self._bad(sha256="a" * 64, verify="sha256"), [])

    def test_rejects_sha_verify_without_pin(self):
        self.assertTrue(self._bad(sha256=None, verify="sha256"))

    def test_rejects_path_in_filename(self):
        self.assertTrue(self._bad(filename="..\\evil.exe"))

    def test_rejects_non_object(self):
        self.assertTrue(rd.validate_catalog([]))

    def test_load_bad_file(self):
        with self.assertRaises(rd.CatalogError):
            rd.load_catalog("/nonexistent/redists.json")


class MissingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cat = {e.id: e for e in rd.load_catalog()}

    def test_nothing_installed_all_missing(self):
        reg = rd.StaticRegistryReader()
        self.assertEqual(len(rd.missing_entries(list(self.cat.values()), reg)), len(self.cat))

    def test_vc2015_x64_installed(self):
        reg = rd.StaticRegistryReader({(K15, "Installed"): 1})
        self.assertTrue(rd.is_installed(self.cat["vc2015-2022-x64"], reg))
        self.assertFalse(rd.is_installed(self.cat["vc2015-2022-x86"], reg))

    def test_installed_zero_means_missing(self):
        reg = rd.StaticRegistryReader({(K15, "Installed"): 0})
        self.assertFalse(rd.is_installed(self.cat["vc2015-2022-x64"], reg))

    def test_dotnet_fx_release_threshold(self):
        key = "SOFTWARE\\Microsoft\\NET Framework Setup\\NDP\\v4\\Full"
        self.assertFalse(rd.is_installed(self.cat["dotnet-fx-4.8"], rd.StaticRegistryReader({(key, "Release"): 461808})))
        self.assertTrue(rd.is_installed(self.cat["dotnet-fx-4.8"], rd.StaticRegistryReader({(key, "Release"): 528040})))

    def test_uninstall_name_detection(self):
        reg = rd.StaticRegistryReader(display_names=["Microsoft Visual C++ 2008 Redistributable - x86 9.0.30729.6161"])
        self.assertTrue(rd.is_installed(self.cat["vc2008-x86"], reg))
        self.assertFalse(rd.is_installed(self.cat["vc2008-x64"], reg))

    def test_dotnet_desktop_runtime_detection(self):
        reg = rd.StaticRegistryReader(display_names=["Microsoft Windows Desktop Runtime - 8.0.11 (x64)"])
        self.assertTrue(rd.is_installed(self.cat["dotnet-desktop-8-x64"], reg))
        self.assertFalse(rd.is_installed(self.cat["dotnet-desktop-6-x64"], reg))
        self.assertFalse(rd.is_installed(self.cat["dotnet-desktop-8-x86"], reg))

    def test_directx_file_detection(self):
        reg = rd.StaticRegistryReader(files=["%SystemRoot%\\SysWOW64\\d3dx9_43.dll"])
        self.assertTrue(rd.is_installed(self.cat["directx-jun2010"], reg))

    def test_missing_subset(self):
        reg = rd.StaticRegistryReader({(K15, "Installed"): 1})
        ids = {e.id for e in rd.missing_entries(list(self.cat.values()), reg)}
        self.assertNotIn("vc2015-2022-x64", ids)
        self.assertIn("vc2015-2022-x86", ids)

    def test_silent_switches(self):
        self.assertEqual(self.cat["vc2015-2022-x64"].silent_args, ("/install", "/quiet", "/norestart"))
        self.assertEqual(self.cat["dotnet-fx-4.8"].silent_args, ("/q", "/norestart"))
        self.assertEqual(rd.DXSETUP_SILENT, ("/silent",))
