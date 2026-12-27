"""Background threads. Nothing here touches widgets."""
import hashlib
import logging
import os
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from .. import organizer
from ..models import Status
from ..paths import data_dir
from ..scanner import path_key, scan
from ..service import identify, new_item
from ..tmdb import TMDBError

log = logging.getLogger(__name__)


def poster_file(poster_path: str) -> Path:
    folder = data_dir() / "posters"
    folder.mkdir(exist_ok=True)
    return folder / (hashlib.sha1(poster_path.encode()).hexdigest() + ".jpg")


class Worker(QThread):
    progress = Signal(int, int)
    item_ready = Signal(object)
    result = Signal(object)
    failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.cancel = threading.Event()

    def run(self):
        try:
            self.result.emit(self.work())
        except Exception as error:  # surface every failure instead of dying silently
            log.exception("Background task failed")
            self.failed.emit(str(error))

    def work(self):
        raise NotImplementedError


class IdentifyWorker(Worker):
    """Scan folders (or re-check given items) and look each file up on TMDB."""

    def __init__(self, client, db, language, roots=None, items=None, recursive=True, parent=None):
        super().__init__(parent)
        self.client, self.db, self.language = client, db, language
        self.roots, self.items, self.recursive = roots, items, recursive
        client.cancel = self.cancel

    def _one(self, item):
        if self.cancel.is_set():
            return item
        identify(item, self.client, self.db, self.language)
        poster = item.movie.poster_path if item.movie else None
        if poster and not poster_file(poster).exists():
            try:
                partial = poster_file(poster).with_suffix(f".{threading.get_ident()}.tmp")
                partial.write_bytes(self.client.poster(poster))
                os.replace(partial, poster_file(poster))
            except (TMDBError, OSError) as error:
                log.warning("Poster unavailable: %s", error)
        return item

    def work(self):
        errors = []
        items = self.items
        if items is None:
            found, errors = scan(self.roots, self.recursive, self.cancel.is_set)
            items = [new_item(f) for f in found]
            for item in items:
                self.item_ready.emit(item)
        self.progress.emit(0, len(items))
        pool = ThreadPoolExecutor(max_workers=4)
        try:
            futures = [pool.submit(self._one, item) for item in items]
            for done, future in enumerate(as_completed(futures), 1):
                if self.cancel.is_set():
                    break
                self.item_ready.emit(future.result())
                self.progress.emit(done, len(items))
        finally:
            pool.shutdown(wait=True, cancel_futures=True)
        return errors


class MoveWorker(Worker):
    def __init__(self, items, db, client, parent=None):
        super().__init__(parent)
        self.items, self.db, self.client = items, db, client
        client.cancel = self.cancel

    def work(self):
        total = len(self.items)
        self.progress.emit(0, total)
        for done, item in enumerate(self.items, 1):
            if self.cancel.is_set():
                break
            old = path_key(item.file.path)
            organizer.move(item)
            if item.status == Status.MOVED:
                self.db.move_decision(old, path_key(item.destination))
                self._cover(item)
            self.item_ready.emit(item)
            self.progress.emit(done, total)
        return None

    def _cover(self, item):
        if not item.movie or not item.movie.poster_path:
            return
        try:
            organizer.save_poster(item, self.client.poster(item.movie.poster_path, "w500"))
        except (TMDBError, OSError) as error:
            item.message = (item.message + " Cover not downloaded.").strip()
            log.warning("Cover unavailable for %s: %s", item.destination, error)


class CallWorker(Worker):
    """Run one blocking call (key validation, manual search)."""

    def __init__(self, function, parent=None):
        super().__init__(parent)
        self.function = function

    def work(self):
        return self.function()
