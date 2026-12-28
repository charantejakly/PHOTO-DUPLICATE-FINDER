import logging
import threading
import time

from PySide6.QtCore import QThread, Signal

from core.scanner import Scanner

logger = logging.getLogger(__name__)

_PROGRESS_INTERVAL_SEC = 0.05


class ScanWorker(QThread):
    """
    Runs the image scan and similarity analysis in a background thread.
    Uses threading.Event for race-free cancellation and throttles progress signals.
    """
    progress = Signal(int, int, str)          # current, total, status_text
    finished_scan = Signal(list, list, list)  # exact_groups, visual_groups, all_records
    error = Signal(str)

    def __init__(
        self,
        directories: list,
        recursive: bool = True,
        threshold: float = 85.0,
        db_path: str = "cache.db",
    ):
        super().__init__()
        self.directories = directories
        self.recursive = recursive
        self.threshold = threshold
        self.db_path = db_path
        self._cancel_event = threading.Event()
        self._scanner_lock = threading.Lock()
        self._scanner: Scanner | None = None

    @property
    def is_cancelled(self) -> bool:
        return self._cancel_event.is_set()

    def run(self):
        scanner = None
        try:
            if self._cancel_event.is_set():
                self.finished_scan.emit([], [], [])
                return

            scanner = Scanner(db_path=self.db_path)
            with self._scanner_lock:
                self._scanner = scanner
                if self._cancel_event.is_set():
                    scanner.cancel()

            last_emit = [0.0]

            # Phase 1: Scan files and calculate hashes
            def scan_cb(current, total, path):
                if self._cancel_event.is_set():
                    scanner.cancel()
                now = time.monotonic()
                if current == total or current == 1 or (now - last_emit[0]) >= _PROGRESS_INTERVAL_SEC:
                    last_emit[0] = now
                    self.progress.emit(current, total, path)

            self.progress.emit(0, 0, "Discovering images...")
            records = scanner.scan_directories(
                self.directories,
                recursive=self.recursive,
                progress_callback=scan_cb,
            )

            if self._cancel_event.is_set():
                self.finished_scan.emit([], [], [])
                return

            if not records:
                self.finished_scan.emit([], [], [])
                return

            # Phase 2: Similarity analysis
            last_emit[0] = 0.0

            def sim_cb(current, total, msg):
                if self._cancel_event.is_set():
                    scanner.cancel()
                now = time.monotonic()
                if current == total or (now - last_emit[0]) >= _PROGRESS_INTERVAL_SEC:
                    last_emit[0] = now
                    self.progress.emit(current, total, msg)

            self.progress.emit(0, 0, "Analyzing visual similarity...")
            exact_groups, visual_groups, _ = scanner.analyze_similarity(
                records,
                sim_threshold=self.threshold,
                progress_callback=sim_cb,
            )

            if self._cancel_event.is_set():
                self.finished_scan.emit([], [], [])
                return

            self.finished_scan.emit(exact_groups, visual_groups, records)

        except Exception as e:
            logger.exception("ScanWorker error")
            self.error.emit(str(e))
        finally:
            if scanner is not None:
                scanner.close()
            with self._scanner_lock:
                self._scanner = None

    def cancel(self):
        self._cancel_event.set()
        with self._scanner_lock:
            if self._scanner is not None:
                self._scanner.cancel()
