"""Colours, stylesheet and line icons."""
from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

EMERALD, NEON, MUTED = "#10b981", "#39ff88", "#8b949e"

STYLE = """
* { font-family: "Segoe UI Variable Text", "Segoe UI", "Vazirmatn", sans-serif; font-size: 10pt; }
QMainWindow, QDialog, QMessageBox, #page { background: #0f1113; }
QWidget { color: #e8ecef; }
#sidebar { background: #15181b; border-right: 1px solid #23282d; }
#brand { color: #39ff88; font-size: 17pt; font-weight: 700; padding: 18px 12px; }
#nav { text-align: left; padding: 11px 14px; border: none; border-radius: 8px; background: transparent; }
#nav:hover { background: #1f2428; }
#nav:checked { background: #10271f; color: #39ff88; border-left: 3px solid #39ff88; }
#title { font-size: 20pt; font-weight: 600; }
#muted { color: #8b949e; }
#card { background: #181c1f; border: 1px solid #262c31; border-radius: 12px; }
QPushButton { background: #22272c; border: 1px solid #30373d; border-radius: 8px; padding: 8px 16px; }
QPushButton:hover { border-color: #10b981; }
QPushButton:disabled { color: #59626a; border-color: #262b30; background: #1a1d20; }
QPushButton#primary { background: #10b981; border-color: #10b981; color: #04130d; font-weight: 600; }
QPushButton#primary:hover { background: #39ff88; }
QPushButton#primary:disabled { background: #17382d; border-color: #17382d; color: #5d7a6e; }
QLineEdit, QComboBox, QSpinBox, QListWidget, QTableView, QPlainTextEdit {
    background: #14171a; border: 1px solid #2b3136; border-radius: 8px; padding: 5px;
    selection-background-color: #14503c; selection-color: #ffffff; }
QLineEdit:focus, QComboBox:focus, QSpinBox:focus { border-color: #10b981; }
QHeaderView::section { background: #1b1f23; color: #8b949e; border: none; padding: 8px; }
QTableView { gridline-color: #22272b; alternate-background-color: #171a1d; }
QProgressBar { background: #1b1f23; border: none; border-radius: 6px; height: 12px; text-align: center; }
QProgressBar::chunk { background: #10b981; border-radius: 6px; }
QScrollBar:vertical { background: transparent; width: 10px; }
QScrollBar::handle:vertical { background: #343b41; border-radius: 5px; min-height: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
"""

_ICONS = {
    "home": '<path d="M3 11l9-8 9 8M5 9.5V21h5v-6h4v6h5V9.5"/>',
    "library": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M8 4v16M16 4v16M3 12h18"/>',
    "settings": '<circle cx="12" cy="12" r="3"/><path d="M12 2v4M12 18v4M2 12h4M18 12h4M5 5l3 3M16 16l3 3M5 19l3-3M16 8l3-3"/>',
    "about": '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7h.01"/>',
}


def icon(name: str, color: str = EMERALD) -> QIcon:
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
           f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{_ICONS[name]}</svg>')
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    QSvgRenderer(QByteArray(svg.encode())).render(painter)
    painter.end()
    return QIcon(pixmap)
