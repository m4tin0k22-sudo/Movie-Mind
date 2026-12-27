from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QPushButton, QTableWidget, QTableWidgetItem,
                               QVBoxLayout)

from .workers import CallWorker


class PreviewDialog(QDialog):
    """Read-only list of planned moves; optionally asks for confirmation."""

    def __init__(self, items, confirm: bool, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Confirm moves" if confirm else "Preview changes")
        self.resize(900, 500)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"{len(items)} movie(s) will be moved with their subtitles. Nothing is copied or overwritten."))
        rows = []
        for item in items:
            folder = item.destination.parent
            rows.append((item.file.path, item.destination))
            rows += [(s, folder / s.name) for s in item.subtitles]
            if item.movie and item.movie.poster_path:
                rows.append(("Cover from TMDB (kept if one exists)", item.destination.with_suffix(".jpg")))
        table = QTableWidget(len(rows), 2)
        table.setHorizontalHeaderLabels(["From", "To"])
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        for row, pair in enumerate(rows):
            for column, path in enumerate(pair):
                cell = QTableWidgetItem(str(path))
                cell.setToolTip(str(path))
                table.setItem(row, column, cell)
        layout.addWidget(table)
        buttons = QDialogButtonBox()
        if confirm:
            move = buttons.addButton("Move files", QDialogButtonBox.ButtonRole.AcceptRole)
            move.setObjectName("primary")
            move.setAutoDefault(False)
            cancel = buttons.addButton(QDialogButtonBox.StandardButton.Cancel)
            cancel.setDefault(True)
        else:
            buttons.addButton(QDialogButtonBox.StandardButton.Close)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class SearchDialog(QDialog):
    """Manual TMDB search used to correct or supply a match."""

    def __init__(self, client, item, parent=None):
        super().__init__(parent)
        self.client, self.movie_id, self.worker = client, None, None
        self.setWindowTitle("Find the correct movie")
        self.resize(620, 460)
        layout = QVBoxLayout(self)
        name = QLabel(item.file.path.name)
        name.setTextFormat(Qt.TextFormat.PlainText)
        name.setWordWrap(True)
        layout.addWidget(name)
        row = QHBoxLayout()
        self.query = QLineEdit(item.parsed.title)
        self.year = QLineEdit(str(item.parsed.year or ""))
        self.year.setPlaceholderText("Year")
        self.year.setMaximumWidth(80)
        self.button = QPushButton("Search")
        self.button.clicked.connect(self.search)
        for widget in (self.query, self.year, self.button):
            row.addWidget(widget)
        layout.addLayout(row)
        self.results = QListWidget()
        self.results.setWordWrap(True)
        self.results.itemDoubleClicked.connect(lambda _: self.choose())
        layout.addWidget(self.results)
        self.note = QLabel("")
        layout.addWidget(self.note)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Use this movie")
        for button in buttons.buttons():
            button.setAutoDefault(False)
        buttons.accepted.connect(self.choose)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.button.setDefault(True)

    def search(self):
        title, year = self.query.text().strip(), self.year.text().strip()
        if not title or (self.worker and self.worker.isRunning()):
            return
        self.button.setEnabled(False)
        self.note.setText("Searching…")
        self.worker = CallWorker(lambda: self.client.search(title, int(year) if year.isdigit() else None),
                                 self.parent())
        self.parent().calls.append(self.worker)
        self.worker.result.connect(self.show_results)
        self.worker.failed.connect(self.show_error)
        self.worker.start()

    def show_results(self, results):
        self.button.setEnabled(True)
        self.results.clear()
        self.note.setText("" if results else "No results. Try the original title or remove the year.")
        for r in results:
            entry = QListWidgetItem(f"{r.get('title')}  ({(r.get('release_date') or '????')[:4]})\n"
                                    f"{(r.get('overview') or '')[:140]}")
            entry.setData(Qt.ItemDataRole.UserRole, r["id"])
            self.results.addItem(entry)

    def show_error(self, message):
        self.button.setEnabled(True)
        self.note.setText(message)

    def choose(self):
        current = self.results.currentItem()
        if current:
            self.movie_id = current.data(Qt.ItemDataRole.UserRole)
            self.accept()
