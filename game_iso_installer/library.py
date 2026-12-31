"""Remembered games, stored as JSON in %LOCALAPPDATA%\\GameIsoInstaller\\library.json."""
from __future__ import annotations

import json
import os
import shutil
import time
from typing import List, Optional

VERSION = 1


def default_library_path() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
    return os.path.join(base, "GameIsoInstaller", "library.json")


def _valid_entry(e) -> bool:
    return isinstance(e, dict) and isinstance(e.get("name"), str) and e["name"].strip() != ""


class Library:
    def __init__(self, path: Optional[str] = None):
        self.path = os.fspath(path) if path else default_library_path()
        self.games: List[dict] = []
        self.recovered_from: Optional[str] = None  # None | "backup" | "empty"

    @property
    def backup_path(self) -> str:
        return self.path + ".bak"

    @staticmethod
    def _read(path: str) -> Optional[List[dict]]:
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return None
        if not isinstance(data, dict) or not isinstance(data.get("games"), list):
            return None
        return [g for g in data["games"] if _valid_entry(g)]

    def load(self) -> "Library":
        self.recovered_from = None
        if not os.path.exists(self.path):
            self.games = []
            return self
        games = self._read(self.path)
        if games is None:
            try:
                os.replace(self.path, "%s.corrupt-%d" % (self.path, int(time.time())))
            except OSError:
                pass
            games = self._read(self.backup_path)
            if games is not None:
                self.recovered_from = "backup"
            else:
                games, self.recovered_from = [], "empty"
        self.games = games
        return self

    def save(self) -> None:
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        if os.path.exists(self.path) and self._read(self.path) is not None:
            shutil.copy2(self.path, self.backup_path)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"version": VERSION, "games": self.games}, f, indent=2, ensure_ascii=False)
        os.replace(tmp, self.path)

    def add(self, name: str, iso_path: str = "", install_dir: str = "", shortcut: str = "", **extra) -> dict:
        entry = dict(extra, name=name, iso_path=iso_path, install_dir=install_dir, shortcut=shortcut,
                     installed_at=time.strftime("%Y-%m-%dT%H:%M:%S"))
        key = os.path.normcase(iso_path) if iso_path else None
        for i, g in enumerate(self.games):
            if (key and os.path.normcase(g.get("iso_path", "")) == key) or (not key and g["name"] == name):
                self.games[i] = entry
                return entry
        self.games.append(entry)
        return entry

    def find(self, name: str) -> Optional[dict]:
        for g in self.games:
            if g["name"].lower() == name.lower():
                return g
        return None

    def remove(self, name: str) -> bool:
        before = len(self.games)
        self.games = [g for g in self.games if g["name"].lower() != name.lower()]
        return len(self.games) != before
