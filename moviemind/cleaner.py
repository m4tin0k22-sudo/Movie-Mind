"""Turn a release filename into a searchable title and year."""
import re
import unicodedata
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class ParsedName:
    title: str
    year: int | None
    is_episode: bool = False


# Tokens that practically never belong to a movie title: the title ends here.
_STRONG = re.compile(
    r"^(\d{3,4}[pi]|4k|uhd|hdr(10)?|blu-?ray|b[dr]-?rip|web-?rip|web-?dl|hd-?rip|dvd-?(rip|scr)|"
    r"hdtv|hdts|hdcam|camrip|remux|x26[45]|h26[45]|hevc|avc|xvid|divx|av1|10-?bit|8-?bit|"
    r"aac[0-9.]*|ac3|eac3|dts(-?hd)?|ddp?[0-9]|truehd|atmos|yify|yts|rarbg|"
    r"soft-?sub(bed)?|hard-?sub(bed)?|dubbed|dual-?audio|farsi|\dch|دوبله|زیرنویس|دانلود)$",
    re.IGNORECASE,
)
# Words that may be part of a title; removed only from the end, before a year or strong token.
_WEAK = {"extended", "remastered", "unrated", "uncut", "proper", "repack", "imax", "limited",
         "internal", "web", "multi", "criterion"}
_EXTENSION = re.compile(r"\.(mp4|mkv)$", re.IGNORECASE)
_EPISODE = re.compile(r"(?<![a-z0-9])(s\d{1,2}[ ._-]?e\d{1,3}|\d{1,2}x\d{2})(?![a-z0-9])", re.IGNORECASE)
# A bare "Name.net" may be a title ("The.Net"), so require www, brackets or a following dash.
_DOMAIN = r"[\w-]+\.(?:com|net|org|ir)"
_SITE = re.compile(rf"www\.[\w-]+\.\w{{2,4}}|[\[\(]\s*{_DOMAIN}\s*[\]\)]|(?<![\w.]){_DOMAIN}(?=\s*-\s)",
                   re.IGNORECASE)
_PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def clean_filename(filename: str) -> ParsedName:
    text = unicodedata.normalize("NFC", _EXTENSION.sub("", filename)).translate(_PERSIAN_DIGITS)
    is_episode = bool(_EPISODE.search(text))
    text = _SITE.sub(" ", text)
    bracket_year = re.search(r"[\(\[\{]\s*((?:19|20)\d\d)\s*[\)\]\}]", text)
    if bracket_year:
        text = text[:bracket_year.start()] + f" {bracket_year[1]} " + text[bracket_year.end():]
    # Remaining bracketed groups are release tags, unless nothing else would be left.
    stripped = re.sub(r"\[[^\]]*\]|\{[^}]*\}|\([^)]*\)", " ", text)
    if re.search(r"\w", stripped):
        text = stripped
    # Keep hyphenated codec names together; everything else splits.
    tokens = [t for t in re.split(r"[\s._+,;:!?()\[\]{}]+", text) if t.strip("-–—")]

    cut = len(tokens)
    for i, token in enumerate(tokens):
        first_part = token.strip("-").split("-")[0]
        if i > 0 and (_STRONG.match(token.strip("-")) or _STRONG.match(first_part)):
            cut = i
            break

    max_year = date.today().year + 1
    years = [(i, int(t.strip("-"))) for i, t in enumerate(tokens)
             if re.fullmatch(r"-?(19|20)\d\d-?", t) and 1900 <= int(t.strip("-")) <= max_year]
    year = None
    usable = [(i, y) for i, y in years if i > 0]  # a leading number is the title ("1917")
    if usable:
        index, year = usable[-1]
        cut = min(cut, index)

    title_tokens = tokens[:cut]
    if year is not None or cut < len(tokens):
        while len(title_tokens) > 1 and title_tokens[-1].lower() in _WEAK:
            title_tokens.pop()
    title = " ".join(part for t in title_tokens for part in t.split("-") if part)
    return ParsedName(title.strip(), year, is_episode)
