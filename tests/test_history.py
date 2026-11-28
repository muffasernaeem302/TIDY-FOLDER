from pathlib import Path

from tidyfolder.history import read_history
from tidyfolder.organizer import execute_plan
from tidyfolder.scanner import build_plan
from tidyfolder.undo import undo_last


def test_history_reviews_run_and_undo_status(tmp_path: Path):
    (tmp_path / "one.txt").write_text("one")
    (tmp_path / "two.jpg").write_text("two")
    result = execute_plan(tmp_path, build_plan(tmp_path))
    history = read_history(tmp_path)
    assert len(history) == 1
    assert history[0]["moved"] == 2
    assert history[0]["status"] == "Available to undo"

    original = result["moves"][0]["original"]
    undo_last(tmp_path, selected_originals=[original])
    assert read_history(tmp_path)[0]["status"] == "Partially undone"

    undo_last(tmp_path)
    assert read_history(tmp_path)[0]["status"] == "Undone"


def test_can_undo_an_older_sort_without_undoing_the_latest(tmp_path: Path):
    older_source = tmp_path / "older.txt"
    older_source.write_text("older")
    older = execute_plan(tmp_path, build_plan(tmp_path))

    latest_source = tmp_path / "latest.jpg"
    latest_source.write_text("latest")
    latest = execute_plan(tmp_path, build_plan(tmp_path))

    result = undo_last(tmp_path, log_path=older["undo_log"])

    assert result["restored"] == 1
    assert older_source.is_file()
    assert not Path(older["moves"][0]["new"]).exists()
    assert Path(latest["moves"][0]["new"]).is_file()
    assert read_history(tmp_path)[0]["log_path"] == latest["undo_log"]


def test_can_undo_one_file_from_a_selected_history_run(tmp_path: Path):
    (tmp_path / "first.txt").write_text("first")
    (tmp_path / "second.jpg").write_text("second")
    older = execute_plan(tmp_path, build_plan(tmp_path))
    selected = older["moves"][0]
    other = older["moves"][1]

    result = undo_last(tmp_path, log_path=older["undo_log"],
                       selected_originals=[selected["original"]])

    assert result["restored"] == 1
    assert Path(selected["original"]).is_file()
    assert Path(other["new"]).is_file()
    history = read_history(tmp_path)[0]
    assert history["status"] == "Partially undone"
