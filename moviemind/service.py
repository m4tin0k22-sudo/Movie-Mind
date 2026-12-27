"""Identification pipeline: filename -> search -> details."""
import logging

from .cleaner import clean_filename
from .database import Database
from .matcher import best_match
from .models import Item, Status
from .organizer import MIN_SCORE_UNKNOWN
from .scanner import FoundFile, path_key
from .tmdb import AuthError, TMDBClient, TMDBError

log = logging.getLogger(__name__)


def new_item(file: FoundFile) -> Item:
    return Item(file, clean_filename(file.path.name))


def identify(item: Item, client: TMDBClient, db: Database, language: str) -> Item:
    """Fill in item.movie. Only AuthError propagates: it affects every file."""
    item.movie, item.confidence, item.message, item.approved = None, 0, "", False
    item.destination, item.status = None, Status.PENDING
    ignored, chosen = db.decision(path_key(item.file.path))
    if ignored:
        item.status = Status.IGNORED
        return item
    try:
        if chosen:
            item.movie, item.confidence, item.approved = client.movie(chosen, language), 100, True
            return item
        if item.parsed.is_episode or not item.parsed.title:
            item.status = Status.UNKNOWN
            item.message = "Looks like a TV episode" if item.parsed.is_episode else "No title in filename"
            return item
        results = client.search(item.parsed.title, item.parsed.year)
        if not results and item.parsed.year:
            results = client.search(item.parsed.title)
        result, score = best_match(item.parsed, results)
        if result is None or score < MIN_SCORE_UNKNOWN:
            item.status, item.message = Status.UNKNOWN, "No reliable TMDB match"
            return item
        item.movie, item.confidence = client.movie(result["id"], language), score
    except AuthError:
        raise
    except TMDBError as error:
        item.status, item.message = Status.ERROR, str(error)
    except (KeyError, TypeError, ValueError):
        log.exception("Unexpected TMDB data for %s", item.file.path)
        item.status, item.message = Status.ERROR, "Unexpected data from TMDB"
    return item
