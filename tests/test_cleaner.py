import pytest

from moviemind.cleaner import clean_filename


@pytest.mark.parametrize("name,title,year", [
    ("The.Matrix.1999.1080p.BluRay.x264.mkv", "The Matrix", 1999),
    ("Inception (2010) [1080p] [YTS.MX].mp4", "Inception", 2010),
    ("1917.2019.720p.mkv", "1917", 2019),
    ("1917.mkv", "1917", None),
    ("2001.A.Space.Odyssey.1968.mkv", "2001 A Space Odyssey", 1968),
    ("Blade.Runner.2049.2017.2160p.mkv", "Blade Runner 2049", 2017),
    ("Blade Runner 2049.mkv", "Blade Runner 2049", None),
    ("Spider-Man.2002.WEB-DL.mkv", "Spider Man", 2002),
    ("The.French.Dispatch.2021.mkv", "The French Dispatch", 2021),
    ("Aliens.EXTENDED.1986.mkv", "Aliens", 1986),
    ("www.site.com - Heat 1995 720p Dubbed.mp4", "Heat", 1995),
    ("جدایی نادر از سیمین ۲۰۱۱ دوبله.mp4", "جدایی نادر از سیمین", 2011),
    ("فيلم.mkv", "فيلم", None),
    ("Movie_Name_(2005)_BRRip.mkv", "Movie Name", 2005),
])
def test_clean(name, title, year):
    parsed = clean_filename(name)
    assert (parsed.title, parsed.year) == (title, year)


def test_episode_detected():
    assert clean_filename("Show.S01E02.mkv").is_episode
    assert not clean_filename("Seven 1995.mkv").is_episode


@pytest.mark.parametrize("name,title,year", [
    ("The.Net.1995.720p.mkv", "The Net", 1995),
    ("The.Net.mkv", "The Net", None),
    ("[site.ir] Heat 1995.mkv", "Heat", 1995),
    ("site.com - Heat 1995.mkv", "Heat", 1995),
])
def test_domains(name, title, year):
    parsed = clean_filename(name)
    assert (parsed.title, parsed.year) == (title, year)
