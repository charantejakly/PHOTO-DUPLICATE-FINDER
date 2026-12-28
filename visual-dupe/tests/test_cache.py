import os
import sqlite3
from pathlib import Path

from PIL import Image

from database.database import CACHE_ALGO_VERSION, CacheDB
from core.scanner import Scanner


def test_cache_normalizes_path_and_mtime_tolerance(tmp_path: Path):
    db_path = tmp_path / "cache.db"
    img = tmp_path / "photo.jpg"
    Image.new("RGB", (64, 64), (10, 20, 30)).save(img, "JPEG")

    with CacheDB(str(db_path)) as db:
        p_fwd = str(img).replace("\\", "/")
        p_back = str(img)
        p_upper = str(img).upper()

        db.update_cached_info(p_fwd, 123, 1000.5000, "s" * 64, "a" * 16, "b" * 16, "c" * 16, 64, 64, "JPEG")
        assert db.get_cached_info(p_back, 123, 1000.5000) is not None
        assert db.get_cached_info(p_upper, 123, 1000.5004) is not None  # within 1ms tolerance
        assert db.get_cached_info(p_back, 123, 1001.0) is None          # outside tolerance
        assert db.get_cached_info(p_back, 124, 1000.5000) is None       # size changed


def test_cache_never_stores_or_returns_failed_decodes(tmp_path: Path):
    db_path = tmp_path / "cache.db"
    with CacheDB(str(db_path)) as db:
        db.update_cached_info("bad.heic", 5000, 100.0, "a" * 64, "", "", "", 0, 0, "UNKNOWN")
        assert db.get_cached_info("bad.heic", 5000, 100.0) is None

        # Simulate a legacy DB that already had a cached empty failure and old algo_version
        conn = sqlite3.connect(str(db_path))
        conn.execute(
            "INSERT OR REPLACE INTO images "
            "(filepath, file_size, modified_time, sha256, phash, dhash, ahash, width, height, format, algo_version) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("bad.heic", 5000, 100.0, "a" * 64, "", "", "", 0, 0, "UNKNOWN", CACHE_ALGO_VERSION),
        )
        conn.commit()
        conn.close()
        assert db.get_cached_info("bad.heic", 5000, 100.0) is None


def test_cache_rejects_old_algo_version_and_migrates_legacy_schema(tmp_path: Path):
    db_path = tmp_path / "legacy.db"
    conn = sqlite3.connect(str(db_path))
    conn.execute(
        "CREATE TABLE images ("
        "filepath TEXT PRIMARY KEY, file_size INTEGER, modified_time REAL, "
        "sha256 TEXT, phash TEXT, dhash TEXT, width INTEGER, height INTEGER, format TEXT)"
    )
    conn.execute(
        "INSERT INTO images VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ("old.jpg", 10, 1.0, "a" * 64, "b" * 16, "c" * 16, 100, 100, "JPEG"),
    )
    conn.commit()
    conn.close()

    with CacheDB(str(db_path)) as db:
        # Old schema row lacks ahash and has algo_version=1 -> must trigger rehash
        assert db.get_cached_info("old.jpg", 10, 1.0) is None
        db.update_cached_info("old.jpg", 10, 1.0, "a" * 64, "b" * 16, "c" * 16, "d" * 16, 100, 100, "JPEG")
        hit = db.get_cached_info("old.jpg", 10, 1.0)
        assert hit is not None and hit["ahash"] == "d" * 16


def test_scanner_prunes_stale_entries_only_under_scanned_dir(tmp_path: Path):
    scanned = tmp_path / "scanned"
    other = tmp_path / "other"
    scanned.mkdir()
    other.mkdir()
    img1 = scanned / "keep.jpg"
    img2 = scanned / "gone.jpg"
    img_other = other / "unscanned.jpg"
    for p in (img1, img2, img_other):
        Image.new("RGB", (64, 64), (50, 60, 70)).save(p, "JPEG")

    db_path = tmp_path / "cache.db"
    scanner = Scanner(db_path=str(db_path))
    scanner.scan_directories([str(scanned), str(other)], recursive=True)

    # Delete img2 in scanned dir and img_other in unscanned dir
    img2.unlink()
    img_other.unlink()

    # Re-scan only `scanned`: img2 must be pruned, img_other must stay untouched
    scanner.scan_directories([str(scanned)], recursive=True)
    with CacheDB(str(db_path)) as db:
        conn = db._get_conn()
        count = conn.execute("SELECT COUNT(*) FROM images").fetchone()[0]
    assert count == 2  # keep.jpg + unscanned.jpg
    scanner.db.close()


def test_cache_close_actually_closes_sqlite_connection(tmp_path: Path):
    db_path = tmp_path / "close_test.db"
    db = CacheDB(str(db_path))
    conn = db._get_conn()
    db.close()
    assert db._conn is None
    try:
        conn.execute("SELECT 1")
        assert False, "Expected ProgrammingError on closed connection"
    except sqlite3.ProgrammingError:
        pass
