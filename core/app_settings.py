"""
core/app_settings.py
======================
App-wide settings persistence. NO UI IMPORTS.

Stores non-sensitive UI preferences (language, auto-lock duration, etc.)
in a plain JSON file. Deliberately separate from the Vault/Notes encrypted
storage — these are preferences, not secrets, so there's no need (and no
benefit) to encrypt them; doing so would only add friction (you'd need a
password just to remember which language you picked).
"""
from __future__ import annotations

import json
import os
from typing import Any, Tuple, Union

Result = Tuple[bool, Union[str, dict]]

DEFAULT_SETTINGS_PATH = os.path.join(os.path.expanduser("~"), ".ciphermaster_pro", "settings.json")

DEFAULTS = {
    "language": "en",
    "auto_lock_seconds": 300,
    "clipboard_clear_seconds": 30,
}


class AppSettings:
    def __init__(self, path: str = DEFAULT_SETTINGS_PATH):
        self.path = path
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        self._data = self._load()

    def _load(self) -> dict:
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
            merged = dict(DEFAULTS)
            merged.update(data)
            return merged
        except Exception:
            return dict(DEFAULTS)

    def _save(self) -> Result:
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(self._data, f, indent=2)
            return True, {"path": self.path}
        except Exception as e:
            return False, f"Failed to save settings: {e}"

    def get(self, key: str, default: Any = None) -> Any:
        return self._data.get(key, default if default is not None else DEFAULTS.get(key))

    def set(self, key: str, value: Any) -> Result:
        self._data[key] = value
        return self._save()

    def get_all(self) -> dict:
        return dict(self._data)
