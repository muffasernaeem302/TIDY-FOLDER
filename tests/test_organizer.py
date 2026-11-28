from pathlib import Path

from tidyfolder.organizer import execute_plan


def test_duplicate_renamed_and_successful_move(tmp_path: Path):
    source = tmp_path / "report.txt"
    source.write_text("incoming")
    dest = tmp_path / "Documents" / "report.txt"
    dest.parent.mkdir()
    dest.write_text("existing")
    result = execute_plan(tmp_path, [(source, dest, "Documents")])
    assert result["moved"] == 1
    assert result["moves"][0]["original"] == str(source)
    assert result["moves"][0]["new"].endswith("report (1).txt")
    assert dest.read_text() == "existing"
    assert (dest.parent / "report (1).txt").read_text() == "incoming"
    assert Path(result["undo_log"]).is_file()


def test_missing_source_is_skipped(tmp_path: Path):
    missing = tmp_path / "gone.txt"
    result = execute_plan(tmp_path, [(missing, tmp_path / "Documents" / missing.name, "Documents")])
    assert result["moved"] == 0
    assert result["skipped"] == 1
    assert result["errors"]
