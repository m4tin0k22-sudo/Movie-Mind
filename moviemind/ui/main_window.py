import sys
from pathlib import Path

from PySide6.QtCore import QSize
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QLabel, QMainWindow, QMessageBox,
                               QPushButton, QStackedWidget, QVBoxLayout, QWidget)

from .. import APP_NAME, credentials
from ..tmdb import TMDBClient
from .library import LibraryPage
from .pages import about_page, home_page, settings_page
from .theme import icon

ASSETS = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2])) / "assets"


class MainWindow(QMainWindow):
    def __init__(self, db, client_factory=None):
        super().__init__()
        self.db, self.client_factory, self.calls = db, client_factory, []
        self.setWindowTitle(APP_NAME)
        self.resize(1280, 800)
        self.setMinimumSize(1000, 650)
        central = QWidget()
        self.setCentralWidget(central)
        row = QHBoxLayout(central)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(210)
        menu = QVBoxLayout(sidebar)
        brand = QLabel(APP_NAME)
        brand.setObjectName("brand")
        menu.addWidget(brand)
        self.stack = QStackedWidget()
        self.nav = QButtonGroup(self)
        self.library = LibraryPage(self)
        self.settings = settings_page(self)
        pages = [("Home", "home", home_page(self)), ("Movie Library", "library", self.library),
                 ("Settings", "settings", self.settings), ("About", "about", about_page(ASSETS))]
        for index, (label, name, page) in enumerate(pages):
            self.stack.addWidget(page)
            button = QPushButton(f"  {label}")
            button.setObjectName("nav")
            button.setCheckable(True)
            button.setIcon(icon(name))
            button.setIconSize(QSize(20, 20))
            button.clicked.connect(lambda _=False, i=index: self.show_page(i))
            self.nav.addButton(button, index)
            menu.addWidget(button)
        menu.addStretch()
        row.addWidget(sidebar)
        row.addWidget(self.stack, 1)
        self.show_page(0)

    def show_page(self, index):
        self.stack.setCurrentIndex(index)
        self.nav.button(index).setChecked(True)
        if index == 2:
            self.settings.refresh_cache()

    def make_client(self):
        if self.client_factory:
            return self.client_factory()
        key = credentials.load_api_key()
        if not key:
            QMessageBox.information(self, APP_NAME, "Enter your TMDB API key in Settings first.")
            self.show_page(2)
            return None
        return TMDBClient(key, self.db)

    def closeEvent(self, event):
        if self.library.busy():
            answer = QMessageBox.question(self, APP_NAME, "A task is running. Stop it and quit?")
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            if self.library.worker:
                self.library.worker.cancel.set()
                self.library.worker.wait()
        for worker in self.calls:
            try:
                worker.wait()
            except RuntimeError:
                pass
        event.accept()
