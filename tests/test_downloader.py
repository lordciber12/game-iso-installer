import hashlib
import os
import tempfile
import unittest
from dataclasses import dataclass
from typing import Optional

from game_iso_installer import downloader as dl
from game_iso_installer.runner import CommandResult, FakeRunner

DATA = b"MZ fake installer bytes"
SHA = hashlib.sha256(DATA).hexdigest()


@dataclass
class E:
    name: str = "Test Runtime"
    url: Optional[str] = "https://aka.ms/vs/17/release/vc_redist.x64.exe"
    filename: str = "vc_redist.x64.exe"
    sha256: Optional[str] = None
    verify: str = "authenticode"
    publisher: str = "Microsoft Corporation"


VALID = CommandResult(0, "Valid\nCN=Microsoft Corporation, O=Microsoft Corporation, L=Redmond\n")


class UrlTests(unittest.TestCase):
    def test_allowed(self):
        for u in ("https://aka.ms/x", "https://download.microsoft.com/download/a.exe", "https://go.microsoft.com/fwlink/?linkid=1",
                  "https://dotnet.microsoft.com/x", "https://download.visualstudio.microsoft.com/x", "https://openal.org/x",
                  "https://builds.dotnet.microsoft.com/x"):
            self.assertTrue(dl.is_allowed_url(u), u)

    def test_refused(self):
        for u in ("http://aka.ms/x", "ftp://aka.ms/x", "https://evil.com/x", "https://aka.ms.evil.com/x", "https://evilaka.ms/x",
                  "https://user@aka.ms/x", "https://aka.ms:8443/x", "https://evil.com/aka.ms", "file:///c:/x.exe", ""):
            self.assertFalse(dl.is_allowed_url(u), u)


class DownloadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, self.tmp, True)
        self.fetched = []

    def fetch(self, url):
        self.fetched.append(url)
        return DATA

    def test_refuses_http_before_fetching(self):
        with self.assertRaises(dl.DownloadError):
            dl.download_redist(E(url="http://aka.ms/x"), self.tmp, fetcher=self.fetch)
        self.assertEqual(self.fetched, [])

    def test_refuses_foreign_host_before_fetching(self):
        with self.assertRaises(dl.DownloadError):
            dl.download_redist(E(url="https://evil.example/x.exe"), self.tmp, fetcher=self.fetch)
        self.assertEqual(self.fetched, [])

    def test_no_url(self):
        with self.assertRaises(dl.DownloadError):
            dl.download_redist(E(url=None), self.tmp, fetcher=self.fetch)

    def test_unsafe_filename(self):
        with self.assertRaises(dl.DownloadError):
            dl.download_redist(E(filename="..\\x.exe"), self.tmp, fetcher=self.fetch)

    def test_pinned_hash_ok_no_prompt_needed(self):
        p = dl.download_redist(E(sha256=SHA), self.tmp, fetcher=self.fetch)
        self.assertTrue(os.path.isfile(p))

    def test_pinned_hash_mismatch_deletes_file(self):
        with self.assertRaises(dl.DownloadError):
            dl.download_redist(E(sha256="0" * 64), self.tmp, fetcher=self.fetch)
        self.assertEqual(os.listdir(self.tmp), [])

    def test_unpinned_needs_authenticode_and_confirmation(self):
        calls = []
        p = dl.download_redist(E(), self.tmp, fetcher=self.fetch, runner=FakeRunner(default=VALID),
                               confirm=lambda e, d: calls.append(d) or True)
        self.assertTrue(os.path.isfile(p))
        self.assertIn(SHA, calls[0])

    def test_unpinned_declined(self):
        with self.assertRaises(dl.DownloadError):
            dl.download_redist(E(), self.tmp, fetcher=self.fetch, runner=FakeRunner(default=VALID), confirm=lambda e, d: False)
        self.assertEqual(os.listdir(self.tmp), [])

    def test_unpinned_without_confirm_callback_refused(self):
        with self.assertRaises(dl.DownloadError):
            dl.download_redist(E(), self.tmp, fetcher=self.fetch, runner=FakeRunner(default=VALID))

    def test_bad_signature(self):
        bad = FakeRunner(default=CommandResult(0, "NotSigned\n"))
        with self.assertRaises(dl.DownloadError):
            dl.download_redist(E(), self.tmp, fetcher=self.fetch, runner=bad, confirm=lambda e, d: True)
        self.assertEqual(os.listdir(self.tmp), [])

    def test_wrong_publisher(self):
        other = FakeRunner(default=CommandResult(0, "Valid\nCN=Evil Corp\n"))
        with self.assertRaises(dl.DownloadError):
            dl.download_redist(E(), self.tmp, fetcher=self.fetch, runner=other, confirm=lambda e, d: True)

    def test_authenticode_call_is_readonly_and_quoted(self):
        f = FakeRunner(default=VALID)
        dl.check_authenticode(f, "C:\\t m'p\\a.exe")
        self.assertFalse(f.calls[0].changes_system)
        self.assertIn("Get-AuthenticodeSignature -LiteralPath 'C:\\t m''p\\a.exe'", f.calls[0].payload)

    def test_default_fetcher_validates_url_first(self):
        with self.assertRaises(dl.DownloadError):
            dl.default_fetcher("http://aka.ms/x")
