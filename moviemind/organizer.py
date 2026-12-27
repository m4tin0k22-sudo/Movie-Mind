"""Plan and perform moves. Never copies, never overwrites, never leaves the drive."""
import errno
import logging
import os
import re
from pathlib import Path

from .models import Item, Status
from .scanner import is_link, path_key

log = logging.getLogger(__name__)
SEPARATOR = " + "
MIN_SCORE_UNKNOWN = 40


def folder_name(genres: list[str], order: list[str] | None = None) -> str:
    """All genres, ordered alphabetically by their English name."""
    pairs = zip(order or genres, genres)
    names = []
    for _, name in sorted(pairs, key=lambda p: p[0].casefold()):
        safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", name).strip(" .")
        if safe and safe not in names:
            names.append(safe)
    return SEPARATOR.join(names)


def _exists(destination: Path) -> bool:
    """Case-insensitive existence check, matching Windows behaviour everywhere."""
    try:
        wanted = destination.name.casefold()
        return any(n.casefold() == wanted for n in os.listdir(destination.parent))
    except FileNotFoundError:
        return False


def plan(items: list[Item], folder_language: str, min_confidence: int) -> None:
    """Set destination and status for every identified item. Touches no files."""
    claimed: set[str] = set()
    for item in items:
        if item.status in (Status.MOVED, Status.SKIPPED, Status.IGNORED, Status.ERROR, Status.UNKNOWN):
            continue
        item.destination, item.message = None, ""
        movie = item.movie
        if movie is None:
            item.status = Status.UNKNOWN
            continue
        if not movie.genres_en:
            item.status, item.message = Status.NO_GENRES, "TMDB lists no genres for this movie"
            continue
        names = movie.genres_local if folder_language == "fa" else movie.genres_en
        folder = item.file.root / folder_name(names, movie.genres_en)
        item.destination = folder / item.file.path.name
        if path_key(item.file.path) == path_key(item.destination):
            item.status = Status.ORGANIZED
            continue
        try:
            conflict = _exists(item.destination) or item.destination.as_posix().casefold() in claimed
        except OSError as error:
            item.status, item.message = Status.ERROR, str(error)
            continue
        if conflict:
            item.status, item.message = Status.CONFLICT, "A file with this name is already at the destination"
        elif item.confidence < min_confidence and not item.approved:
            item.status, item.message = Status.REVIEW, "Low confidence: confirm or correct the match"
        else:
            item.status = Status.READY
            claimed.add(item.destination.as_posix().casefold())


def _rename_no_replace(source: Path, destination: Path) -> None:
    if os.name == "nt":
        os.rename(source, destination)  # Windows: fails if target exists or is on another volume
        return
    try:
        os.link(source, destination)  # atomic "fail if exists" (development platforms)
    except OSError as error:
        if error.errno not in (errno.EPERM, errno.ENOTSUP, errno.ENOSYS):
            raise
        if os.path.lexists(destination):
            raise FileExistsError(errno.EEXIST, "File exists", str(destination)) from None
        os.rename(source, destination)
        return
    try:
        os.unlink(source)
    except OSError:
        os.unlink(destination)  # keep a single name for the file
        raise


def move(item: Item) -> None:
    """Move one READY item and record the outcome on it."""
    if item.status != Status.READY or item.destination is None:
        return
    source, destination = item.file.path, item.destination
    try:
        info = source.stat()
        if (info.st_size, info.st_mtime_ns) != (item.file.size, item.file.mtime_ns):
            item.status, item.message = Status.SKIPPED, "File changed since the scan (still downloading?)"
            return
        folder = destination.parent
        if os.path.lexists(folder) and is_link(str(folder)):
            item.status, item.message = Status.SKIPPED, "Destination folder is a link or junction"
            return
        folder.mkdir(exist_ok=True)
        if _exists(destination):
            item.status, item.message = Status.CONFLICT, "Destination already exists"
            return
        _rename_no_replace(source, destination)
        item.status, item.message = Status.MOVED, ""
        log.info("Moved %s -> %s", source, destination)
    except FileExistsError:
        item.status, item.message = Status.CONFLICT, "Destination already exists"
    except FileNotFoundError:
        item.status = Status.ERROR
        item.message = ("Destination path is too long or unavailable" if source.exists()
                        else "Source file no longer exists")
    except PermissionError:
        item.status, item.message = Status.ERROR, "Permission denied, or the file is open in another program"
    except OSError as error:
        other_drive = error.errno == errno.EXDEV or getattr(error, "winerror", None) == 17
        item.status = Status.ERROR
        item.message = "Destination is on another drive; not copied" if other_drive else str(error)
    if item.status == Status.ERROR:
        log.error("Could not move %s: %s", source, item.message)
