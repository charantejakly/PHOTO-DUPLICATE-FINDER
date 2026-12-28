import sqlite3
import os
import logging
from typing import Optional, Dict, Any

logger = logging.getLogger(__name__)


class CacheDB:
    def __init__(self, db_path="cache.db"):
        self.db_path = db_path
        self._init_db()

    def _init_db(self):
        try:
            with sqlite3.connect(self.db_path) as conn:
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
                        format TEXT
                    )
                ''')
                # Migration: add ahash column if it doesn't exist
                try:
                    cursor.execute('ALTER TABLE images ADD COLUMN ahash TEXT DEFAULT ""')
                except sqlite3.OperationalError:
                    pass  # Column already exists
                conn.commit()
        except sqlite3.Error as e:
            logger.error(f"Database initialization error: {e}")

    def get_cached_info(self, filepath: str, file_size: int, modified_time: float) -> Optional[Dict[str, Any]]:
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    SELECT sha256, phash, dhash, ahash, width, height, format
                    FROM images
                    WHERE filepath = ? AND file_size = ? AND modified_time = ?
                ''', (filepath, file_size, modified_time))
                row = cursor.fetchone()
                if row:
                    return {
                        'sha256': row[0],
                        'phash': row[1],
                        'dhash': row[2],
                        'ahash': row[3] or "",
                        'width': row[4],
                        'height': row[5],
                        'format': row[6]
                    }
        except sqlite3.Error as e:
            logger.error(f"Database read error: {e}")
        return None

    def update_cached_info(self, filepath: str, file_size: int, modified_time: float,
                           sha256: str, phash: str, dhash: str, ahash: str,
                           width: int, height: int, img_format: str):
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT OR REPLACE INTO images
                    (filepath, file_size, modified_time, sha256, phash, dhash, ahash, width, height, format)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (filepath, file_size, modified_time, sha256, phash, dhash, ahash, width, height, img_format))
                conn.commit()
        except sqlite3.Error as e:
            logger.error(f"Database write error: {e}")

    def clear_cache(self):
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('DELETE FROM images')
                conn.commit()
        except sqlite3.Error as e:
            logger.error(f"Database clear error: {e}")
