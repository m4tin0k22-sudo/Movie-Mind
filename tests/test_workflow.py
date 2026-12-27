import csv
import errno
import os

import pytest

from moviemind import organizer
from moviemind.models import Status
from moviemind.report import export_csv
from moviemind.scanner import path_key, scan
from moviemind.service import identify, new_item


def make(root, *names):
    for name in names:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(name.encode())


def run(roots, client, db, language="en", folder_language="en"):
    items = [identify(new_item(f), client, db, language) for f in scan(roots)[0]]
    organizer.plan(items, folder_language, 75)
    return items


def files(root):
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())


def test_scan_filters_and_recurses(tmp_path):
    make(tmp_path, "a.mp4", "b.MKV", "c.avi", "d.srt", "sub/deep/e.mkv")
    found, errors = scan([tmp_path])
    assert [f.path.name for f in found] == ["a.mp4", "b.MKV", "e.mkv"] and not errors
    assert len(scan([tmp_path], recursive=False)[0]) == 2


def test_nested_and_repeated_roots_do_not_duplicate(tmp_path):
    make(tmp_path, "sub/a.mkv")
    found, _ = scan([tmp_path, tmp_path / "sub", tmp_path])
    assert len(found) == 1 and found[0].root == tmp_path / "sub"


def test_missing_folder_reported(tmp_path):
    assert scan([tmp_path / "nope"])[1]


@pytest.mark.skipif(os.name == "nt", reason="symlinks need privileges on Windows")
def test_links_not_followed(tmp_path):
    make(tmp_path, "outside/a.mkv", "root/b.mkv")
    (tmp_path / "root" / "link").symlink_to(tmp_path / "outside")
    assert [f.path.name for f in scan([tmp_path / "root"])[0]] == ["b.mkv"]


def test_genre_combinations_and_rerun(tmp_path, client, db):
    make(tmp_path, "Night.Raid.2019.mkv", "x/Heat.1995.1080p.mp4", "Love Story (2001).mkv")
    items = run([tmp_path], client, db)
    before = files(tmp_path)
    assert all(i.status == Status.READY for i in items)
    assert files(tmp_path) == before  # planning moves nothing
    for item in items:
        organizer.move(item)
    assert files(tmp_path) == [
        "Action + Crime + Thriller/Heat.1995.1080p.mp4",
        "Action + Horror/Night.Raid.2019.mkv",
        "Drama + Romance/Love Story (2001).mkv",
    ]
    again = run([tmp_path], client, db)
    assert [i.status for i in again] == [Status.ORGANIZED] * 3


def test_never_overwrites(tmp_path, client, db):
    make(tmp_path, "Heat.1995.mkv")
    target = tmp_path / "Action + Crime + Thriller" / "HEAT.1995.MKV"
    make(tmp_path, target.relative_to(tmp_path).as_posix())
    items = run([tmp_path], client, db)
    loose = next(i for i in items if i.file.path.parent == tmp_path)
    assert loose.status == Status.CONFLICT
    organizer.move(loose)
    assert loose.file.path.exists() and target.read_bytes() != loose.file.path.read_bytes()


def test_conflict_appearing_after_preview(tmp_path, client, db):
    make(tmp_path, "Heat.1995.mkv")
    item = run([tmp_path], client, db)[0]
    item.destination.parent.mkdir()
    item.destination.write_bytes(b"other")
    organizer.move(item)
    assert item.status == Status.CONFLICT and item.destination.read_bytes() == b"other"
    assert item.file.path.exists()


def test_same_name_in_two_subfolders(tmp_path, client, db):
    make(tmp_path, "a/Heat.1995.mkv", "b/Heat.1995.mkv")
    assert [i.status for i in run([tmp_path], client, db)] == [Status.READY, Status.CONFLICT]


def test_changed_file_is_skipped(tmp_path, client, db):
    make(tmp_path, "Heat.1995.mkv")
    item = run([tmp_path], client, db)[0]
    item.file.path.write_bytes(b"still downloading more data")
    organizer.move(item)
    assert item.status == Status.SKIPPED and item.file.path.exists()


def test_cross_drive_never_copies(tmp_path, client, db, monkeypatch):
    make(tmp_path, "Heat.1995.mkv")
    item = run([tmp_path], client, db)[0]

    def fail(*_):
        raise OSError(errno.EXDEV, "cross-device")

    monkeypatch.setattr(organizer, "_rename_no_replace", fail)
    organizer.move(item)
    assert item.status == Status.ERROR and "not copied" in item.message
    assert item.file.path.exists() and not item.destination.exists()


def test_permission_error(tmp_path, client, db, monkeypatch):
    make(tmp_path, "Heat.1995.mkv")
    item = run([tmp_path], client, db)[0]

    def fail(*_):
        raise PermissionError()

    monkeypatch.setattr(organizer, "_rename_no_replace", fail)
    organizer.move(item)
    assert item.status == Status.ERROR and item.file.path.exists()


def test_unknown_ignored_manual_and_no_genres(tmp_path, client, db):
    make(tmp_path, "zzz qqq.mkv", "Blank.2000.mkv", "Heat.1995.mkv", "Show.S01E01.mkv")
    db.set_ignored(path_key(tmp_path / "Heat.1995.mkv"), True)
    status = {i.file.path.name: i.status for i in run([tmp_path], client, db)}
    assert status == {"zzz qqq.mkv": Status.UNKNOWN, "Blank.2000.mkv": Status.NO_GENRES,
                      "Heat.1995.mkv": Status.IGNORED, "Show.S01E01.mkv": Status.UNKNOWN}
    db.set_match(path_key(tmp_path / "zzz qqq.mkv"), 1)
    fixed = next(i for i in run([tmp_path], client, db) if i.file.path.name == "zzz qqq.mkv")
    assert fixed.status == Status.READY and fixed.confidence == 100


def test_wrong_year_needs_review(tmp_path, client, db):
    make(tmp_path, "Heat.2015.mkv")
    item = run([tmp_path], client, db)[0]
    assert item.status == Status.REVIEW
    item.approved = True
    organizer.plan([item], "en", 75)
    assert item.status == Status.READY


def test_persian_folders_and_fallback(tmp_path, client, db):
    make(tmp_path, "فیلم‌ها/Heat.1995.mkv")
    item = run([tmp_path], client, db, "fa", "fa")[0]
    assert item.destination.parent.name == "اکشن + جنایی + هیجان‌انگیز"
    assert item.movie.title == "Heat" and item.movie.overview == "Overview"
    organizer.move(item)
    assert item.status == Status.MOVED


def test_csv(tmp_path, client, db):
    make(tmp_path, "=cmd.mkv")
    items = run([tmp_path], client, db)
    export_csv(items, tmp_path / "r.csv")
    rows = list(csv.reader(open(tmp_path / "r.csv", encoding="utf-8-sig")))
    assert rows[1][0] == "'=cmd.mkv"


def test_folder_name_sanitised():
    assert organizer.folder_name(["Thriller", "Action", "Sci/Fi"]) == "Action + Sci-Fi + Thriller"


def test_subtitles_follow_and_cover_saved(tmp_path, client, db):
    make(tmp_path, "Heat.1995.mkv", "Heat.1995.srt", "Heat.1995.fa.srt", "Heat.1995.2.srt", "other.srt")
    item = run([tmp_path], client, db)[0]
    assert [s.name for s in item.subtitles] == ["Heat.1995.fa.srt", "Heat.1995.srt"]
    organizer.move(item)
    organizer.save_poster(item, b"jpg")
    organizer.save_poster(item, b"second")
    folder = "Action + Crime + Thriller/"
    assert files(tmp_path) == [folder + "Heat.1995.fa.srt", folder + "Heat.1995.jpg",
                               folder + "Heat.1995.mkv", folder + "Heat.1995.srt",
                               "Heat.1995.2.srt", "other.srt"]
    assert item.destination.with_suffix(".jpg").read_bytes() == b"jpg"


def test_existing_subtitle_blocks_the_move(tmp_path, client, db):
    make(tmp_path, "Heat.1995.mkv", "Heat.1995.srt", "Action + Crime + Thriller/Heat.1995.srt")
    item = next(i for i in run([tmp_path], client, db) if i.file.path.parent == tmp_path)
    assert item.status == Status.CONFLICT
    organizer.move(item)
    assert (tmp_path / "Heat.1995.mkv").exists() and (tmp_path / "Heat.1995.srt").exists()
