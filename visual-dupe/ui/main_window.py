import logging
import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from config.settings import app_settings, validate_theme, validate_threshold
from ui.home_view import HomeView
from ui.results_view import ResultsView
from ui.scanning_view import ScanningView
from ui.theme import build_global_stylesheet, get_theme
from workers.scan_worker import ScanWorker
from workers.thumbnail_worker import get_thumbnail_pool

logger = logging.getLogger(__name__)


class MainWindow(QMainWindow):
    def __init__(self, db_path: str = None):
        super().__init__()
        self.setWindowTitle("Visual Dupe — Find Duplicate & Similar Photos")
        self.setMinimumSize(1020, 680)
        self.resize(1240, 800)

        if db_path is None:
            app_dir = os.path.dirname(os.path.abspath(__file__))
            base_dir = os.path.dirname(app_dir)
            db_path = os.path.join(base_dir, "cache.db")
        self._db_path = db_path

        theme_name = validate_theme(app_settings.get("theme", "dark"), "dark")
        self._theme = get_theme(theme_name)

        self._worker: ScanWorker | None = None
        self._results_view: ResultsView | None = None
        self._last_directories: list[str] = []
        self._last_threshold = validate_threshold(app_settings.get("similar_threshold", 85.0))
        self._last_recursive = bool(app_settings.get("include_subfolders", True))

        self._setup_shell()
        self.apply_theme(self._theme)

        self._sc_theme = QShortcut(QKeySequence("Ctrl+T"), self)
        self._sc_theme.activated.connect(self.toggle_theme)
        self._sc_esc = QShortcut(QKeySequence(Qt.Key_Escape), self)
        self._sc_esc.activated.connect(self._on_escape)

    def _setup_shell(self):
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Shared Top App Bar
        self._topbar = QFrame()
        self._topbar.setFixedHeight(58)
        tl = QHBoxLayout(self._topbar)
        tl.setContentsMargins(24, 0, 24, 0)
        tl.setSpacing(10)

        self._lbl_logo = QLabel("◈ Visual Dupe")
        tl.addWidget(self._lbl_logo, alignment=Qt.AlignVCenter)

        self._lbl_top_sub = QLabel("Find exact & visually similar photos")
        tl.addWidget(self._lbl_top_sub, alignment=Qt.AlignVCenter)
        tl.addStretch()

        self._lbl_local = QLabel("● 100% Local · Recycle Bin Only")
        self._lbl_local.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        tl.addWidget(self._lbl_local, alignment=Qt.AlignVCenter)

        self.btn_theme = QPushButton("Light")
        self.btn_theme.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        self.btn_theme.setCursor(Qt.PointingHandCursor)
        self.btn_theme.setToolTip("Switch between Dark and Light themes (Ctrl+T)")
        self.btn_theme.clicked.connect(self.toggle_theme)
        tl.addWidget(self.btn_theme, alignment=Qt.AlignVCenter)
        root.addWidget(self._topbar)

        # 3-Screen Stack: Home / Scanning / Results
        self._stack = QStackedWidget()
        root.addWidget(self._stack, 1)

        self._home = HomeView(theme=self._theme)
        self._home.start_scan.connect(self._start_scan)
        self._stack.addWidget(self._home)

        self._scanning = ScanningView(theme=self._theme)
        self._scanning.btn_cancel.clicked.connect(self._cancel_scan)
        self._stack.addWidget(self._scanning)

        self.setCentralWidget(central)

    def apply_theme(self, theme: dict):
        self._theme = theme
        t = theme
        self.setStyleSheet(build_global_stylesheet(t))
        self._topbar.setStyleSheet(
            f"QFrame {{ background: {t['surface']}; border-bottom: 1px solid {t['border']}; }}"
        )
        logo_color = t["primary_hover"] if t["name"] == "dark" else t["primary"]
        self._lbl_logo.setStyleSheet(
            f"font-size: 18px; font-weight: 800; color: {logo_color}; border: none;"
        )
        self._lbl_top_sub.setStyleSheet(
            f"font-size: 12px; color: {t['text_muted']}; margin-left: 8px; border: none;"
        )
        self._lbl_local.setStyleSheet(
            f"background: {t['keep_bg']}; color: {t['keep_text']}; border: 1px solid {t['keep_border']}; "
            "border-radius: 12px; padding: 5px 12px; font-size: 11px; font-weight: 700;"
        )
        self.btn_theme.setText("Light" if t["name"] == "dark" else "Dark")
        self.btn_theme.setStyleSheet(
            f"QPushButton {{ background: {t['surface_alt']}; color: {t['text']}; "
            f"border: 1px solid {t['border_strong']}; border-radius: 14px; "
            "padding: 5px 14px; font-weight: 700; font-size: 12px; }}"
            f"QPushButton:hover {{ border-color: {t['primary']}; }}"
        )
        self._stack.setStyleSheet(f"QStackedWidget {{ background-color: {t['bg']}; }}")
        self._home.apply_theme(t)
        self._scanning.apply_theme(t)
        if self._results_view is not None:
            self._results_view.apply_theme(t)

    def toggle_theme(self):
        next_name = "light" if self._theme["name"] == "dark" else "dark"
        app_settings.set("theme", next_name)
        self.apply_theme(get_theme(next_name))

    def _on_escape(self):
        if self._stack.currentWidget() is self._scanning:
            self._cancel_scan()

    # ── Scan lifecycle ───────────────────────────────────────────────────
    def _start_scan(
        self,
        directories: list,
        threshold: float | None = None,
        recursive: bool | None = None,
    ):
        if self._worker is not None and self._worker.isRunning():
            return
        if threshold is None:
            threshold = validate_threshold(app_settings.get("similar_threshold", 85.0))
        else:
            threshold = validate_threshold(threshold)
        if recursive is None:
            recursive = bool(app_settings.get("include_subfolders", True))
        else:
            recursive = bool(recursive)

        self._last_directories = list(directories)
        self._last_threshold = threshold
        self._last_recursive = recursive

        self._remove_results_view()
        self._scanning.reset()
        self._lbl_top_sub.setText("Scanning in progress")
        self._stack.setCurrentWidget(self._scanning)

        self._worker = ScanWorker(
            self._last_directories,
            recursive=self._last_recursive,
            threshold=self._last_threshold,
            db_path=self._db_path,
        )
        self._worker.progress.connect(self._scanning.update_progress)
        self._worker.finished_scan.connect(self._on_scan_finished)
        self._worker.error.connect(self._on_scan_error)
        self._worker.start()

    def _rescan_last(self):
        if not self._last_directories:
            self._show_home()
            return
        self._start_scan(
            self._last_directories,
            threshold=self._last_threshold,
            recursive=self._last_recursive,
        )

    def _cancel_scan(self):
        if self._worker and self._worker.isRunning():
            self._scanning.show_cancelling()
            self._worker.cancel()

    def _on_scan_finished(self, exact_groups: list, visual_groups: list, records: list):
        was_cancelled = bool(self._worker and self._worker.is_cancelled)
        self._home.reset_ui()

        if was_cancelled:
            self._lbl_top_sub.setText("Find exact & visually similar photos")
            self._stack.setCurrentWidget(self._home)
            self._home.show_status("Scan cancelled.")
            return

        self._remove_results_view()

        self._results_view = ResultsView(
            exact_groups,
            visual_groups,
            records,
            threshold=self._last_threshold,
            db_path=self._db_path,
            theme=self._theme,
        )
        self._results_view.go_home.connect(self._show_home)
        self._results_view.rescan_requested.connect(self._rescan_last)

        self._stack.addWidget(self._results_view)
        self._lbl_top_sub.setText(f"Scan Results  ·  {int(round(self._last_threshold))}% similarity threshold")
        self._stack.setCurrentWidget(self._results_view)

    def _on_scan_error(self, err_msg: str):
        self._home.reset_ui()
        self._lbl_top_sub.setText("Find exact & visually similar photos")
        self._stack.setCurrentWidget(self._home)
        logger.error(f"Scan error: {err_msg}")
        QMessageBox.critical(
            self, "Scan Error", f"An error occurred during scanning:\n\n{err_msg}"
        )

    def _show_home(self):
        self._lbl_top_sub.setText("Find exact & visually similar photos")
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
