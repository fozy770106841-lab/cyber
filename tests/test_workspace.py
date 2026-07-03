"""
tests/test_workspace.py
==========================
Unit tests for core/workspace.py (the in-app file workspace).
"""
import os

import pytest

from core import workspace as ws


@pytest.fixture
def isolated_workspace(tmp_path, monkeypatch):
    """Points the workspace module at a temp directory instead of the real ~/.ciphermaster_pro/workspace."""
    fake_root = str(tmp_path / "workspace")
    monkeypatch.setattr(ws, "WORKSPACE_ROOT", fake_root)
    ws.ensure_workspace()
    return fake_root


def test_ensure_workspace_creates_all_categories(isolated_workspace):
    for cat in ws.CATEGORIES:
        assert os.path.isdir(os.path.join(isolated_workspace, cat))


def test_import_file_copies_into_originals(tmp_path, isolated_workspace):
    src = tmp_path / "doc.txt"
    src.write_text("hello workspace")

    ok, res = ws.import_file(str(src))
    assert ok
    assert os.path.exists(res["path"])
    assert res["path"].startswith(isolated_workspace)
    assert open(res["path"]).read() == "hello workspace"


def test_import_file_missing_source_fails(isolated_workspace):
    ok, err = ws.import_file("/no/such/file.txt")
    assert not ok


def test_import_folder_preserves_structure(tmp_path, isolated_workspace):
    folder = tmp_path / "myproject"
    (folder / "sub").mkdir(parents=True)
    (folder / "a.txt").write_text("A")
    (folder / "sub" / "b.txt").write_text("B")

    ok, res = ws.import_folder(str(folder))
    assert ok
    assert os.path.isfile(os.path.join(res["path"], "a.txt"))
    assert os.path.isfile(os.path.join(res["path"], "sub", "b.txt"))


def test_list_files_reflects_imports(tmp_path, isolated_workspace):
    src = tmp_path / "doc.txt"
    src.write_text("content")
    ws.import_file(str(src))

    ok, files = ws.list_files("originals")
    assert ok
    assert len(files) == 1
    assert files[0]["name"] == "doc.txt"


def test_output_path_avoids_collisions(isolated_workspace):
    p1 = ws.output_path("encrypted", "result.cmpf")
    open(p1, "w").close()  # simulate the first file actually being created
    p2 = ws.output_path("encrypted", "result.cmpf")
    assert p1 != p2  # second call must dodge the collision


def test_delete_file_removes_it(tmp_path, isolated_workspace):
    src = tmp_path / "doc.txt"
    src.write_text("x")
    ok, res = ws.import_file(str(src))
    assert ok

    ok2, _ = ws.delete_file(res["path"])
    assert ok2
    assert not os.path.exists(res["path"])


def test_delete_file_refuses_outside_workspace(tmp_path, isolated_workspace):
    outside = tmp_path / "outside.txt"
    outside.write_text("should not be deletable")

    ok, err = ws.delete_file(str(outside))
    assert not ok
    assert outside.exists()  # must NOT have been deleted


def test_rename_file(tmp_path, isolated_workspace):
    src = tmp_path / "doc.txt"
    src.write_text("x")
    ok, res = ws.import_file(str(src))

    ok2, res2 = ws.rename_file(res["path"], "renamed.txt")
    assert ok2
    assert os.path.basename(res2["path"]) == "renamed.txt"
    assert not os.path.exists(res["path"])


def test_export_file_copies_out(tmp_path, isolated_workspace):
    src = tmp_path / "doc.txt"
    src.write_text("export me")
    ok, res = ws.import_file(str(src))

    dest = str(tmp_path / "exported_copy.txt")
    ok2, res2 = ws.export_file(res["path"], dest)
    assert ok2
    assert open(dest).read() == "export me"


def test_unknown_category_raises_via_value_error(isolated_workspace):
    with pytest.raises(ValueError):
        ws.get_category_dir("not_a_real_category")
