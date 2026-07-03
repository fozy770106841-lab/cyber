"""
tests/test_vault_backup.py
=============================
Unit tests for core/vault_backup.py.
"""
from core.database import VaultManager
from core.vault_backup import export_vault, restore_vault


def test_vault_backup_restore_roundtrip(tmp_path):
    vault_path = str(tmp_path / "vault.db")
    vault = VaultManager(db_path=vault_path)
    vault.setup_master_password("Master123")
    vault.add_entry("a.com", "u1", "p1")

    backup_path = str(tmp_path / "backup.cmvb")
    ok, _ = export_vault(vault_path, backup_path, "BackupPW999")
    assert ok

    restored_path = str(tmp_path / "restored.db")
    ok2, err = restore_vault(backup_path, restored_path, "WrongBackupPW")
    assert not ok2

    ok3, _ = restore_vault(backup_path, restored_path, "BackupPW999")
    assert ok3

    restored_vault = VaultManager(db_path=restored_path)
    ok4, _ = restored_vault.unlock("Master123")
    assert ok4
    ok5, entries = restored_vault.get_entries()
    assert ok5 and len(entries) == 1
