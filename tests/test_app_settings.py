"""
tests/test_app_settings.py
=============================
Unit tests for core/app_settings.py.
"""
import os

from core.app_settings import AppSettings


def test_defaults(tmp_path):
    s = AppSettings(path=str(tmp_path / "settings.json"))
    assert s.get("language") == "en"
    assert s.get("auto_lock_seconds") == 300


def test_set_persists_across_instances(tmp_path):
    path = str(tmp_path / "settings.json")
    s1 = AppSettings(path=path)
    s1.set("language", "ar")
    s1.set("auto_lock_seconds", 900)

    s2 = AppSettings(path=path)  # simulates app restart
    assert s2.get("language") == "ar"
    assert s2.get("auto_lock_seconds") == 900


def test_corrupted_file_falls_back_to_defaults(tmp_path):
    path = str(tmp_path / "settings.json")
    with open(path, "w") as f:
        f.write("not valid json{{{")
    s = AppSettings(path=path)
    assert s.get("language") == "en"
