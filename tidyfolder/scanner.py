"""Folder validation and move-plan construction."""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .categories import CATEGORIES, category_for

LOG_DIR = ".tidyfolder_logs"
SKIP_NAMES = {"desktop.ini", "thumbs.db"}
TEMP_SUFFIXES = (".tmp", ".crdownload", ".part")


class UnsafePathError(ValueError):
    """Raised when a folder is unsafe to organize."""


def validate_target(folder: Path | str) -> Path:
    """Resolve and validate an existing non-critical directory."""
    path = Path(folder).expanduser()
    try:
        path = path.resolve(strict=True)
    except OSError as exc:
        raise UnsafePathError(f"Folder does not exist or cannot be accessed: {folder}") from exc
    if not path.is_dir():
        raise UnsafePathError(f"Path is not a directory: {path}")
    if path.parent == path:
        raise UnsafePathError("A drive root or filesystem root cannot be organized.")
    parts = {part.casefold() for part in path.parts}
    if parts.intersection({"windows", "system32", "program files", "program files (x86)"}):
        raise UnsafePathError(f"Refusing to organize a critical system folder: {path}")
    return path


def _is_hidden_or_system(path: Path) -> bool:
    if path.name.startswith("."):
        return True
    try:
        attrs = getattr(path.stat(), "st_file_attributes", 0)
        return bool(attrs & (2 | 4))  # FILE_ATTRIBUTE_HIDDEN | FILE_ATTRIBUTE_SYSTEM
    except OSError:
        return False


def _rules_for(rules_path: Path | str | None) -> list[tuple[str, str]]:
    if rules_path is None:
        rules_path = Path(__file__).resolve().parent.parent / "rules.json"
    if not Path(rules_path).is_file():
        return []
    try:
        data = json.loads(Path(rules_path).read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return [(str(k).casefold(), str(v).strip("/\\")) for k, v in data.items() if k and v]
    except (OSError, json.JSONDecodeError):
        return []
    return []


def build_plan(folder: Path | str, recursive: bool = False, by_date: bool = False,
               rules_path: Path | str | None = None,
               exclude_dirs: Iterable[str] = (),
               exclude_extensions: Iterable[str] = (),
               max_files: int | None = None) -> list[tuple[Path, Path, str]]:
    """Build (source, destination, category) entries without changing disk."""
    root = validate_target(folder)
    rules = _rules_for(rules_path)
    category_names = set(CATEGORIES)
    excluded_dirs = {str(value).replace("\\", "/").strip("/").casefold() for value in exclude_dirs if str(value).strip("/\\")}
    excluded_extensions = {("." + str(value).lstrip(".")).casefold() for value in exclude_extensions if str(value).strip(".")}
    if max_files is not None and max_files < 1:
        raise ValueError("Maximum files must be at least 1.")
    candidates: Iterable[Path]
    if recursive:
        found: list[Path] = []
        for current, dirs, files in os.walk(root):
            dirs.sort(key=str.casefold)
            current_path = Path(current)
            kept_dirs = []
            for dirname in dirs:
                candidate = current_path / dirname
                relative = candidate.relative_to(root).as_posix().casefold()
                if (dirname.casefold() not in category_names and dirname != LOG_DIR
                        and not dirname.startswith(".")
                        and dirname.casefold() not in excluded_dirs
                        and relative not in excluded_dirs):
                    kept_dirs.append(dirname)
            dirs[:] = kept_dirs
            found.extend(current_path / name for name in sorted(files, key=str.casefold))
        candidates = found
    else:
        candidates = sorted(root.iterdir(), key=lambda item: item.name.casefold())
    plan: list[tuple[Path, Path, str]] = []
    for source in candidates:
        try:
            if not source.is_file() or _is_hidden_or_system(source):
                continue
        except OSError:
            continue
        name = source.name
        lower = name.casefold()
        if lower in SKIP_NAMES or name.startswith("~$") or source.suffix.lower() in TEMP_SUFFIXES or source.suffix.lower() == ".lnk":
            continue
        if source.suffix.casefold() in excluded_extensions:
            continue
        if source.parent == root and source.name == LOG_DIR:
            continue
        category = category_for(source)
        subfolder = ""
        for keyword, destination in rules:
            if keyword in lower:
                pieces = [p for p in Path(destination).parts if p not in (".", "..", "")]
                if pieces:
                    category, subfolder = "Documents", str(Path(*pieces))
                break
        if by_date:
            modified = datetime.fromtimestamp(source.stat().st_mtime)
            # Keep year and month together in one folder (for example, "2026 - January").
            date_folder = modified.strftime("%Y - %B")
            subfolder = str(Path(subfolder) / date_folder) if subfolder else date_folder
        destination = root / category / subfolder / name
        if source.resolve() == destination.resolve():
            continue
        plan.append((source, destination, category))
    if max_files is not None:
        plan = plan[:max_files]
    return plan
