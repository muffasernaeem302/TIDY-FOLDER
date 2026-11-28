"""Target-folder rotating log configuration."""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path


def get_logger(folder: Path | str) -> logging.Logger:
    """Return a rotating logger writing inside the target folder."""
    log_dir = Path(folder) / ".tidyfolder_logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger(f"tidyfolder.{Path(folder).resolve()}")
    logger.setLevel(logging.INFO)
    if not any(getattr(handler, "baseFilename", "") == str((log_dir / "tidyfolder.log").resolve()) for handler in logger.handlers):
        handler = RotatingFileHandler(log_dir / "tidyfolder.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(handler)
    return logger
