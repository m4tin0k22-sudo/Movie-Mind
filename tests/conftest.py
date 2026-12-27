import io
import json
import sys
import urllib.parse
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from moviemind.database import Database  # noqa: E402
from moviemind.tmdb import TMDBClient  # noqa: E402

GENRES = {28: ("Action", "اکشن"), 27: ("Horror", "ترسناک"), 53: ("Thriller", "هیجان‌انگیز"),
          80: ("Crime", "جنایی"), 18: ("Drama", "درام"), 10749: ("Romance", "عاشقانه")}
MOVIES = {
    1: ("Night Raid", "2019-05-01", [28, 27]),
    2: ("Heat", "1995-12-15", [28, 53, 80]),
    3: ("Love Story", "2001-02-02", [10749, 18]),
    4: ("Blank", "2000-01-01", []),
}


class FakeTMDB:
    """Stands in for urlopen, using TMDB's response shapes."""

    def __init__(self):
        self.calls = []

    def __call__(self, request, timeout=None):
        url = urllib.parse.urlparse(request.full_url)
        query = dict(urllib.parse.parse_qsl(url.query))
        self.calls.append((url.path, query))
        if url.path.endswith("/search/movie"):
            wanted = query["query"].lower()
            data = {"results": [
                {"id": i, "title": t, "original_title": t, "release_date": d, "popularity": 1}
                for i, (t, d, _) in MOVIES.items() if wanted in t.lower()]}
        else:
            movie_id = int(url.path.rsplit("/", 1)[1])
            title, released, genres = MOVIES[movie_id]
            column = 1 if query["language"] == "fa-IR" else 0
            data = {"id": movie_id, "title": title, "original_title": title, "release_date": released,
                    "overview": "" if column else "Overview", "poster_path": None,
                    "genres": [{"id": g, "name": GENRES[g][column]} for g in genres]}
        return io.BytesIO(json.dumps(data).encode())


@pytest.fixture
def db(tmp_path_factory):
    database = Database(tmp_path_factory.mktemp("db") / "test.db")
    yield database
    database.close()


@pytest.fixture
def fake():
    return FakeTMDB()


@pytest.fixture
def client(db, fake):
    return TMDBClient("k" * 32, db, opener=fake, sleep=lambda s: None)
