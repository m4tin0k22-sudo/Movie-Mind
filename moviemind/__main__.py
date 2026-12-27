import logging
import sys

from PySide6.QtCore import QLockFile, QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from moviemind import APP_NAME
from moviemind.database import Database
from moviemind.paths import data_dir, setup_logging
from moviemind.ui.main_window import MainWindow
from moviemind.ui.theme import STYLE


def main() -> int:
    setup_logging()
    sys.excepthook = lambda *info: logging.critical("Unhandled error", exc_info=info)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    lock = QLockFile(str(data_dir() / "app.lock"))
    if not lock.tryLock(100):  # two instances could process the same files
        QMessageBox.information(None, APP_NAME, "MovieMind is already running.")
        return 1
    window = MainWindow(Database(data_dir() / "moviemind.db"))
    window.show()
    if "--self-test" in sys.argv:  # build verification: start, then quit
        QTimer.singleShot(1500, app.quit)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
