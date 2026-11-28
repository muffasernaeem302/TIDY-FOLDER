"""Command-line interface for TidyFolder."""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

from .organizer import execute_plan
from .scanner import UnsafePathError, build_plan, validate_target
from .undo import undo_last


def parser() -> argparse.ArgumentParser:
    """Create CLI argument parser."""
    result = argparse.ArgumentParser(description="Sort files into category folders safely.")
    result.add_argument("folder", type=Path, help="Folder to organize")
    action = result.add_mutually_exclusive_group()
    action.add_argument("--preview", action="store_true", help="Show planned moves only")
    action.add_argument("--sort", action="store_true", help="Move files into category folders")
    action.add_argument("--undo", action="store_true", help="Undo the most recent sort")
    result.add_argument("--by-date", action="store_true", help="Sort into combined year-month folders (for example, 2026 - January)")
    result.add_argument("--recursive", action="store_true", help="Include files in subfolders")
    result.add_argument("--yes", action="store_true", help="Skip sort confirmation")
    result.add_argument("--rules", type=Path, help="Optional keyword rules JSON file")
    result.add_argument("--exclude-dir", action="append", default=[], metavar="FOLDER",
                        help="Exclude a folder name or relative path (repeatable)")
    result.add_argument("--exclude-ext", action="append", default=[], metavar="EXT",
                        help="Exclude an extension, such as .tmp (repeatable)")
    result.add_argument("--max-files", type=int, help="Move at most this many files in one run")
    return result


def main(argv: list[str] | None = None) -> int:
    """Run CLI and return process exit code."""
    args = parser().parse_args(argv)
    try:
        root = validate_target(args.folder)
        if args.undo:
            result = undo_last(root)
            print(f"Restored {result['restored']} file(s).")
            for error in result["errors"]:
                print(f"  Error: {error['path']}: {error['reason']}")
            return 0
        plan = build_plan(root, args.recursive, args.by_date, args.rules,
                          args.exclude_dir, args.exclude_ext, args.max_files)
        counts = Counter(category for _, _, category in plan)
        if not plan:
            print("No eligible files found.")
            if args.sort:
                result = execute_plan(root, [])
                print(f"Undo log: {result['undo_log']}")
            return 0
        for source, destination, _ in plan:
            print(f"{source}  ->  {destination}")
        print("\n" + ", ".join(f"{key}: {value}" for key, value in sorted(counts.items())))
        print(f"Total: {len(plan)} file(s)")
        if not args.sort:
            print("Preview only; no files changed. Use --sort to move files.")
            return 0
        if not args.yes and input("Move these files? [y/N] ").strip().casefold() not in {"y", "yes"}:
            print("Cancelled.")
            return 0
        print("Sorting...")
        result = execute_plan(root, plan)
        print(f"Moved {result['moved']}; skipped {result['skipped']}.")
        print(f"Undo log: {result['undo_log']}")
        for error in result["errors"]:
            print(f"  Error: {error['path']}: {error['reason']}")
        return 0
    except (UnsafePathError, FileNotFoundError, ValueError, OSError) as exc:
        print(f"TidyFolder: {exc}", file=sys.stderr)
        return 2
