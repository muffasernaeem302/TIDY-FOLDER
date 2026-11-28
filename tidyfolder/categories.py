"""File extension categories used by TidyFolder."""

from pathlib import Path

CATEGORIES: dict[str, tuple[str, ...]] = {
    "Images": (".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tiff", ".svg", ".heic", ".ico"),
    "Documents": (".pdf", ".doc", ".docx", ".txt", ".rtf", ".odt", ".md"),
    "Spreadsheets": (".xls", ".xlsx", ".csv", ".ods"),
    "Presentations": (".ppt", ".pptx", ".odp"),
    "Videos": (".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm"),
    "Audio": (".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a"),
    "Archives": (".zip", ".rar", ".7z", ".tar", ".gz", ".bz2"),
    "Programs": (".exe", ".msi", ".bat", ".cmd"),
    "Code": (".py", ".js", ".html", ".css", ".java", ".cpp", ".c", ".cs", ".json", ".xml", ".sql", ".ts"),
    "Others": (),
}
EXTENSION_TO_CATEGORY: dict[str, str] = {
    extension: category for category, extensions in CATEGORIES.items() for extension in extensions
}


def category_for(path: Path | str) -> str:
    """Return the category for a path, matching extensions case-insensitively."""
    return EXTENSION_TO_CATEGORY.get(Path(path).suffix.lower(), "Others")
