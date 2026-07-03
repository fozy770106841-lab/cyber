"""
tests/test_database.py
=========================
Unit tests for core/database.py (Zero-Knowledge Vault). Uses pytest's
tmp_path fixture so every test gets a fresh, isolated SQLite file.
"""
import os

import pytest

from core.database import VaultManager


@pytest.fixture
def vault(tmp_path):
    return VaultManager(db_path=str(tmp_path / "vault.db"))


def test_setup_and_unlock(vault):
    assert not vault.is_initialized()
    ok, _ = vault.setup_master_password("Master123")
    assert ok and vault.is_unlocked()

    vault.lock()
    assert not vault.is_unlocked()

    ok, _ = vault.unlock("WrongPassword")
    assert not ok

    ok, _ = vault.unlock("Master123")
    assert ok and vault.is_unlocked()


def test_cannot_initialize_twice(vault):
    vault.setup_master_password("Master123")
    ok, _ = vault.setup_master_password("AnotherPassword")
    assert not ok


def test_entry_crud(vault):
    vault.setup_master_password("Master123")

    ok, res = vault.add_entry("gmail.com", "me@gmail.com", "GmailPW#1", notes="personal")
    assert ok
    entry_id = res["id"]

    ok, full = vault.get_entry(entry_id)
    assert ok
    assert full["service"] == "gmail.com"
    assert full["username"] == "me@gmail.com"
    assert full["password"] == "GmailPW#1"
    assert full["notes"] == "personal"

    ok, _ = vault.update_entry(entry_id, "gmail.com", "me@gmail.com", "NewPW#2", notes="updated")
    assert ok
    ok, full2 = vault.get_entry(entry_id)
    assert full2["password"] == "NewPW#2"

    ok, _ = vault.delete_entry(entry_id)
    assert ok
    # soft-delete: the row still exists (so it can be restored from Trash)...
    ok, still_readable = vault.get_entry(entry_id)
    assert ok
    # ...but disappears from the active entry list
    ok, active = vault.get_entries()
    assert ok and entry_id not in [e["id"] for e in active]

    # purge_entry is what makes it actually gone
    ok, _ = vault.purge_entry(entry_id)
    assert ok
    ok, missing = vault.get_entry(entry_id)
    assert not ok


def test_categories_and_favorites(vault):
    vault.setup_master_password("Master123")
    vault.add_entry("a.com", "u1", "p1", category="Email", favorite=True)
    vault.add_entry("b.com", "u2", "p2", category="Work")

    ok, cats = vault.list_categories()
    assert ok and "Email" in cats and "Work" in cats

    ok, entries = vault.get_entries()
    assert ok
    assert entries[0]["favorite"] is True  # favorites sort first


def test_duplicate_password_detection(vault):
    vault.setup_master_password("Master123")
    vault.add_entry("a.com", "u1", "SharedPW", category="Email")
    vault.add_entry("b.com", "u2", "SharedPW", category="Email")
    vault.add_entry("c.com", "u3", "UniquePW")

    ok, res = vault.find_duplicate_passwords()
    assert ok
    assert res["total_duplicate_entries"] == 2
    assert len(res["duplicate_groups"]) == 1


def test_totp_secret_storage(vault):
    vault.setup_master_password("Master123")
    ok, res = vault.add_entry("gmail.com", "me", "pw", totp_secret="JBSWY3DPEHPK3PXP")
    assert ok
    ok, full = vault.get_entry(res["id"])
    assert full["totp_secret"] == "JBSWY3DPEHPK3PXP"


def test_weak_password_detection(vault):
    vault.setup_master_password("Master123")
    vault.add_entry("weak1.com", "u1", "123456")
    vault.add_entry("weak2.com", "u2", "password")
    vault.add_entry("strong.com", "u3", "Xk9$mPq2vL7Tz!Q1")

    ok, res = vault.find_weak_passwords()
    assert ok
    assert res["total_weak"] == 2
    weak_services = [e["service"] for e in res["weak_entries"]]
    assert "weak1.com" in weak_services
    assert "weak2.com" in weak_services
    assert "strong.com" not in weak_services


def test_panic_password_differs_from_master(vault):
    vault.setup_master_password("Master123")
    ok, _ = vault.set_panic_password("Master123")
    assert not ok  # must reject identical panic/master passwords

    ok, _ = vault.set_panic_password("PanicPW999")
    assert ok
    assert vault.check_panic_password("PanicPW999") is True
    assert vault.check_panic_password("WrongGuess") is False


def test_panic_wipe_deletes_db_file(tmp_path):
    db_path = str(tmp_path / "vault.db")
    vault = VaultManager(db_path=db_path)
    vault.setup_master_password("Master123")
    assert os.path.exists(db_path)

    ok, _ = vault.panic_wipe()
    assert ok
    assert not os.path.exists(db_path)
    assert not vault.is_unlocked()


def test_backward_compatible_migration(tmp_path):
    """An old-schema DB (no category/favorite columns) must open without crashing."""
    import sqlite3

    db_path = str(tmp_path / "old.db")
    conn = sqlite3.connect(db_path)
    conn.execute("""CREATE TABLE vault (
        id INTEGER PRIMARY KEY AUTOINCREMENT, service TEXT NOT NULL,
        encrypted_user TEXT NOT NULL, encrypted_pass TEXT NOT NULL,
        nonce TEXT NOT NULL, tag TEXT NOT NULL, created_at TEXT NOT NULL)""")
    conn.execute("""CREATE TABLE logs (id INTEGER PRIMARY KEY AUTOINCREMENT,
        timestamp TEXT NOT NULL, action TEXT NOT NULL, encrypted_detail TEXT, nonce TEXT, tag TEXT)""")
    conn.execute("""CREATE TABLE settings (key TEXT PRIMARY KEY, salt TEXT NOT NULL,
        iterations INTEGER NOT NULL, nonce TEXT NOT NULL, verifier TEXT NOT NULL)""")
    conn.commit()
    conn.close()

    vault = VaultManager(db_path=db_path)  # should auto-migrate
    ok, _ = vault.setup_master_password("Migrated123")
    assert ok
    ok, res = vault.add_entry("test.com", "u", "p", category="Test")
    assert ok


def test_soft_delete_moves_to_trash_not_permanent(vault):
    vault.setup_master_password("Master123")
    ok, res = vault.add_entry("a.com", "u1", "p1")
    entry_id = res["id"]

    ok, _ = vault.delete_entry(entry_id)
    assert ok

    # must disappear from active lists...
    ok, entries = vault.get_entries()
    assert ok and entries == []

    # ...but still exist in trash
    ok, trash = vault.list_trash()
    assert ok and len(trash) == 1
    assert trash[0]["id"] == entry_id


def test_restore_entry_brings_it_back(vault):
    vault.setup_master_password("Master123")
    ok, res = vault.add_entry("a.com", "u1", "p1")
    entry_id = res["id"]
    vault.delete_entry(entry_id)

    ok, _ = vault.restore_entry(entry_id)
    assert ok
    ok, entries = vault.get_entries()
    assert ok and len(entries) == 1
    ok, trash = vault.list_trash()
    assert ok and trash == []


def test_purge_entry_is_permanent(vault):
    vault.setup_master_password("Master123")
    ok, res = vault.add_entry("a.com", "u1", "p1")
    entry_id = res["id"]
    vault.delete_entry(entry_id)

    ok, _ = vault.purge_entry(entry_id)
    assert ok
    ok, trash = vault.list_trash()
    assert ok and trash == []
    ok, _msg = vault.restore_entry(entry_id)
    assert not ok  # nothing left to restore


def test_empty_trash_purges_everything(vault):
    vault.setup_master_password("Master123")
    ok, r1 = vault.add_entry("a.com", "u1", "p1")
    ok, r2 = vault.add_entry("b.com", "u2", "p2")
    vault.delete_entry(r1["id"])
    vault.delete_entry(r2["id"])

    ok, res = vault.empty_trash()
    assert ok and res["purged_count"] == 2
    ok, trash = vault.list_trash()
    assert ok and trash == []


def test_search_and_categories_exclude_trashed_entries(vault):
    vault.setup_master_password("Master123")
    ok, res = vault.add_entry("findme.com", "u1", "p1", category="Email")
    vault.delete_entry(res["id"])

    ok, search_res = vault.search_entries("findme")
    assert ok and search_res == []

    ok, cats = vault.list_categories()
    assert ok and "Email" not in cats


def test_auto_purge_old_trash(tmp_path):
    import sqlite3
    from datetime import datetime, timezone, timedelta

    db_path = str(tmp_path / "vault.db")
    vault = VaultManager(db_path=db_path)
    vault.setup_master_password("Master123")
    ok, res = vault.add_entry("old.com", "u1", "p1")
    vault.delete_entry(res["id"])

    old_date = (datetime.now(timezone.utc) - timedelta(days=40)).isoformat()
    with sqlite3.connect(db_path) as conn:
        conn.execute("UPDATE vault SET deleted_at=? WHERE id=?", (old_date, res["id"]))
        conn.commit()

    ok, purge_res = vault.auto_purge_old_trash(retention_days=30)
    assert ok and purge_res["purged_count"] == 1
    ok, trash = vault.list_trash()
    assert ok and trash == []
