"""Recursive discovery of MP4/MKV files inside user-selected folders only."""
import logging
import os
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

log = logging.getLogger(__name__)
EXTENSIONS = {".mp4", ".mkv"}
_MOUNT_POINT_TAG = 0xA0000003  # Windows junction / volume mount point


@dataclass(frozen=True)
class FoundFile:
    path: Path
    root: Path
    size: int
    mtime_ns: int


def path_key(path: os.PathLike | str) -> str:
    return os.path.normcase(os.path.abspath(path))


def is_link(path: str) -> bool:
    """Symlinks and junctions can lead outside the selected folder, or to another drive."""
    try:
        info = os.lstat(path)
    except OSError:
        return True
    return stat.S_ISLNK(info.st_mode) or getattr(info, "st_reparse_tag", 0) == _MOUNT_POINT_TAG


def is_drive_root(path: os.PathLike | str) -> bool:
    absolute = Path(os.path.abspath(path))
    return absolute == absolute.parent


def scan(roots: Iterable[os.PathLike | str], recursive: bool = True,
         cancelled: Callable[[], bool] = lambda: False) -> tuple[list[FoundFile], list[str]]:
    found: dict[str, FoundFile] = {}
    errors: list[str] = []
    # Deepest roots first, so nested selections assign each file to its nearest root.
    ordered = sorted({path_key(r): Path(os.path.abspath(r)) for r in roots}.values(),
                     key=lambda p: len(p.parts), reverse=True)

    def on_error(error: OSError) -> None:
        errors.append(f"{error.filename}: {error.strerror}")
        log.warning("Cannot read %s: %s", error.filename, error.strerror)

    for root in ordered:
        if not root.is_dir():
            errors.append(f"{root}: folder not found or not accessible")
            continue
        for current, dirs, files in os.walk(root, onerror=on_error):
            if cancelled():
                return list(found.values()), errors
            dirs[:] = sorted(d for d in dirs if recursive and not d.startswith("$")
                             and d != "System Volume Information"
                             and not is_link(os.path.join(current, d)))
            for name in sorted(files):
                path = Path(current) / name
                key = path_key(path)
                if path.suffix.lower() not in EXTENSIONS or key in found or is_link(str(path)):
                    continue
                try:
                    info = path.stat()
                except OSError as error:
                    on_error(error)
                    continue
                found[key] = FoundFile(path, root, info.st_size, info.st_mtime_ns)
    return sorted(found.values(), key=lambda f: str(f.path).casefold()), errors
