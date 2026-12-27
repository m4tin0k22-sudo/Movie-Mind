"""Per-user data locations and logging."""
import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path


def data_dir() -> Path:
    base = os.environ.get("MOVIEMIND_HOME")
    if not base:
        root = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
        base = os.path.join(root, "MovieMind")
    path = Path(base)
    path.mkdir(parents=True, exist_ok=True)
    return path


def setup_logging() -> Path:
    log_file = data_dir() / "moviemind.log"
    handler = RotatingFileHandler(log_file, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)
    return log_file
