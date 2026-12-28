"""Small TMDB v3 client with caching, retries and Persian -> English fallback."""
import http.client
import json
import logging
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

from .database import Database

log = logging.getLogger(__name__)
API = "https://api.themoviedb.org/3"
IMAGES = "https://image.tmdb.org/t/p"
_ARABIC_SCRIPT = re.compile(r"[\u0600-\u06FF]")


class TMDBError(Exception):
    pass


class AuthError(TMDBError):
    pass


class NetworkError(TMDBError):
    pass


@dataclass
class Movie:
    id: int
    title: str
    original_title: str
    english_title: str
    year: int | None
    overview: str
    poster_path: str | None
    genres_en: list[str] = field(default_factory=list)
    genres_local: list[str] = field(default_factory=list)  # same order as genres_en


def _year(release_date: str | None) -> int | None:
    return int(release_date[:4]) if release_date and release_date[:4].isdigit() else None


class TMDBClient:
    def __init__(self, api_key: str, db: Database, opener=urllib.request.urlopen,
                 sleep=time.sleep, retries: int = 3):
        self.api_key = api_key.strip()
        self.db = db
        self._open = opener
        self._sleep = sleep
        self.retries = retries
        self.cancel = threading.Event()
        self._lock = threading.Lock()
        self._next_slot = 0.0

    def _request(self, path: str, params: dict) -> dict:
        if not self.api_key:
            raise AuthError("No TMDB API key is configured. Add it in Settings.")
        headers = {"Accept": "application/json", "User-Agent": "MovieMind/1.0"}
        query = dict(params)
        if len(self.api_key) > 40:  # v4 "API Read Access Token"
            headers["Authorization"] = f"Bearer {self.api_key}"
        else:
            query["api_key"] = self.api_key
        url = f"{API}{path}?{urllib.parse.urlencode(query)}"
        for attempt in range(self.retries + 1):
            with self._lock:  # gentle client-side pacing, about 20 requests per second
                wait = self._next_slot - time.monotonic()
                if wait > 0:
                    self._sleep(wait)
                self._next_slot = time.monotonic() + 0.05
            delay = 2.0 ** attempt
            try:
                with self._open(urllib.request.Request(url, headers=headers), timeout=15) as response:
                    return json.loads(response.read().decode("utf-8"))
            except urllib.error.HTTPError as error:
                if error.code in (401, 403):
                    raise AuthError(f"TMDB rejected the request (HTTP {error.code}). Check the API key.") from None
                if error.code != 429 and error.code < 500:
                    raise TMDBError(f"TMDB returned HTTP {error.code}.") from None
                retry_after = error.headers.get("Retry-After") if error.headers else None
                if retry_after and retry_after.isdigit():
                    delay = min(int(retry_after), 30)
                failure: TMDBError = TMDBError(f"TMDB is busy or unavailable (HTTP {error.code}).")
            except (urllib.error.URLError, OSError, http.client.HTTPException) as error:
                # Never include the URL: it may contain the API key.
                reason = getattr(error, "reason", error)
                failure = NetworkError(f"Cannot reach TMDB: {reason}")
            except ValueError:
                failure = TMDBError("TMDB sent an unreadable response.")
            if attempt == self.retries:
                log.error("%s (%s)", failure, path)
                raise failure
            if self._sleep is time.sleep:
                self.cancel.wait(delay)  # Cancel interrupts the back-off
            else:
                self._sleep(delay)
            if self.cancel.is_set():
                raise failure
        raise TMDBError("TMDB request failed.")

    def _get(self, path: str, params: dict) -> dict:
        key = path + "?" + urllib.parse.urlencode(sorted(params.items()))
        cached = self.db.cache_get(key)
        if cached is not None:
            return cached
        data = self._request(path, params)
        if data.get("results") != []:  # do not remember empty searches
            self.db.cache_put(key, data)
        return data

    def validate(self) -> None:
        self._request("/authentication", {})

    def search(self, title: str, year: int | None = None) -> list[dict]:
        language = "fa-IR" if _ARABIC_SCRIPT.search(title) else "en-US"
        params = {"query": title, "language": language, "include_adult": "false"}
        if year:
            params["primary_release_year"] = year
        return self._get("/search/movie", params).get("results", [])

    def movie(self, movie_id: int, language: str = "en") -> Movie:
        english = self._get(f"/movie/{movie_id}", {"language": "en-US"})
        local = self._get(f"/movie/{movie_id}", {"language": "fa-IR"}) if language == "fa" else english
        names_local = {g["id"]: g["name"] for g in local.get("genres", [])}
        genres = english.get("genres", [])  # keep TMDB order: the first is the primary genre
        title = local.get("title") or ""
        if language == "fa" and not _ARABIC_SCRIPT.search(title):
            title = ""  # TMDB returns the original title when no translation exists
        return Movie(
            id=english["id"],
            title=title or english.get("title") or english.get("original_title", ""),
            original_title=english.get("original_title", ""),
            english_title=english.get("title", ""),
            year=_year(english.get("release_date")),
            overview=local.get("overview") or english.get("overview") or "",
            poster_path=local.get("poster_path") or english.get("poster_path"),
            genres_en=[g["name"] for g in genres],
            genres_local=[names_local.get(g["id"]) or g["name"] for g in genres],
        )

    def poster(self, poster_path: str, size: str = "w185") -> bytes:
        try:
            with self._open(urllib.request.Request(f"{IMAGES}/{size}{poster_path}"), timeout=15) as response:
                return response.read()
        except (urllib.error.URLError, OSError, http.client.HTTPException) as error:
            raise NetworkError(f"Poster download failed: {error}") from None
