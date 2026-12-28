import logging
import os
import threading

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal
from PySide6.QtGui import QImage

from core.image_loader import load_image_safe

logger = logging.getLogger(__name__)

_shared_pool: QThreadPool | None = None


def get_thumbnail_pool() -> QThreadPool:
    """Returns a bounded shared thread pool for thumbnail generation."""
    global _shared_pool
    if _shared_pool is None:
        pool = QThreadPool()
        pool.setMaxThreadCount(min(4, max(2, os.cpu_count() or 2)))
        _shared_pool = pool
    return _shared_pool


class ThumbnailSignals(QObject):
    """Emits QImage (thread-safe) — never QPixmap (GUI-thread only)."""
    thumbnail_ready = Signal(str, QImage)
    thumbnail_failed = Signal(str)


class ThumbnailTask(QRunnable):
    def __init__(self, filepath: str, size: tuple[int, int] = (200, 200)):
        super().__init__()
        self.filepath = filepath
        self.size = size
        self.signals = ThumbnailSignals()
        self._cancel_event = threading.Event()
        self.setAutoDelete(True)

    def cancel(self):
        self._cancel_event.set()

    def run(self):
        if self._cancel_event.is_set():
            return
        try:
            img = load_image_safe(self.filepath, max_size=self.size)
            if self._cancel_event.is_set():
                return
            if img is None:
                self.signals.thumbnail_failed.emit(self.filepath)
                return

            rgb = img if img.mode == "RGB" else img.convert("RGB")
            raw = rgb.tobytes("raw", "RGB")
            w, h = rgb.size
            bytes_per_line = w * 3
            # .copy() ensures QImage owns its pixel buffer independently of `raw`
            qimg = QImage(raw, w, h, bytes_per_line, QImage.Format_RGB888).copy()
            if self._cancel_event.is_set():
                return
            if qimg.isNull():
                self.signals.thumbnail_failed.emit(self.filepath)
            else:
                self.signals.thumbnail_ready.emit(self.filepath, qimg)
        except Exception as e:
            logger.error(f"Thumbnail error for {self.filepath}: {e}")
            if not self._cancel_event.is_set():
                try:
                    self.signals.thumbnail_failed.emit(self.filepath)
                except RuntimeError:
                    pass
