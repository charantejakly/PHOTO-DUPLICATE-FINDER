from PySide6.QtCore import QThread, Signal
from core.scanner import Scanner
import logging

logger = logging.getLogger(__name__)


class ScanWorker(QThread):
    """
    Runs the image scan and similarity analysis in a background thread.
    Signals must be emitted from this thread — Qt handles cross-thread delivery.
    """
    progress = Signal(int, int, str)          # current, total, status_text
    finished_scan = Signal(list, list, list)  # exact_groups, visual_groups, all_records
    error = Signal(str)

    def __init__(self, directories: list, recursive: bool = True, threshold: float = 85.0):
        super().__init__()
        self.directories = directories
        self.recursive = recursive
        self.threshold = threshold
        self.is_cancelled = False
        self._scanner = None

    def run(self):
        try:
            self._scanner = Scanner()
            self.is_cancelled = False

            # Phase 1: Scan files and calculate hashes
            def scan_cb(current, total, path):
                if self.is_cancelled:
                    self._scanner.cancel()
                self.progress.emit(current, total, path)

            self.progress.emit(0, 0, "Discovering images...")
            records = self._scanner.scan_directories(
                self.directories,
                recursive=self.recursive,
                progress_callback=scan_cb
            )

            if self.is_cancelled:
                self.finished_scan.emit([], [], [])
                return

            if not records:
                self.finished_scan.emit([], [], [])
                return

            # Phase 2: Similarity analysis
            def sim_cb(current, total, msg):
                if self.is_cancelled:
                    self._scanner.cancel()
                self.progress.emit(current, total, msg)

            self.progress.emit(0, 0, "Analyzing visual similarity...")
            exact_groups, visual_groups, _ = self._scanner.analyze_similarity(
                records,
                sim_threshold=self.threshold,
                progress_callback=sim_cb
            )

            if self.is_cancelled:
                self.finished_scan.emit([], [], [])
                return

            self.finished_scan.emit(exact_groups, visual_groups, records)

        except Exception as e:
            logger.exception("ScanWorker error")
            self.error.emit(str(e))

    def cancel(self):
        self.is_cancelled = True
        if self._scanner:
            self._scanner.cancel()
