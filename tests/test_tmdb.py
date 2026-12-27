import http.client
import io
import time
import urllib.error

import pytest

from moviemind import credentials
from moviemind.database import CACHE_TTL
from moviemind.tmdb import AuthError, NetworkError, TMDBClient, TMDBError


def http_error(code, headers=None):
    return urllib.error.HTTPError("u", code, "x", headers or {}, io.BytesIO())


def scripted(*steps):
    queue = list(steps)

    def opener(request, timeout=None):
        step = queue.pop(0)
        if isinstance(step, Exception):
            raise step
        return io.BytesIO(step)

    return opener


def test_rate_limit_retries_with_retry_after(db):
    waits = []
    client = TMDBClient("k", db, opener=scripted(http_error(429, {"Retry-After": "7"}), b"{}"),
                        sleep=waits.append)
    client.validate()
    assert 7 in waits


@pytest.mark.parametrize("error,expected", [
    (http_error(401), AuthError), (http_error(404), TMDBError),
    (urllib.error.URLError("offline"), NetworkError),
])
def test_errors(db, error, expected):
    client = TMDBClient("secretkey", db, opener=scripted(*[error] * 4), sleep=lambda s: None)
    with pytest.raises(expected) as caught:
        client.validate()
    assert "secretkey" not in str(caught.value)


def test_bad_json(db):
    client = TMDBClient("k", db, opener=scripted(*[b"<html>"] * 4), sleep=lambda s: None)
    with pytest.raises(TMDBError):
        client.validate()


def test_empty_key(db):
    with pytest.raises(AuthError):
        TMDBClient("", db).validate()


def test_v4_token_goes_in_header(db):
    seen = []

    def opener(request, timeout=None):
        seen.append((request.full_url, request.get_header("Authorization")))
        return io.BytesIO(b"{}")

    TMDBClient("t" * 100, db, opener=opener).validate()
    assert "api_key" not in seen[0][0] and seen[0][1].startswith("Bearer ")


def test_cache_and_expiry(client, db, fake):
    client.movie(1)
    client.movie(1)
    assert len(fake.calls) == 1
    db._run("UPDATE cache SET created=?", (time.time() - CACHE_TTL - 1,))
    client.movie(1)
    assert len(fake.calls) == 2


def test_key_storage_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("MOVIEMIND_HOME", str(tmp_path))
    credentials.save_api_key("abc123")
    assert credentials.load_api_key() == "abc123"
    credentials.save_api_key("")
    assert credentials.load_api_key() == ""


def test_truncated_response_is_a_network_error(db):
    error = http.client.IncompleteRead(b"x")
    client = TMDBClient("k", db, opener=scripted(*[error] * 8), sleep=lambda s: None)
    with pytest.raises(NetworkError):
        client.validate()
    with pytest.raises(NetworkError):
        client.poster("/a.jpg")


def test_cancel_stops_retries(db):
    client = TMDBClient("k", db, opener=scripted(urllib.error.URLError("offline")))
    client.cancel.set()
    with pytest.raises(NetworkError):
        client.validate()
