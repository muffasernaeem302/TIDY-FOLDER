"""Undo the most recent organization run or a specified run."""

from __future__ import annotations

import json
import logging
import os
import calendar
import re
import shutil
from datetime import datetime
from pathlib import Path

from .logger_setup import get_logger
from .organizer import unique_path
from .scanner import LOG_DIR, validate_target


def latest_log(folder: Path | str) -> Path | None:
    """Find the most recent undo log not already marked undone."""
    root = validate_target(folder)
    candidates = sorted((root / LOG_DIR).glob("undo_*.json"), reverse=True)
    for candidate in candidates:
        try:
            if not json.loads(candidate.read_text(encoding="utf-8")).get("undone", False):
                return candidate
        except (OSError, json.JSONDecodeError):
            continue
    return None


def undo_last(folder: Path | str, log_path: Path | str | None = None,
              logger: logging.Logger | None = None,
              selected_originals: list[str] | None = None) -> dict[str, object]:
    """Restore all pending files, or selected originals, from an undo log."""
    root = validate_target(folder)
    log = logger or get_logger(root)
    selected_log = Path(log_path) if log_path else latest_log(root)
    if selected_log is None or not selected_log.is_file():
        raise FileNotFoundError("No undo log was found.")
    data = json.loads(selected_log.read_text(encoding="utf-8"))
    if data.get("undone"):
        raise ValueError("This sort has already been undone.")
    errors: list[dict[str, str]] = []
    restored = 0
    restored_moves: list[dict[str, str]] = []
    previously_restored = set(data.get("restored", []))
    selected_paths = {os.path.normcase(value) for value in selected_originals} if selected_originals is not None else None
    available = [move for move in data.get("moves", [])
                 if move.get("original") not in previously_restored
                 and (selected_paths is None or os.path.normcase(move.get("original", "")) in selected_paths)]
    if selected_originals is not None and not available:
        raise ValueError("None of the selected files are pending in the latest undo log.")
    for move in reversed(available):
        source = Path(move["new"])
        original = Path(move["original"])
        try:
            if not source.exists():
                raise FileNotFoundError(f"Moved file is missing: {source}")
            original.parent.mkdir(parents=True, exist_ok=True)
            target = unique_path(original)
            shutil.move(str(source), str(target))
            restored += 1
            restored_moves.append({"original": str(source), "new": str(target)})
            previously_restored.add(move["original"])
            log.info("Restored %s -> %s", source, target)
        except (PermissionError, FileNotFoundError, OSError) as exc:
            errors.append({"path": str(source), "reason": str(exc)})
            log.exception("Could not undo %s", source)
    data["restored"] = sorted(previously_restored)
    data["undone"] = len(previously_restored) == len(data.get("moves", []))
    pending_moves = [move for move in data.get("moves", [])
                     if move.get("original") not in previously_restored]
    data["undo_timestamp"] = datetime.now().astimezone().isoformat(timespec="seconds")
    selected_log.write_text(json.dumps(data, indent=2), encoding="utf-8")
    # Remove only directories the matching sort recorded as newly created.
    # rmdir ensures a directory with any remaining/user files is preserved.
    created_directories = data.get("created_directories")
    if created_directories is None:
        # Older undo logs predate directory tracking. Infer only TidyFolder's
        # known category/date folder names for those logs.
        categories = {"Images", "Documents", "Spreadsheets", "Presentations", "Videos",
                      "Audio", "Archives", "Programs", "Code", "Others"}
        months = set(calendar.month_name[1:])
        inferred: set[Path] = set()
        for move in data.get("moves", []):
            current = Path(move.get("new", "")).parent
            while current != root and root in current.parents:
                if (current.name in categories or current.name in months
                        or re.fullmatch(r"\d{4}", current.name)
                        or re.fullmatch(r"\d{4} - [A-Za-z]+", current.name)):
                    inferred.add(current)
                current = current.parent
        created_directories = [str(path) for path in inferred]
    for value in sorted(created_directories, key=lambda item: len(Path(item).parts), reverse=True):
        path = Path(value)
        try:
            path.resolve().relative_to(root.resolve())
            if path.is_symlink():
                continue
            path.rmdir()
        except (OSError, ValueError):
            pass
    return {"restored": restored, "errors": errors, "undo_log": selected_log,
            "moves": restored_moves, "pending_moves": pending_moves}
