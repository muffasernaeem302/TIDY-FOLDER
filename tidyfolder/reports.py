"""Export visible file results as CSV or JSON."""

from __future__ import annotations

import csv
import json
import textwrap
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Iterable
from xml.sax.saxutils import escape

FIELDS = ("category", "source", "destination", "file_type", "size_bytes", "modified")


def build_report_rows(rows: Iterable[tuple[str, str, str]]) -> list[dict[str, object]]:
    """Add extension, size and modification time to displayed result rows."""
    result: list[dict[str, object]] = []
    for category, source_value, destination_value in rows:
        source, destination = Path(source_value), Path(destination_value)
        actual = destination if destination.exists() else source
        try:
            stat = actual.stat()
            size: int | str = stat.st_size
            modified = datetime.fromtimestamp(stat.st_mtime).astimezone().isoformat(timespec="seconds")
        except OSError:
            size, modified = "", ""
        result.append({
            "category": category,
            "source": source_value,
            "destination": destination_value,
            "file_type": actual.suffix.lower() or "(no extension)",
            "size_bytes": size,
            "modified": modified,
        })
    return result


def _pdf_text(value: object) -> bytes:
    """Escape text for a WinAnsi encoded PDF string."""
    text = str(value).encode("cp1252", errors="replace").decode("cp1252")
    text = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    return text.encode("cp1252")


def _write_pdf(report: list[dict[str, object]], path: Path) -> None:
    """Write a compact, landscape PDF report using only the standard library."""
    headings = "Category | Original file | Sorted location | Type | Bytes | Modified"
    lines = ["TidyFolder Sort Report", f"Created: {datetime.now().astimezone().isoformat(timespec='minutes')}", headings]
    for row in report:
        text = " | ".join(str(row[key]) for key in FIELDS)
        lines.extend(textwrap.wrap(text, width=170, break_long_words=True, break_on_hyphens=False) or [""])
    page_lines = 50
    pages = [lines[index:index + page_lines] for index in range(0, len(lines), page_lines)] or [[]]

    objects: list[bytes] = [b"", b"", b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier /Encoding /WinAnsiEncoding >>"]
    page_ids = [4 + 2 * index for index in range(len(pages))]
    page_refs = " ".join(f"{page_id} 0 R" for page_id in page_ids)
    objects[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objects[1] = f"<< /Type /Pages /Kids [{page_refs}] /Count {len(pages)} >>".encode("ascii")
    for page_index, page_lines in enumerate(pages):
        page_id = 4 + 2 * page_index
        content_id = page_id + 1
        commands = [b"BT /F1 8 Tf 36 559 Td 10 TL"]
        for line in page_lines:
            commands.append(b"(" + _pdf_text(line) + b") Tj T*")
        commands.append(b"ET")
        stream = b"\n".join(commands)
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 842 595] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>".encode("ascii")
        )
        objects.append(f"<< /Length {len(stream)} >>\nstream\n".encode("ascii") + stream + b"\nendstream")

    document = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for index, obj in enumerate(objects, start=1):
        offsets.append(len(document))
        document.extend(f"{index} 0 obj\n".encode("ascii"))
        document.extend(obj)
        document.extend(b"\nendobj\n")
    xref_offset = len(document)
    document.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    document.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        document.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    document.extend(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF".encode("ascii"))
    path.write_bytes(document)


def _write_xlsx(report: list[dict[str, object]], path: Path) -> None:
    """Create an Excel workbook with inline strings and a formatted header."""
    columns = ("category", "source", "destination", "file_type", "size_bytes", "modified")
    titles = ("Category", "Original file", "Sorted location", "Type", "Size (bytes)", "Modified")
    column_letters = ("A", "B", "C", "D", "E", "F")
    xml_rows = []
    for row_number, values in enumerate([titles, *[[row[key] for key in columns] for row in report]], start=1):
        cells = []
        for letter, value in zip(column_letters, values):
            ref = f"{letter}{row_number}"
            if row_number > 1 and letter == "E" and isinstance(value, int):
                cells.append(f'<c r="{ref}"><v>{value}</v></c>')
            else:
                cells.append(f'<c r="{ref}" t="inlineStr" s="{1 if row_number == 1 else 0}"><is><t xml:space="preserve">{escape(str(value))}</t></is></c>')
        xml_rows.append(f'<row r="{row_number}">{"".join(cells)}</row>')

    worksheet = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" '
        'activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
        '<cols><col min="1" max="1" width="22" customWidth="1"/>'
        '<col min="2" max="3" width="48" customWidth="1"/>'
        '<col min="4" max="4" width="18" customWidth="1"/>'
        '<col min="5" max="5" width="15" customWidth="1"/>'
        '<col min="6" max="6" width="25" customWidth="1"/></cols>'
        f'<sheetData>{"".join(xml_rows)}</sheetData>'
        f'<autoFilter ref="A1:F{len(report) + 1}"/></worksheet>'
    )
    content_types = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                     '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                     '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                     '<Default Extension="xml" ContentType="application/xml"/>'
                     '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                     '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                     '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
                     '</Types>')
    workbook = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                '<sheets><sheet name="TidyFolder Report" sheetId="1" r:id="rId1"/></sheets></workbook>')
    root_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                 '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                 '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
                 '</Relationships>')
    workbook_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                     '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                     '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
                     '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
                     '</Relationships>')
    styles = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
              '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
              '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
              '<font><b/><color rgb="FFFFFFFF"/><sz val="11"/><name val="Calibri"/></font></fonts>'
              '<fills count="3"><fill><patternFill patternType="none"/></fill>'
              '<fill><patternFill patternType="gray125"/></fill>'
              '<fill><patternFill patternType="solid"><fgColor rgb="FF713B91"/><bgColor indexed="64"/></patternFill></fill></fills>'
              '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
              '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
              '<cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
              '<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"/></cellXfs>'
              '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')

    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("_rels/.rels", root_rels)
        archive.writestr("xl/workbook.xml", workbook)
        archive.writestr("xl/_rels/workbook.xml.rels", workbook_rels)
        archive.writestr("xl/worksheets/sheet1.xml", worksheet)
        archive.writestr("xl/styles.xml", styles)


def export_report(rows: Iterable[tuple[str, str, str]], target: Path | str) -> Path:
    """Write rows to CSV, JSON, PDF, or Excel .xlsx and return its path."""
    path = Path(target).expanduser()
    report = build_report_rows(rows)
    suffix = path.suffix.casefold()
    if suffix == ".json":
        path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    elif suffix == ".csv":
        with path.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(report)
    elif suffix == ".pdf":
        _write_pdf(report, path)
    elif suffix == ".xlsx":
        _write_xlsx(report, path)
    else:
        raise ValueError("Choose a .pdf or .xlsx report file.")
    return path.resolve()
