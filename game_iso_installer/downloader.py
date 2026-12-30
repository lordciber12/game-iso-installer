"""Safe download of redistributables: HTTPS only, host allowlist, hash/Authenticode verification.

Nothing here runs at import time; the network is only touched by ``default_fetcher``.
"""
from __future__ import annotations

import os
import re
import urllib.error
import urllib.request
from typing import Callable, Optional
from urllib.parse import urlsplit

from .checksum import hash_file
from .runner import CommandRunner, CommandError, ps_quote

ALLOWED_HOSTS = (
    "download.microsoft.com",
    "aka.ms",
    "go.microsoft.com",
    "dotnet.microsoft.com",
    "download.visualstudio.microsoft.com",
    "openal.org",
)
MAX_BYTES = 600 * 1024 * 1024
_SAFE_FILENAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*\.exe$")


class DownloadError(Exception):
    pass


def is_allowed_url(url: str) -> bool:
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
        port = parts.port
    except ValueError:
        return False
    if parts.scheme != "https" or not host or parts.username or parts.password:
        return False
    if port not in (None, 443):
        return False
    # exact host or a real subdomain (never a suffix trick like evilaka.ms)
    return any(host == h or host.endswith("." + h) for h in ALLOWED_HOSTS)


def validate_url(url: str) -> None:
    if not isinstance(url, str) or not url.lower().startswith("https://"):
        raise DownloadError("only https:// URLs are allowed")
    if not is_allowed_url(url):
        raise DownloadError("host is not on the download allowlist: %s" % (urlsplit(url).hostname,))


class _AllowlistRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not is_allowed_url(newurl):
            raise DownloadError("redirect to a disallowed location blocked")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def default_fetcher(url: str) -> bytes:
    validate_url(url)
    opener = urllib.request.build_opener(_AllowlistRedirects())
    req = urllib.request.Request(url, headers={"User-Agent": "game-iso-installer/0.1"})
    try:
        with opener.open(req, timeout=60) as resp:
            data = resp.read(MAX_BYTES + 1)
    except (urllib.error.URLError, OSError) as exc:
        raise DownloadError("download failed: %s" % exc)
    if len(data) > MAX_BYTES:
        raise DownloadError("download too large")
    return data


def check_authenticode(runner: CommandRunner, path: str, publisher: str = "Microsoft Corporation"):
    """Return (ok, status, subject) using Get-AuthenticodeSignature (read-only)."""
    script = ("$s = Get-AuthenticodeSignature -LiteralPath %s; $s.Status; "
              "if ($s.SignerCertificate) { $s.SignerCertificate.Subject }" % ps_quote(path))
    try:
        res = runner.run_powershell(script, changes_system=False)
    except CommandError as exc:
        return False, "error: %s" % exc, ""
    lines = [l.strip() for l in res.stdout.splitlines() if l.strip()]
    status = lines[0] if lines else "Unknown"
    subject = lines[1] if len(lines) > 1 else ""
    ok = res.ok and status == "Valid" and publisher.lower() in subject.lower()
    return ok, status, subject


def download_redist(entry, dest_dir: str, fetcher: Optional[Callable[[str], bytes]] = None,
                    runner: Optional[CommandRunner] = None,
                    confirm: Optional[Callable[[object, str], bool]] = None) -> str:
    """Download ``entry`` into *dest_dir* and verify it; returns the file path.

    * pinned SHA-256 -> must match.
    * otherwise Authenticode must be Valid with the expected publisher AND the user
      must explicitly confirm via ``confirm(entry, details)``.
    The file is deleted on any verification failure.
    """
    url = getattr(entry, "url", None)
    if not url:
        raise DownloadError("no download URL known for %s" % entry.name)
    validate_url(url)
    filename = getattr(entry, "filename", "")
    if not _SAFE_FILENAME.match(filename or ""):
        raise DownloadError("unsafe file name")
    data = (fetcher or default_fetcher)(url)
    os.makedirs(dest_dir, exist_ok=True)
    path = os.path.join(dest_dir, filename)
    with open(path, "wb") as f:
        f.write(data)

    def fail(msg):
        try:
            os.remove(path)
        except OSError:
            pass
        raise DownloadError(msg)

    pinned = getattr(entry, "sha256", None)
    if pinned:
        if hash_file(path, "sha256") != pinned.lower():
            fail("SHA-256 mismatch for %s" % entry.name)
        return path
    if getattr(entry, "verify", "authenticode") != "authenticode":
        fail("no pinned SHA-256 and no verification method for %s" % entry.name)
    if runner is None:
        fail("Authenticode verification needs a runner")
    publisher = getattr(entry, "publisher", "Microsoft Corporation")
    ok, status, subject = check_authenticode(runner, path, publisher)
    if not ok:
        fail("Authenticode check failed (%s) for %s" % (status, entry.name))
    actual = hash_file(path, "sha256")
    details = "SHA-256 %s; signer %s" % (actual, subject)
    if confirm is None or not confirm(entry, details):
        fail("download of %s not confirmed by the user" % entry.name)
    return path
