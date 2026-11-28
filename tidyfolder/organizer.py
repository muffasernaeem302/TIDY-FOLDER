"""Execute a move plan safely and record successful moves for undo."""

from __future__ import annotations

import json
import logging
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .logger_setup import get_logger
from .scanner import validate_target


def unique_path(path: Path) -> Path:
    """Return a non-existing path using the conventional numbered suffix."""
    if not path.exists():
        return path
    index = 1
    while True:
        candidate = path.with_name(f"{path.stem} ({index}){path.suffix}")
        if not candidate.exists():
            return candidate
        index += 1


def execute_plan(folder: Path | str, plan: Iterable[tuple[Path, Path, str]],
                 logger: logging.Logger | None = None) -> dict[str, object]:
    """Move planned files, continuing after per-file errors; always write undo JSON."""
    root = validate_target(folder)
    plan = list(plan)
    log = logger or get_logger(root)
    log_dir = root / ".tidyfolder_logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().astimezone().isoformat(timespec="seconds")
    log_path = log_dir / ("undo_" + datetime.now().strftime("%Y-%m-%d_%H-%M-%S-%f") + ".json")
    moved: list[dict[str, str]] = []
    created_directories: set[Path] = set()
    errors: list[dict[str, str]] = []
    skipped = 0
    for source, destination, _category in plan:
        created_parents: list[Path] = []
        try:
            if not source.exists():
                skipped += 1
                reason = "Source file no longer exists"
                errors.append({"path": str(source), "reason": reason})
                log.warning("Skipped %s: %s", source, reason)
                continue
            missing = []
            parent = destination.parent
            while parent != root and root in parent.parents and not parent.exists():
                missing.append(parent)
                parent = parent.parent
            destination.parent.mkdir(parents=True, exist_ok=True)
            created_parents = missing
            destination = unique_path(destination)
            shutil.move(str(source), str(destination))
            created_directories.update(created_parents)
            moved.append({"original": str(source), "new": str(destination)})
            log.info("Moved %s -> %s", source, destination)
        except (PermissionError, FileNotFoundError, OSError) as exc:
            for parent in created_parents:
                try:
                    parent.rmdir()
                except OSError:
                    pass
            skipped += 1
            errors.append({"path": str(source), "reason": str(exc)})
            log.exception("Could not move %s", source)

    # Remove empty year-only folders left by the previous YYYY/Month layout.
    # Only inspect a parent when this run used a combined "YYYY - Month" folder;
    # rmdir leaves any non-empty directory untouched.
    month_folder_pattern = re.compile(r"^\d{4} - [A-Za-z]+$")
    year_folder_pattern = re.compile(r"^\d{4}$")
    for _source, destination, _category in plan:
        month_folder = destination.parent
        if not month_folder_pattern.fullmatch(month_folder.name):
            continue
        try:
            for child in month_folder.parent.iterdir():
                if child.is_dir() and year_folder_pattern.fullmatch(child.name):
                    try:
                        child.rmdir()
                    except OSError:
                        pass
        except OSError:
            pass

    document = {
        "timestamp": timestamp,
        "undone": False,
        "moves": moved,
        "created_directories": sorted(str(path) for path in created_directories),
    }
    try:
        log_path.write_text(json.dumps(document, indent=2), encoding="utf-8")
    except OSError as exc:
        log.exception("Could not write undo log %s", log_path)
        errors.append({"path": str(log_path), "reason": f"Undo log could not be written: {exc}"})
    return {"moved": len(moved), "skipped": skipped, "errors": errors,
            "undo_log": log_path, "moves": moved}
