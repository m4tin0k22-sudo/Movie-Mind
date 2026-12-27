"""Interface smoke test: scan -> confirm -> move, against the fake TMDB."""
import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from moviemind.models import Status  # noqa: E402
from moviemind.ui import library  # noqa: E402
from moviemind.ui.main_window import MainWindow  # noqa: E402


def wait(app, page):
    for _ in range(1000):
        app.processEvents()
        if not page.busy():
            return
        page.worker.wait(10)
    raise AssertionError("worker did not finish")


def test_scan_and_organize(tmp_path, db, client, monkeypatch):
    monkeypatch.setenv("MOVIEMIND_HOME", str(tmp_path / "home"))
    movies = tmp_path / "movies"
    movies.mkdir()
    (movies / "Heat.1995.mkv").write_bytes(b"x")
    app = QApplication.instance() or QApplication([])
    db.set_setting("folders", [str(movies)])
    window = MainWindow(db, client_factory=lambda: client)
    page = window.library
    page.start_scan()
    wait(app, page)
    assert [i.status for i in page.model.items] == [Status.READY]
    assert (movies / "Heat.1995.mkv").exists()
    monkeypatch.setattr(library.PreviewDialog, "exec", lambda self: 1)
    monkeypatch.setattr(QMessageBox, "information", lambda *a: None)
    page.organize()
    wait(app, page)
    assert (movies / "Action + Crime + Thriller" / "Heat.1995.mkv").exists()
    window.close()
