import json
import os
from datetime import datetime
from pathlib import Path

from tidyfolder.scanner import build_plan
from tidyfolder.organizer import execute_plan
from tidyfolder.undo import undo_last


def test_sort_then_full_undo_restores_original_state(tmp_path: Path):
    (tmp_path / "one.txt").write_text("one")
    (tmp_path / "photo.jpg").write_bytes(b"photo")
    plan = build_plan(tmp_path)
    result = execute_plan(tmp_path, plan)
    assert result["moved"] == 2
    undone = undo_last(tmp_path)
    assert undone["restored"] == 2
    assert (tmp_path / "one.txt").read_text() == "one"
    assert (tmp_path / "photo.jpg").read_bytes() == b"photo"
    assert not (tmp_path / "Documents").exists()
    assert not (tmp_path / "Images").exists()


def test_selected_undo_leaves_other_moves_available(tmp_path: Path):
    (tmp_path / "one.txt").write_text("one")
    (tmp_path / "two.txt").write_text("two")
    result = execute_plan(tmp_path, build_plan(tmp_path))
    first = next(move["original"] for move in result["moves"] if move["original"].endswith("one.txt"))
    partial = undo_last(tmp_path, selected_originals=[first])
    assert partial["restored"] == 1
    assert len(partial["pending_moves"]) == 1
    assert (tmp_path / "one.txt").is_file()
    assert (tmp_path / "Documents" / "two.txt").is_file()
    final = undo_last(tmp_path)
    assert final["restored"] == 1
    document = json.loads(Path(result["undo_log"]).read_text(encoding="utf-8"))
    assert document["undone"] is True
    assert (tmp_path / "two.txt").is_file()


def test_date_sort_undo_removes_created_year_month_folders(tmp_path: Path):
    source = tmp_path / "dated.txt"
    source.write_text("dated")
    fixed_time = datetime(2024, 2, 15).timestamp()
    os.utime(source, (fixed_time, fixed_time))

    result = execute_plan(tmp_path, build_plan(tmp_path, by_date=True))
    destination = Path(result["moves"][0]["new"])
    assert destination.parent.name == "2024 - February"

    undone = undo_last(tmp_path)
    assert undone["restored"] == 1
    assert source.is_file()
    assert not destination.parent.exists()
    assert not (tmp_path / "Documents").exists()
