import csv
import json

from tidyfolder.reports import export_report


def test_csv_and_json_reports_include_file_details(tmp_path):
    source = tmp_path / "memo.txt"
    source.write_text("hello")
    rows = [("Documents", str(source), str(tmp_path / "Documents" / "memo.txt"))]
    csv_path = export_report(rows, tmp_path / "report.csv")
    json_path = export_report(rows, tmp_path / "report.json")
    with csv_path.open(encoding="utf-8-sig", newline="") as stream:
        record = next(csv.DictReader(stream))
    document = json.loads(json_path.read_text(encoding="utf-8"))
    assert record["file_type"] == ".txt"
    assert record["size_bytes"] == "5"
    assert document[0]["category"] == "Documents"
