import os
import logging
import threading
from core.paths import canonical_path_key, get_file_identity, normalize_path
from core.image_loader import load_image_safe, extract_metadata, get_file_stats
from core.hash_engine import get_file_hash, get_perceptual_hashes
from core.similarity import calculate_combined_similarity
from core.grouping import group_exact_duplicates, group_similar_images
from core.ranking import rank_group
from database.database import CacheDB

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tiff', '.tif', '.heic', '.heif'}


class Scanner:
    def __init__(self, db_path="cache.db"):
        self.db = CacheDB(db_path)
        self._cancel_event = threading.Event()

    @property
    def cancel_flag(self) -> bool:
        return self._cancel_event.is_set()

    @cancel_flag.setter
    def cancel_flag(self, value: bool):
        if value:
            self._cancel_event.set()
        else:
            self._cancel_event.clear()

    def close(self):
        self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()

    def scan_directories(self, directories: list, recursive: bool = True, progress_callback=None):
        """Scans directories for images and calculates hashes."""
        # Do NOT clear an already-set cancel event (avoids racing with cancel())

        # 1. Collect unique file paths (deduplicated by canonical path and file identity)
        image_paths = []
        seen_keys = set()
        seen_identities = set()
        seen_dirs = set()

        def _add_if_new(candidate: str):
            ext = os.path.splitext(candidate)[1].lower()
            if ext not in SUPPORTED_EXTENSIONS:
                return
            norm = normalize_path(candidate)
            key = canonical_path_key(norm)
            if not key or key in seen_keys:
                return
            ident = get_file_identity(norm)
            if ident is not None and ident in seen_identities:
                logger.info(f"Skipping linked duplicate file identity: {norm}")
                return
            seen_keys.add(key)
            if ident is not None:
                seen_identities.add(ident)
            image_paths.append(norm)

        for d in directories:
            if not os.path.isdir(d):
                logger.warning(f"Skipping invalid directory: {d}")
                continue
            dir_norm = normalize_path(d)
            dir_key = canonical_path_key(dir_norm)
            if recursive:
                if dir_key in seen_dirs:
                    continue
                seen_dirs.add(dir_key)
                def _on_walk_error(err):
                    logger.warning(f"Skipping unreadable directory {err.filename}: {err}")
                for root, _, files in os.walk(dir_norm, followlinks=False, onerror=_on_walk_error):
                    root_key = canonical_path_key(root)
                    if root_key in seen_dirs and root_key != dir_key:
                        continue
                    seen_dirs.add(root_key)
                    for f in sorted(files):
                        _add_if_new(os.path.join(root, f))
            else:
                try:
                    entries = sorted(os.listdir(dir_norm))
                except OSError as e:
                    logger.warning(f"Skipping unreadable directory {dir_norm}: {e}")
                    continue
                for f in entries:
                    path = os.path.join(dir_norm, f)
                    if os.path.isfile(path):
                        _add_if_new(path)

        total = len(image_paths)
        if total == 0:
            return []

        processed_records = []

        # 2. Process each image (batch SQLite commits; skip caching failures)
        try:
            for i, path in enumerate(image_paths):
                if self.cancel_flag:
                    break

                stats = get_file_stats(path)
                if stats.get('error'):
                    logger.warning(f"Skipping unreadable file (stat failed): {path}")
                    if progress_callback:
                        progress_callback(i + 1, total, path)
                    continue

                if stats.get('cloud_only'):
                    logger.warning(f"Skipping OneDrive online-only file (not downloaded): {path}")
                    if progress_callback:
                        progress_callback(i + 1, total, path)
                    continue

                size = stats['size']
                mod_time = stats['modified']

                # Check cache first
                cached = self.db.get_cached_info(path, size, mod_time)

                if cached:
                    record = {
                        'filepath': path,
                        'file_size': size,
                        'modified_time': mod_time,
                        **cached
                    }
                else:
                    # Must calculate fresh
                    sha256 = get_file_hash(path)
                    meta = extract_metadata(path)

                    # Perceptual hashes require loading the image
                    img = load_image_safe(path)
                    if img:
                        phash, dhash, ahash = get_perceptual_hashes(img)
                    else:
                        phash, dhash, ahash = "", "", ""

                    record = {
                        'filepath': path,
                        'file_size': size,
                        'modified_time': mod_time,
                        'sha256': sha256,
                        'phash': phash,
                        'dhash': dhash,
                        'ahash': ahash,
                        'width': meta['width'],
                        'height': meta['height'],
                        'format': meta['format']
                    }

                    # Cache only successful full results (batched commit)
                    self.db.update_cached_info(
                        path, size, mod_time, sha256, phash, dhash, ahash,
                        meta['width'], meta['height'], meta['format'],
                        commit=False,
                    )

                processed_records.append(record)

                if progress_callback:
                    progress_callback(i + 1, total, path)
        finally:
            self.db.flush()
            if not self.cancel_flag:
                self.db.prune_missing_under(directories, recursive=recursive)

        return processed_records

    def analyze_similarity(self, records: list, exact_only: bool = False,
                           sim_threshold: float = 85.0, progress_callback=None):
        """
        Analyzes similarity between processed records.

        Returns:
            exact_groups: list of groups with byte-identical files (SHA-256 match)
            visual_groups: list of groups with visually similar files (perceptual hash match).
                           Each exact-duplicate group is represented ONLY by its single
                           best-ranked copy so secondary exact copies never overlap.
            similarity_matrix: all pairs above threshold
        """
        # Do NOT reset cancel event here — cancel() may have been called before Phase 2
        if self._cancel_event.is_set():
            return [], [], []

        # 1. Exact duplicates by SHA-256
        exact_groups = group_exact_duplicates(records)

        if exact_only:
            return exact_groups, [], []

        # Exclude secondary members of exact-duplicate groups from visual matching;
        # keep only the single best representative of each exact group.
        excluded_secondary_keys = set()
        for g in exact_groups:
            _, others = rank_group(g)
            for o in others:
                k = canonical_path_key(o.get('filepath', ''))
                if k:
                    excluded_secondary_keys.add(k)

        # 2. Filter: only records with valid perceptual hashes, excluding exact secondaries
        valid_records = []
        seen_valid_keys = set()
        for r in records:
            if not (r.get('phash') and r.get('dhash')):
                continue
            k = canonical_path_key(r.get('filepath', ''))
            if not k or k in excluded_secondary_keys or k in seen_valid_keys:
                continue
            seen_valid_keys.add(k)
            valid_records.append(r)

        n = len(valid_records)
        similarity_matrix = []

        total_comparisons = max(1, (n * (n - 1)) // 2)
        comparisons_done = 0

        for i in range(n):
            if self.cancel_flag:
                break

            r1 = valid_records[i]
            for j in range(i + 1, n):
                if self.cancel_flag:
                    break

                r2 = valid_records[j]
                sim = calculate_combined_similarity(
                    r1['phash'], r2['phash'],
                    r1['dhash'], r2['dhash'],
                    r1.get('ahash', ''), r2.get('ahash', '')
                )

                if sim >= sim_threshold:
                    similarity_matrix.append((r1['filepath'], r2['filepath'], sim))

                comparisons_done += 1

                if comparisons_done % 5000 == 0 and progress_callback:
                    progress_callback(comparisons_done, total_comparisons, "Comparing images...")

        # 3. Group deduplicated representatives by visual similarity
        visual_groups = group_similar_images(valid_records, similarity_matrix, sim_threshold)

        return exact_groups, visual_groups, similarity_matrix

    def cancel(self):
        self._cancel_event.set()
