"""Choose the best TMDB search result and score how trustworthy it is (0-100)."""
import re
import unicodedata
from difflib import SequenceMatcher

from .cleaner import ParsedName


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.casefold().replace("&", " and "))
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.translate(str.maketrans({"ي": "ی", "ك": "ک", "\u200c": " ", "'": None, "’": None}))
    return " ".join(re.sub(r"[^\w]+", " ", text).split())


def confidence(parsed: ParsedName, result: dict) -> int:
    wanted = normalize(parsed.title)
    ratio = max(SequenceMatcher(None, wanted, normalize(result.get(k) or "")).ratio()
                for k in ("title", "original_title"))
    score = ratio * 85
    release = (result.get("release_date") or "")[:4]
    if parsed.year and release.isdigit():
        difference = abs(int(release) - parsed.year)
        score += 15 if difference == 0 else 8 if difference == 1 else -20
    else:
        score += 5  # no year to confirm with
    return max(0, min(100, round(score)))


def best_match(parsed: ParsedName, results: list[dict]) -> tuple[dict | None, int]:
    if not results:
        return None, 0
    scored = sorted(((confidence(parsed, r), r.get("popularity") or 0, i, r)
                     for i, r in enumerate(results)), key=lambda s: (-s[0], -s[1], s[2]))
    score, _, _, result = scored[0]
    # Two equally good candidates (remakes with no year) must be reviewed by a person.
    if len(scored) > 1 and score - scored[1][0] < 3:
        score = min(score, 60)
    return result, score
