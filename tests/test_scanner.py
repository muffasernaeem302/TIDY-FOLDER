from pathlib import Path

from tidyfolder.scanner import build_plan, validate_target, UnsafePathError
import pytest


def test_scanner_skips_hidden_temp_system_and_shortcut(tmp_path: Path):
    for name in ("ok.txt", ".hidden.txt", "~$lock.docx", "x.tmp", "x.crdownload", "x.part", "desktop.ini", "Thumbs.db", "link.lnk"):
        (tmp_path / name).write_text("x")
    plan = build_plan(tmp_path)
    assert [item[0].name for item in plan] == ["ok.txt"]


def test_recursive_skips_category_folders(tmp_path: Path):
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "a.txt").write_text("a")
    (tmp_path / "Documents").mkdir()
    (tmp_path / "Documents" / "prior.txt").write_text("p")
    assert [x[0].name for x in build_plan(tmp_path, recursive=True)] == ["a.txt"]


def test_safety_limits_exclude_folder_types_and_cap_count(tmp_path: Path):
    (tmp_path / "keep").mkdir()
    (tmp_path / "keep" / "a.txt").write_text("a")
    (tmp_path / "keep" / "b.pdf").write_text("b")
    (tmp_path / "skip").mkdir()
    (tmp_path / "skip" / "c.txt").write_text("c")
    plan = build_plan(tmp_path, recursive=True, exclude_dirs=["skip"],
                      exclude_extensions=[".pdf"], max_files=1)
    assert len(plan) == 1
    assert plan[0][0].name == "a.txt"


def test_refuses_root_and_critical_paths(monkeypatch, tmp_path: Path):
    with pytest.raises(UnsafePathError):
        validate_target(Path(tmp_path.anchor))
    fake = tmp_path / "Windows" / "System32"
    fake.mkdir(parents=True)
    with pytest.raises(UnsafePathError):
        validate_target(fake)
