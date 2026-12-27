"""Data shared between the core and the interface."""
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from .cleaner import ParsedName
from .scanner import FoundFile
from .tmdb import Movie


class Status(str, Enum):
    PENDING = "Pending"
    READY = "Ready"
    REVIEW = "Needs review"
    UNKNOWN = "Unknown"
    NO_GENRES = "No genres"
    ORGANIZED = "Already organized"
    CONFLICT = "Conflict"
    IGNORED = "Ignored"
    SKIPPED = "Skipped"
    MOVED = "Moved"
    ERROR = "Error"


@dataclass
class Item:
    file: FoundFile
    parsed: ParsedName
    movie: Movie | None = None
    confidence: int = 0
    status: Status = Status.PENDING
    message: str = ""
    destination: Path | None = None
    approved: bool = False  # the user confirmed or chose this match
    subtitles: list[Path] = field(default_factory=list)  # .srt files that move with the movie
