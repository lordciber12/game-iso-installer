"""SHA-256 / MD5 file verification."""
from __future__ import annotations

import hashlib
import hmac
import re
from dataclasses import dataclass

_LENGTHS = {32: "md5", 64: "sha256"}


class ChecksumError(ValueError):
    pass


@dataclass
class ChecksumResult:
    algorithm: str
    expected: str
    actual: str

    @property
    def match(self) -> bool:
        return hmac.compare_digest(self.expected, self.actual)


def normalize_hex(value: str) -> str:
    v = re.sub(r"\s+", "", str(value)).lower()
    if not v or not re.fullmatch(r"[0-9a-f]+", v):
        raise ChecksumError("not a hexadecimal digest")
    return v


def detect_algorithm(expected: str) -> str:
    n = len(normalize_hex(expected))
    if n not in _LENGTHS:
        raise ChecksumError("digest length %d is neither MD5 (32) nor SHA-256 (64)" % n)
    return _LENGTHS[n]


def hash_file(path, algorithm: str = "sha256", chunk: int = 1 << 20) -> str:
    if algorithm not in ("sha256", "md5"):
        raise ChecksumError("unsupported algorithm: %s" % algorithm)
    h = hashlib.new(algorithm)
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def verify_file(path, expected: str, algorithm: str = None) -> ChecksumResult:
    exp = normalize_hex(expected)
    algo = algorithm or detect_algorithm(exp)
    if len(exp) != {"md5": 32, "sha256": 64}.get(algo, -1):
        raise ChecksumError("digest length does not fit %s" % algo)
    return ChecksumResult(algo, exp, hash_file(path, algo))
