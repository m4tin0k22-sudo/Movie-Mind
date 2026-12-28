"""Home, Settings and About pages."""
import os

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFormLayout, QFrame, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QMessageBox, QPushButton, QSpinBox, QVBoxLayout,
                               QWidget)

from .. import __version__, credentials
from ..paths import data_dir
from ..scanner import is_drive_root, path_key
from ..tmdb import TMDBClient
from .workers import CallWorker


def _page(title, subtitle):
    page = QWidget()
    page.setObjectName("page")
    layout = QVBoxLayout(page)
    layout.setContentsMargins(24, 20, 24, 20)
    heading = QLabel(title)
    heading.setObjectName("title")
    note = QLabel(subtitle)
    note.setObjectName("muted")
    note.setWordWrap(True)
    layout.addWidget(heading)
    layout.addWidget(note)
    card = QFrame()
    card.setObjectName("card")
    body = QVBoxLayout(card)
    body.setContentsMargins(18, 18, 18, 18)
    layout.addWidget(card, 1)
    return page, body


def home_page(window):
    db = window.db
    page, body = _page("Home", "Choose the folders to organise. Only these folders are scanned. "
                               "Press Browse again to add more, on any drive.")
    folders = QListWidget()
    folders.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
    folders.addItems(db.get_setting("folders"))
    body.addWidget(folders)

    def save():
        db.set_setting("folders", [folders.item(i).text() for i in range(folders.count())])

    def browse():
        if window.library.busy():
            QMessageBox.information(window, "MovieMind", "Wait for the current task to finish first.")
            return
        chosen = QFileDialog.getExistingDirectory(window, "Choose a movie folder")
        if not chosen:
            return
        chosen = os.path.abspath(chosen)
        if is_drive_root(chosen):
            answer = QMessageBox.question(window, "Whole drive selected",
                                          f"Scan and organise the entire drive {chosen}?")
            if answer != QMessageBox.StandardButton.Yes:
                return
        if path_key(chosen) not in {path_key(folders.item(i).text()) for i in range(folders.count())}:
            folders.addItem(chosen)
            save()

    def remove():
        for entry in folders.selectedItems():
            folders.takeItem(folders.row(entry))
        save()

    def scan_now():
        window.show_page(1)
        window.library.start_scan()

    row = QHBoxLayout()
    for text, slot, name in (("Browse…", browse, ""), ("Remove selected", remove, "")):
        button = QPushButton(text)
        button.clicked.connect(slot)
        row.addWidget(button)
    row.addStretch()
    scan = QPushButton("Scan selected folders")
    scan.setObjectName("primary")
    scan.clicked.connect(scan_now)
    row.addWidget(scan)
    body.addLayout(row)
    return page


def settings_page(window):
    db = window.db
    page, body = _page("Settings", "Your API key is encrypted for your Windows account and stored only on "
                                   "this computer.")
    form = QFormLayout()
    key = QLineEdit(credentials.load_api_key())
    key.setEchoMode(QLineEdit.EchoMode.Password)
    key.setPlaceholderText("TMDB API Key or API Read Access Token")
    status = QLabel("Not tested")
    status.setWordWrap(True)
    test = QPushButton("Save and test connection")
    language = QComboBox()
    language.addItem("English", "en")
    language.addItem("فارسی (Persian)", "fa")
    language.setCurrentIndex(language.findData(db.get_setting("language")))
    folder_language = QComboBox()
    folder_language.addItem("English genre names", "en")
    folder_language.addItem("Persian genre names", "fa")
    folder_language.setCurrentIndex(folder_language.findData(db.get_setting("folder_language")))
    folder_language.setEnabled(language.currentData() == "fa")
    recursive = QCheckBox("Include subfolders")
    recursive.setChecked(db.get_setting("recursive"))
    confidence = QSpinBox()
    confidence.setRange(50, 100)
    confidence.setSuffix(" %")
    confidence.setValue(db.get_setting("min_confidence"))
    cache = QLabel()

    def refresh_cache():
        cache.setText(f"{db.cache_count()} cached TMDB responses")

    def test_key():
        value = key.text().strip()
        try:
            credentials.save_api_key(value)
        except OSError as error:
            status.setText(f"Could not save the key: {error}")
            return
        test.setEnabled(False)
        status.setText("Connecting…")
        worker = CallWorker(TMDBClient(value, db, retries=0).validate, window)
        window.calls.append(worker)
        worker.result.connect(lambda _: status.setText("● Connected: the key is valid"))
        worker.failed.connect(lambda text: status.setText(f"● Not connected: {text}"))
        worker.finished.connect(lambda: test.setEnabled(True))
        worker.start()

    def save_preferences(*_):
        db.set_setting("language", language.currentData())
        db.set_setting("folder_language", folder_language.currentData())
        db.set_setting("recursive", recursive.isChecked())
        db.set_setting("min_confidence", confidence.value())
        folder_language.setEnabled(language.currentData() == "fa")
        window.library.replan()

    def clear_cache():
        db.clear_cache()
        for poster in (data_dir() / "posters").glob("*.jpg"):
            poster.unlink(missing_ok=True)
        refresh_cache()

    test.clicked.connect(test_key)
    language.currentIndexChanged.connect(save_preferences)
    folder_language.currentIndexChanged.connect(save_preferences)
    recursive.toggled.connect(save_preferences)
    confidence.valueChanged.connect(save_preferences)
    clear = QPushButton("Clear cache")
    clear.clicked.connect(clear_cache)
    logs = QPushButton("Open log folder")
    logs.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(data_dir()))))

    form.addRow("TMDB API key", key)
    form.addRow("", test)
    form.addRow("Connection", status)
    form.addRow("Metadata language", language)
    form.addRow("Folder names", folder_language)
    form.addRow("", QLabel("Rescan after changing language. Changing folder names later moves files again."))
    form.addRow("Scanning", recursive)
    form.addRow("Auto-accept matches from", confidence)
    form.addRow("Cache", cache)
    form.addRow("", clear)
    form.addRow("Troubleshooting", logs)
    body.addLayout(form)
    body.addStretch()
    refresh_cache()
    page.refresh_cache = refresh_cache
    return page


def about_page(asset_dir):
    page, body = _page("About", f"MovieMind version {__version__}")
    text = QLabel("Organises your movies into folders by their main TMDB genre.\n\n"
                  "This product uses the TMDB API but is not endorsed or certified by TMDB.\n\n"
                  "Updates are not checked automatically.")
    text.setWordWrap(True)
    creator = QLabel("سازنده: ماهان گیم\nCreated by MATin")
    creator.setStyleSheet("color: #39ff88; font-size: 14pt; font-weight: 600;")
    body.addWidget(creator)
    body.addWidget(text)
    logo_file = asset_dir / "tmdb_logo.png"
    if logo_file.exists():
        logo = QLabel()
        logo.setPixmap(QPixmap(str(logo_file)).scaledToWidth(160, Qt.TransformationMode.SmoothTransformation))
        body.addWidget(logo)
    link = QLabel('<a style="color:#39ff88" href="https://www.themoviedb.org/">themoviedb.org</a>')
    link.setOpenExternalLinks(True)
    body.addWidget(link)
    body.addStretch()
    return page
