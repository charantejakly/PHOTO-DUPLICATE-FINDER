import sqlite3
import time
from pathlib import Path

from PIL import Image
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from core.image_loader import load_image_safe
from core.scanner import Scanner
from ui.widgets.image_card import ImageCard
from workers.scan_worker import ScanWorker
from workers.thumbnail_worker import ThumbnailTask, get_thumbnail_pool


def test_thumbnail_task_emits_qimage_not_qpixmap(tmp_path: Path):
    _ = QApplication.instance() or QApplication([])
    img_path = tmp_path / "thumb.jpg"
    Image.new("RGB", (300, 200), (20, 180, 90)).save(img_path, "JPEG")

    received = []
    failed = []
    task = ThumbnailTask(str(img_path), size=(160, 130))
    task.signals.thumbnail_ready.connect(lambda fp, img: received.append((fp, img)))
    task.signals.thumbnail_failed.connect(lambda fp: failed.append(fp))
    get_thumbnail_pool().start(task)

    deadline = time.time() + 5
    while not received and not failed and time.time() < deadline:
        QApplication.processEvents()
        time.sleep(0.02)

    assert not failed
    assert len(received) == 1
    assert isinstance(received[0][1], QImage)
    assert not received[0][1].isNull()


def test_image_card_shows_preview_unavailable_on_missing_file(tmp_path: Path):
    _ = QApplication.instance() or QApplication([])
    missing = tmp_path / "does_not_exist.jpg"
    rec = {"filepath": str(missing), "width": 0, "height": 0, "file_size": 0, "format": "UNKNOWN"}
    card = ImageCard(rec)

    deadline = time.time() + 5
    while card.lbl_thumb.text() == "Loading..." and time.time() < deadline:
        QApplication.processEvents()
        time.sleep(0.02)

    assert "unavailable" in card.lbl_thumb.text().lower()
    card.cancel_thumbnail()
    card.close()


def test_scan_worker_cancel_before_start_is_preserved(tmp_path: Path):
    _ = QApplication.instance() or QApplication([])
    img_path = tmp_path / "pic.jpg"
    Image.new("RGB", (64, 64), (10, 20, 30)).save(img_path, "JPEG")

    worker = ScanWorker([str(tmp_path)], db_path=str(tmp_path / "cache.db"))
    worker.cancel()  # called BEFORE start()
    emitted = []
    worker.finished_scan.connect(lambda e, v, r: emitted.append((e, v, r)))
    worker.start()
    assert worker.wait(5000)
    QApplication.processEvents()
    assert worker.is_cancelled is True
    assert emitted == [([], [], [])]


def test_scanner_cancel_not_reset_by_analyze_similarity(tmp_path: Path):
    db_path = tmp_path / "cache.db"
    scanner = Scanner(db_path=str(db_path))
    scanner.cancel()
    h = "0000000000000000"
    recs = [
        {"filepath": "a.jpg", "sha256": "1", "phash": h, "dhash": h, "ahash": h},
        {"filepath": "b.jpg", "sha256": "2", "phash": h, "dhash": h, "ahash": h},
    ]
    exact, visual, matrix = scanner.analyze_similarity(recs, sim_threshold=85.0)
    assert (exact, visual, matrix) == ([], [], [])
    conn = scanner.db._get_conn()
    scanner.close()
    try:
        conn.execute("SELECT 1")
        assert False, "Expected ProgrammingError after scanner.close()"
    except sqlite3.ProgrammingError:
        pass


def test_load_image_safe_closes_file_handle_immediately(tmp_path: Path):
    img_path = tmp_path / "handle.jpg"
    Image.new("RGB", (100, 100), (255, 0, 0)).save(img_path, "JPEG")
    img = load_image_safe(str(img_path))
    assert img is not None
    # On Windows, an open handle blocks deleting the file
    img_path.unlink()
    assert not img_path.exists()
