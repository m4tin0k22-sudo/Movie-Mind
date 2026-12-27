"""The results table and the actions on it."""
from PySide6.QtCore import QAbstractTableModel, QModelIndex, QSize, Qt
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QFileDialog, QFrame, QHBoxLayout, QLabel, QMessageBox,
                               QProgressBar, QPushButton, QTableView, QVBoxLayout, QWidget)

from .. import organizer
from ..models import Status
from ..report import export_csv
from ..scanner import path_key
from .dialogs import PreviewDialog, SearchDialog
from .theme import EMERALD, MUTED, NEON
from .workers import IdentifyWorker, MoveWorker, poster_file

COLUMNS = ["Poster", "Original filename", "Title", "Year", "Genres", "Destination folder",
           "Match", "Status"]
COLORS = {Status.READY: EMERALD, Status.MOVED: NEON, Status.REVIEW: "#fbbf24", Status.CONFLICT: "#fb923c",
          Status.ERROR: "#f87171", Status.SKIPPED: "#fb923c"}


class ItemModel(QAbstractTableModel):
    def __init__(self):
        super().__init__()
        self.items, self._rows, self._thumbs = [], {}, {}

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.items)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(COLUMNS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal:
            return COLUMNS[section]
        return None

    def thumbnail(self, movie):
        if not movie or not movie.poster_path:
            return None
        if movie.poster_path not in self._thumbs:
            pixmap = QPixmap(str(poster_file(movie.poster_path)))
            if pixmap.isNull():
                return None
            self._thumbs[movie.poster_path] = pixmap.scaled(
                QSize(40, 60), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        return self._thumbs[movie.poster_path]

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        item = self.items[index.row()]
        movie, column = item.movie, index.column()
        if role == Qt.ItemDataRole.DecorationRole and column == 0:
            return self.thumbnail(movie)
        if role == Qt.ItemDataRole.ForegroundRole and column == 7:
            return QColor(COLORS.get(item.status, MUTED))
        if role == Qt.ItemDataRole.ToolTipRole:
            return str(item.file.path) + (f"\n{item.message}" if item.message else "")
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        return ["", item.file.path.name, movie.title if movie else "",
                str(movie.year or "") if movie else "",
                ", ".join(movie.genres_local) if movie else "",
                item.destination.parent.name if item.destination else "",
                f"{item.confidence}%" if movie else "", item.status.value][column]

    def clear(self):
        self.beginResetModel()
        self.items, self._rows = [], {}
        self.endResetModel()

    def upsert(self, item):
        key = id(item)
        if key in self._rows:
            row = self._rows[key]
            self.dataChanged.emit(self.index(row, 0), self.index(row, len(COLUMNS) - 1))
            return
        row = len(self.items)
        self.beginInsertRows(QModelIndex(), row, row)
        self.items.append(item)
        self._rows[key] = row
        self.endInsertRows()

    def refresh(self):
        if self.items:
            self.dataChanged.emit(self.index(0, 0), self.index(len(self.items) - 1, len(COLUMNS) - 1))


class LibraryPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.setObjectName("page")
        self.window_, self.db = window, window.db
        self.worker, self.client = None, None
        self.model = ItemModel()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        title = QLabel("Movie Library")
        title.setObjectName("title")
        layout.addWidget(title)

        def button(text, slot, bar, primary=False):
            widget = QPushButton(text)
            if primary:
                widget.setObjectName("primary")
            widget.clicked.connect(slot)
            bar.addWidget(widget)
            return widget

        bar = QHBoxLayout()
        self.scan_button = button("Scan", self.start_scan, bar, True)
        self.cancel_button = button("Cancel", self.cancel, bar)
        self.retry_button = button("Retry unidentified", self.retry, bar)
        bar.addStretch()
        self.preview_button = button("Preview Changes", self.preview, bar)
        self.organize_button = button("Organize Now", self.organize, bar, True)
        self.export_button = button("Export CSV", self.export, bar)
        layout.addLayout(bar)

        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setIconSize(QSize(40, 60))
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(66)
        for column, width in enumerate((56, 230, 180, 55, 190, 210, 60, 120)):
            self.table.setColumnWidth(column, width)
        self.table.selectionModel().selectionChanged.connect(lambda *_: self.update_state())
        self.table.doubleClicked.connect(lambda _: self.correct())
        layout.addWidget(self.table, 1)

        card = QFrame()
        card.setObjectName("card")
        detail = QHBoxLayout(card)
        self.detail = QLabel()
        self.detail.setTextFormat(Qt.TextFormat.PlainText)
        self.detail.setWordWrap(True)
        detail.addWidget(self.detail, 1)
        self.correct_button = button("Correct match / search", self.correct, detail)
        self.confirm_button = button("Confirm match", self.confirm, detail)
        self.ignore_button = button("Ignore / restore", self.toggle_ignore, detail)
        layout.addWidget(card)

        self.progress = QProgressBar()
        self.progress.setValue(0)
        layout.addWidget(self.progress)
        self.summary = QLabel()
        self.summary.setObjectName("muted")
        layout.addWidget(self.summary)
        self.update_state()

    # ---- state ----
    def busy(self):
        return self.worker is not None

    def selected(self):
        return [self.model.items[i.row()] for i in self.table.selectionModel().selectedRows()]

    def ready(self):
        return [i for i in self.model.items if i.status == Status.READY]

    def update_state(self):
        idle, items, chosen = not self.busy(), self.model.items, self.selected()
        one = chosen[0] if len(chosen) == 1 else None
        self.scan_button.setEnabled(idle)
        self.cancel_button.setEnabled(not idle)
        self.retry_button.setEnabled(idle and any(i.status in (Status.UNKNOWN, Status.ERROR) for i in items))
        self.preview_button.setEnabled(idle and bool(self.ready()))
        self.organize_button.setEnabled(idle and bool(self.ready()))
        self.export_button.setEnabled(idle and bool(items))
        self.correct_button.setEnabled(idle and one is not None and one.status != Status.MOVED)
        self.confirm_button.setEnabled(idle and any(i.status == Status.REVIEW for i in chosen))
        self.ignore_button.setEnabled(idle and any(i.status != Status.MOVED for i in chosen))
        if one and one.movie:
            m = one.movie
            self.detail.setText(f"{m.title}  ·  {m.original_title}\n{m.overview[:400]}\n{one.message}")
        elif one:
            self.detail.setText(f"{one.file.path}\n{one.message}")
        else:
            self.detail.setText("Select a movie to see details, correct its match or ignore it.")
        count = lambda *states: sum(i.status in states for i in items)
        processed = len(items) - count(Status.PENDING)
        self.summary.setText(
            f"Files: {len(items)}   Processed: {processed}   Ready: {count(Status.READY)}   "
            f"Moved: {count(Status.MOVED)}   Skipped: "
            f"{count(Status.SKIPPED, Status.CONFLICT, Status.IGNORED, Status.ORGANIZED)}   "
            f"Unknown/review: {count(Status.UNKNOWN, Status.REVIEW, Status.NO_GENRES)}   "
            f"Errors: {count(Status.ERROR)}")

    def replan(self):
        if self.busy():
            return
        language = self.db.get_setting("language")
        folders = self.db.get_setting("folder_language") if language == "fa" else "en"
        organizer.plan(self.model.items, folders, self.db.get_setting("min_confidence"))
        self.model.refresh()
        self.update_state()

    def _start(self, worker, finished_message):
        self.worker = worker
        worker.item_ready.connect(self.model.upsert)
        worker.progress.connect(self.on_progress)
        worker.result.connect(lambda errors: self.on_result(errors, finished_message))
        worker.failed.connect(lambda text: QMessageBox.warning(self, "MovieMind", text))
        worker.finished.connect(self.on_finished)
        self.update_state()
        worker.start()

    def on_progress(self, done, total):
        self.progress.setMaximum(max(total, 1))
        self.progress.setValue(done)
        self.update_state()

    def on_result(self, errors, message):
        if errors:
            box = QMessageBox(QMessageBox.Icon.Warning, "MovieMind",
                              f"{len(errors)} location(s) could not be read.", parent=self)
            box.setDetailedText("\n".join(errors))
            box.exec()
        self.finished_message = message

    def on_finished(self):
        moving = isinstance(self.worker, MoveWorker)
        cancelled = self.worker.cancel.is_set()
        self.worker.deleteLater()
        self.worker = None
        for item in self.model.items:
            if item.status == Status.PENDING and item.movie is None:
                item.status, item.message = Status.UNKNOWN, "Not checked yet. Use Retry."
        if moving:
            self.update_state()
            states = [i.status for i in self.moving]
            QMessageBox.information(self, "Finished" if not cancelled else "Cancelled",
                                    f"Planned: {len(states)}\nMoved: {states.count(Status.MOVED)}\n"
                                    f"Skipped/conflicts: {states.count(Status.SKIPPED) + states.count(Status.CONFLICT)}\n"
                                    f"Errors: {states.count(Status.ERROR)}\n"
                                    f"Not attempted: {states.count(Status.READY)}\n"
                                    f"With warnings: {sum(i.status == Status.MOVED and bool(i.message) for i in self.moving)}")
        else:
            self.replan()

    # ---- actions ----
    def _identify(self, items=None):
        client = self.window_.make_client()
        if client is None:
            return
        roots = None
        if items is None:
            roots = self.db.get_setting("folders")
            if not roots:
                QMessageBox.information(self, "MovieMind", "Add at least one folder on the Home page first.")
                return
            self.model.clear()
        self.client = client
        self._start(IdentifyWorker(client, self.db, self.db.get_setting("language"), roots, items,
                                   self.db.get_setting("recursive"), self), "Done")

    def start_scan(self):
        if not self.busy():
            self._identify()

    def cancel(self):
        if self.worker:
            self.worker.cancel.set()
            self.cancel_button.setEnabled(False)

    def retry(self):
        self._identify([i for i in self.model.items if i.status in (Status.UNKNOWN, Status.ERROR)])

    def correct(self):
        chosen = self.selected()
        if self.busy() or len(chosen) != 1 or chosen[0].status == Status.MOVED:
            return
        client = self.window_.make_client()
        if client is None:
            return
        client.retries = 0  # interactive: fail quickly
        dialog = SearchDialog(client, chosen[0], self.window_)
        if dialog.exec() and dialog.movie_id:
            self.db.set_match(path_key(chosen[0].file.path), dialog.movie_id)
            self._identify([chosen[0]])

    def confirm(self):
        for item in self.selected():
            if item.status == Status.REVIEW:
                item.approved = True
        self.replan()

    def toggle_ignore(self):
        restore = []
        for item in self.selected():
            if item.status == Status.MOVED:
                continue
            ignore = item.status != Status.IGNORED
            self.db.set_ignored(path_key(item.file.path), ignore)
            if ignore:
                item.status, item.destination, item.message = Status.IGNORED, None, ""
            else:
                restore.append(item)
        if restore:
            self._identify(restore)
        self.replan()

    def preview(self):
        self.replan()
        PreviewDialog(self.ready(), False, self).exec()

    def organize(self):
        if self.busy():
            return
        self.replan()
        items = self.ready()
        if items and PreviewDialog(items, True, self).exec():
            self.moving = items
            self._start(MoveWorker(items, self.db, self.client, self), "Done")

    def export(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export report", "moviemind-report.csv", "CSV (*.csv)")
        if path:
            try:
                export_csv(self.model.items, path)
            except OSError as error:
                QMessageBox.warning(self, "Export failed", str(error))
