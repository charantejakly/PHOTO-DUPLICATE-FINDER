import logging
import os
import sqlite3
import threading
from typing import Any, Dict, Iterable, Optional

from core.paths import canonical_path_key

logger = logging.getLogger(__name__)

# Bump whenever hashing, image loading, EXIF orientation, or alpha compositing changes
CACHE_ALGO_VERSION = 2
MTIME_TOLERANCE_SECONDS = 1e-3


class CacheDB:
    def __init__(self, db_path: str = "cache.db"):
        self.db_path = db_path
        self._lock = threading.Lock()
        self._conn: Optional[sqlite3.Connection] = None
        self._pending_writes = 0
        self._init_db()

    def _get_conn(self) -> sqlite3.Connection:
        if self._conn is None:
            conn = sqlite3.connect(self.db_path, timeout=30.0, check_same_thread=False)
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA busy_timeout=30000")
            self._conn = conn
        return self._conn

    def close(self):
        with self._lock:
            if self._conn is not None:
                try:
                    if self._pending_writes:
                        self._conn.commit()
                        self._pending_writes = 0
                except sqlite3.Error as e:
                    logger.error(f"Database commit on close error: {e}")
                finally:
                    try:
                        self._conn.close()
                    except sqlite3.Error:
                        pass
                    self._conn = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()

    def _init_db(self):
        with self._lock:
            try:
                conn = self._get_conn()
                cursor = conn.cursor()
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS images (
                        filepath TEXT PRIMARY KEY,
                        file_size INTEGER,
                        modified_time REAL,
                        sha256 TEXT,
                        phash TEXT,
                        dhash TEXT,
                        ahash TEXT,
                        width INTEGER,
                        height INTEGER,
                        format TEXT,
                        algo_version INTEGER DEFAULT 2
                    )
                ''')
                # Migrations for older cache.db schemas
                existing_cols = {
                    row[1] for row in cursor.execute("PRAGMA table_info(images)").fetchall()
                }
                if "ahash" not in existing_cols:
                    cursor.execute('ALTER TABLE images ADD COLUMN ahash TEXT DEFAULT ""')
                if "algo_version" not in existing_cols:
                    cursor.execute('ALTER TABLE images ADD COLUMN algo_version INTEGER DEFAULT 1')
                conn.commit()
            except sqlite3.Error as e:
                logger.error(f"Database initialization error: {e}")

    def get_cached_info(
        self, filepath: str, file_size: int, modified_time: float
    ) -> Optional[Dict[str, Any]]:
        key = canonical_path_key(filepath)
        if not key:
            return None
        with self._lock:
            try:
                conn = self._get_conn()
                cursor = conn.cursor()
                cursor.execute('''
                    SELECT sha256, phash, dhash, ahash, width, height, format, algo_version
                    FROM images
                    WHERE filepath = ? AND file_size = ? AND ABS(modified_time - ?) <= ?
                ''', (key, file_size, modified_time, MTIME_TOLERANCE_SECONDS))
                row = cursor.fetchone()
                if not row:
                    return None
                sha256, phash, dhash, ahash, width, height, img_format, algo_version = row
                # Reject stale algorithm versions and previously cached failures
                if (algo_version or 1) != CACHE_ALGO_VERSION:
                    return None
                if not sha256 or not phash or not dhash or not ahash:
                    return None
                if not img_format or img_format.upper() == "UNKNOWN":
                    return None
                return {
                    'sha256': sha256,
                    'phash': phash,
                    'dhash': dhash,
                    'ahash': ahash,
                    'width': width,
                    'height': height,
                    'format': img_format,
                }
            except sqlite3.Error as e:
                logger.error(f"Database read error: {e}")
                return None

    def update_cached_info(
        self,
        filepath: str,
        file_size: int,
        modified_time: float,
        sha256: str,
        phash: str,
        dhash: str,
        ahash: str,
        width: int,
        height: int,
        img_format: str,
        commit: bool = True,
    ):
        # Never permanently cache empty/failed reads or decodes
        if not sha256 or not phash or not dhash or not ahash:
            return
        if not img_format or img_format.upper() == "UNKNOWN":
            return
        if file_size < 0:
            return

        key = canonical_path_key(filepath)
        if not key:
            return

        with self._lock:
            try:
                conn = self._get_conn()
                conn.execute('''
                    INSERT OR REPLACE INTO images
                    (filepath, file_size, modified_time, sha256, phash, dhash, ahash,
                     width, height, format, algo_version)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    key, file_size, modified_time, sha256, phash, dhash, ahash,
                    width, height, img_format, CACHE_ALGO_VERSION,
                ))
                self._pending_writes += 1
                if commit or self._pending_writes >= 100:
                    conn.commit()
                    self._pending_writes = 0
            except sqlite3.Error as e:
                logger.error(f"Database write error: {e}")

    def flush(self):
        with self._lock:
            if self._conn is not None and self._pending_writes:
                try:
                    self._conn.commit()
                    self._pending_writes = 0
                except sqlite3.Error as e:
                    logger.error(f"Database flush error: {e}")

    def remove_paths(self, filepaths: Iterable[str]) -> int:
        """Removes cached rows for the given file paths (e.g. after recycling)."""
        keys = [(canonical_path_key(fp),) for fp in filepaths if fp]
        if not keys:
            return 0
        with self._lock:
            try:
                conn = self._get_conn()
                cur = conn.executemany('DELETE FROM images WHERE filepath = ?', keys)
                conn.commit()
                self._pending_writes = 0
                return cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
            except sqlite3.Error as e:
                logger.error(f"Database delete error: {e}")
                return 0

    def prune_missing_under(self, directories: Iterable[str], recursive: bool = True) -> int:
        """
        Removes stale cache rows that live under the scanned directories
        but no longer exist on disk (does not touch unplugged external drives).
        """
        dir_prefixes = []
        for d in directories:
            if not d or not os.path.isdir(d):
                continue
            key = canonical_path_key(d)
            if not key.endswith(os.sep):
                key += os.sep
            dir_prefixes.append(key)
        if not dir_prefixes:
            return 0

        stale_keys = []
        with self._lock:
            try:
                conn = self._get_conn()
                rows = conn.execute('SELECT filepath FROM images').fetchall()
            except sqlite3.Error as e:
                logger.error(f"Database prune read error: {e}")
                return 0

        for (fp_key,) in rows:
            matched = False
            for prefix in dir_prefixes:
                if fp_key.startswith(prefix):
                    if recursive:
                        matched = True
                        break
                    rel = fp_key[len(prefix):]
                    if os.sep not in rel:
                        matched = True
                        break
            if matched and not os.path.exists(fp_key):
                stale_keys.append((fp_key,))

        if not stale_keys:
            return 0

        with self._lock:
            try:
                conn = self._get_conn()
                cur = conn.executemany('DELETE FROM images WHERE filepath = ?', stale_keys)
                conn.commit()
                self._pending_writes = 0
                return cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
            except sqlite3.Error as e:
                logger.error(f"Database prune delete error: {e}")
                return 0

    def clear_cache(self):
        with self._lock:
            try:
                conn = self._get_conn()
                conn.execute('DELETE FROM images')
                conn.commit()
                self._pending_writes = 0
            except sqlite3.Error as e:
                logger.error(f"Database clear error: {e}")
