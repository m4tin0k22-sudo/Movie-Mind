"""CSV export (UTF-8 with BOM so Excel shows Persian correctly)."""
import csv
from pathlib import Path

from .models import Item

HEADERS = ["Original filename", "Original path", "Title", "Original title", "Year", "Genres",
           "Destination", "Confidence", "Status", "Note", "TMDB ID", "Subtitles"]


def _safe(value) -> str:
    """Stop spreadsheet programs from running a cell as a formula."""
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


def export_csv(items: list[Item], path: Path | str) -> None:
    with open(path, "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle)
        writer.writerow(HEADERS)
        for i in items:
            m = i.movie
            writer.writerow([_safe(v) for v in (
                i.file.path.name, i.file.path, m.title if m else "", m.original_title if m else "",
                m.year if m else "", ", ".join(m.genres_en) if m else "", i.destination or "",
                f"{i.confidence}%" if m else "", i.status.value, i.message, m.id if m else "", ", ".join(s.name for s in i.subtitles))])
