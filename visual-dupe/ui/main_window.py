import os
from PySide6.QtWidgets import QMainWindow, QStackedWidget, QMessageBox
from ui.home_view import HomeView
from ui.results_view import ResultsView
from workers.scan_worker import ScanWorker
from workers.thumbnail_worker import get_thumbnail_pool
from config.settings import app_settings
import logging

logger = logging.getLogger(__name__)

DARK_STYLE = """
QMainWindow, QDialog {
    background-color: #0E0E12;
}
QWidget {
    color: #E0E0E0;
    font-family: 'Segoe UI', 'Arial', sans-serif;
    font-size: 13px;
    background-color: transparent;
}
QMainWindow::centralWidget {
    background-color: #0E0E12;
}
QScrollBar:vertical {
    background: #1A1A1E;
    width: 8px;
    border-radius: 4px;
}
QScrollBar::handle:vertical {
    background: #444455;
    border-radius: 4px;
    min-height: 30px;
}
QScrollBar:horizontal {
    background: #1A1A1E;
    height: 8px;
    border-radius: 4px;
}
QScrollBar::handle:horizontal {
    background: #444455;
    border-radius: 4px;
    min-width: 30px;
}
QScrollBar::add-line, QScrollBar::sub-line { border: none; background: none; }
QMessageBox {
    background-color: #1A1A1E;
}
QMessageBox QPushButton {
    background: #2A2A2E;
    color: #FFFFFF;
    border: 1px solid #444;
    border-radius: 4px;
    padding: 6px 16px;
    min-width: 70px;
}
QMessageBox QPushButton:hover {
    background: #3A3A3E;
}
"""


class MainWindow(QMainWindow):
    def __init__(self, db_path: str = None):
        super().__init__()
        self.setWindowTitle("Visual Dupe — Pixel-based Image Deduplication")
        self.setMinimumSize(1100, 720)
        self.setStyleSheet(DARK_STYLE)

        if db_path is None:
            app_dir = os.path.dirname(os.path.abspath(__file__))
            # Go up from ui/ to visual-dupe/
            base_dir = os.path.dirname(app_dir)
            db_path = os.path.join(base_dir, "cache.db")
        self._db_path = db_path

        self._stack = QStackedWidget()
        self._stack.setStyleSheet("QStackedWidget { background-color: #0E0E12; }")
        self.setCentralWidget(self._stack)

        # Home view
        self._home = HomeView()
        self._home.start_scan.connect(self._start_scan)
        self._home.btn_cancel.clicked.connect(self._cancel_scan)

        self._stack.addWidget(self._home)

        self._worker = None
        self._results_view = None
        self._last_threshold = float(app_settings.get("similar_threshold", 85.0))

    # ── Scan lifecycle ────────────────────────────────────────────────────
    def _start_scan(self, directories: list):
        if self._worker is not None and self._worker.isRunning():
            return
        threshold = float(app_settings.get("similar_threshold", 85.0))
        recursive = bool(app_settings.get("include_subfolders", True))
        self._last_threshold = threshold

        self._worker = ScanWorker(
            directories, recursive=recursive, threshold=threshold, db_path=self._db_path
        )
        self._worker.progress.connect(self._home.update_progress)
        self._worker.finished_scan.connect(self._on_scan_finished)
        self._worker.error.connect(self._on_scan_error)
        self._worker.start()

    def _cancel_scan(self):
        if self._worker and self._worker.isRunning():
            self._home.btn_cancel.setEnabled(False)
            self._home.lbl_progress.setText("Cancelling...")
            self._worker.cancel()

    def _on_scan_finished(self, exact_groups: list, visual_groups: list, records: list):
        was_cancelled = bool(self._worker and self._worker.is_cancelled)
        self._home.reset_ui()

        if was_cancelled:
            self._home.show_status("Scan cancelled.")
            return

        # Remove previous results view if any
        self._remove_results_view()

        self._results_view = ResultsView(
            exact_groups,
            visual_groups,
            records,
            threshold=self._last_threshold,
            db_path=self._db_path,
        )
        self._results_view.go_home.connect(self._show_home)

        self._stack.addWidget(self._results_view)
        self._stack.setCurrentWidget(self._results_view)

    def _on_scan_error(self, err_msg: str):
        self._home.reset_ui()
        logger.error(f"Scan error: {err_msg}")
        QMessageBox.critical(
            self, "Scan Error",
            f"An error occurred during scanning:\n\n{err_msg}"
        )

    def _show_home(self):
        self._stack.setCurrentWidget(self._home)
        self._remove_results_view()

    def _remove_results_view(self):
        if self._results_view is not None:
            self._results_view.cancel_pending_thumbnails()
            self._stack.removeWidget(self._results_view)
            self._results_view.deleteLater()
            self._results_view = None

    def closeEvent(self, event):
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(5000)
        if self._results_view is not None:
            self._results_view.cancel_pending_thumbnails()
        get_thumbnail_pool().clear()
        get_thumbnail_pool().waitForDone(3000)
        super().closeEvent(event)
