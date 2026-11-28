"""Read-only review of recorded sort and undo history."""

from __future__ import annotations

import json
from pathlib import Path

from .scanner import LOG_DIR, validate_target


def read_history(folder: Path | str) -> list[dict[str, object]]:
    """Return sort runs newest first, including completed and partial undos."""
    root = validate_target(folder)
    log_dir = root / LOG_DIR
    if not log_dir.is_dir():
        return []
    history: list[dict[str, object]] = []
    for log_path in sorted(log_dir.glob("undo_*.json"), key=lambda item: item.name, reverse=True):
        try:
            document = json.loads(log_path.read_text(encoding="utf-8"))
            moves = document.get("moves", [])
            restored = set(document.get("restored", []))
            undone = bool(document.get("undone", False))
            status = "Undone" if undone else ("Partially undone" if restored else "Available to undo")
            history.append({
                "log_path": log_path,
                "timestamp": str(document.get("timestamp", log_path.stem.removeprefix("undo_"))),
                "moved": len(moves),
                "restored": len(restored),
                "status": status,
                "moves": moves,
                "restored_paths": restored,
            })
        except (OSError, json.JSONDecodeError, AttributeError, TypeError):
            continue
    return history
