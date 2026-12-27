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
_LANGUAGE_TAGS = {"fa", "fas", "per", "farsi", "persian", "en", "eng", "english", "ar", "ara",
                  "forced", "sdh", "hi", "cc", "فارسی"}


def find_subtitles(video: Path) -> list[Path]:
    """Name.srt and Name.<language>.srt next to the video. Other names are left alone."""
    base = video.stem.casefold()
    names = os.listdir(video.parent)
    other_videos = {Path(n).stem.casefold() for n in names
                    if Path(n).suffix.lower() in (".mp4", ".mkv") and n != video.name} - {base}
    found = []
    for name in sorted(names):
        path = video.parent / name
        stem = path.stem.casefold()
        if path.suffix.lower() != ".srt" or stem in other_videos:
            continue
        rest = stem[len(base):]
        tagged = (stem.startswith(base) and rest[:1] in (".", "_", "-", " ")
                  and all(t in _LANGUAGE_TAGS for t in re.split(r"[._\- ]+", rest[1:])))
        if (stem == base or tagged) and path.is_file() and not is_link(str(path)):
            found.append(path)
    return found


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
        item.destination, item.message, item.subtitles = None, "", []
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
            item.subtitles = find_subtitles(item.file.path)
            targets = [item.destination] + [folder / s.name for s in item.subtitles]
            conflict = any(_exists(t) or t.as_posix().casefold() in claimed for t in targets)
        except OSError as error:
            item.status, item.message = Status.ERROR, str(error)
            continue
        if conflict:
            item.status, item.message = Status.CONFLICT, "A file with this name is already at the destination"
        elif item.confidence < min_confidence and not item.approved:
            item.status, item.message = Status.REVIEW, "Low confidence: confirm or correct the match"
        else:
            item.status = Status.READY
            claimed.update(t.as_posix().casefold() for t in targets)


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


def _move_subtitles(item: Item) -> None:
    """The movie has moved; a subtitle that cannot follow is reported, never overwritten."""
    failed = []
    for subtitle in item.subtitles:
        try:
            _rename_no_replace(subtitle, item.destination.parent / subtitle.name)
            log.info("Moved subtitle %s", subtitle)
        except OSError as error:
            failed.append(subtitle.name)
            log.warning("Could not move subtitle %s: %s", subtitle, error)
    if failed:
        item.message = "Subtitle not moved: " + ", ".join(failed)


def save_poster(item: Item, data: bytes) -> None:
    """Write the cover as <movie name>.jpg. An existing image is kept."""
    target = item.destination.with_suffix(".jpg")
    if _exists(target):
        return
    try:
        with open(target, "xb") as handle:
            handle.write(data)
    except FileExistsError:
        pass
    except OSError as error:
        target.unlink(missing_ok=True)  # only a file this call created can be partial
        item.message = (item.message + " Cover not saved.").strip()
        log.warning("Could not save cover %s: %s", target, error)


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
        if any(_exists(t) for t in [destination] + [folder / s.name for s in item.subtitles]):
            item.status, item.message = Status.CONFLICT, "Destination already exists"
            return
        _rename_no_replace(source, destination)
        item.status, item.message = Status.MOVED, ""
        log.info("Moved %s -> %s", source, destination)
        _move_subtitles(item)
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
