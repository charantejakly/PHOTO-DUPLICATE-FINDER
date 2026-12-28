import os
import re

from core.paths import canonical_path_key

FORMAT_RANK = {
    'TIFF': 6,
    'TIF': 6,
    'PNG': 5,
    'HEIC': 4,
    'HEIF': 4,
    'JPEG': 3,
    'JPG': 3,
    'WEBP': 3,
    'BMP': 2,
}

_COPY_NAME_RE = re.compile(
    r'(\(\d+\)|[-_\s]copy(\s*\d*)?|[-_\s]duplicate|[-_\s]final)+$',
    re.IGNORECASE,
)


def _looks_like_copy_filename(filepath: str) -> bool:
    stem = os.path.splitext(os.path.basename(filepath))[0].strip()
    return bool(_COPY_NAME_RE.search(stem))


def format_rank(fmt: str | None) -> int:
    return FORMAT_RANK.get((fmt or "").upper(), 0)


def rank_sort_key(record: dict) -> tuple:
    """
    Deterministic descending sort key (higher is better; final path tie-breaker uses ascending order via sort).
    Priority:
      1. Resolution (uncapped pixel count)
      2. Format preference (TIFF/PNG > HEIC/HEIF > JPEG/WEBP > BMP > UNKNOWN)
      3. File size (tie-breaker within the same resolution and format)
      4. Clean filename (prefer non-copy names)
      5. Has EXIF DateTimeOriginal
      6. Shorter path length
    """
    width = max(0, int(record.get('width') or 0))
    height = max(0, int(record.get('height') or 0))
    pixels = width * height
    fmt_score = format_rank(record.get('format'))
    file_size = max(0, int(record.get('file_size') or 0))
    fp = record.get('filepath', '') or ''
    not_copy = 0 if _looks_like_copy_filename(fp) else 1
    has_exif_date = 1 if record.get('exif_date') else 0
    return (pixels, fmt_score, file_size, not_copy, has_exif_date, -len(fp))


def calculate_quality_score(record: dict) -> float:
    """
    Numeric display score (0-100) aligned with rank_sort_key:
    resolution dominates (0-70, monotonic without hard 4K tie via asymptotic curve),
    format preference (0-20), file size tie-breaker (0-10).
    """
    width = max(0, int(record.get('width') or 0))
    height = max(0, int(record.get('height') or 0))
    pixels = width * height
    # Smoothly approaches 70 without capping 12MP/48MP photos to identical scores
    ref_pixels = 3840 * 2160
    res_score = 70.0 * (pixels / (pixels + ref_pixels)) if pixels > 0 else 0.0

    fmt_score = (format_rank(record.get('format')) / 6.0) * 20.0

    file_size = max(0, int(record.get('file_size') or 0))
    ref_size = 5 * 1024 * 1024
    size_score = 10.0 * (file_size / (file_size + ref_size)) if file_size > 0 else 0.0

    return round(res_score + fmt_score + size_score, 4)


def rank_group(group: list[dict]) -> tuple[dict | None, list[dict]]:
    """
    Takes a group of duplicate/similar images and returns (recommended_keep, others).
    Uses exact lexicographic rank_sort_key with deterministic canonical path tie-breaking.
    """
    if not group:
        return None, []

    # Sort ascending by path first so ties resolve deterministically
    by_path = sorted(group, key=lambda r: canonical_path_key(r.get('filepath', '')))
    # Then stable-sort descending by rank_sort_key
    ranked = sorted(by_path, key=rank_sort_key, reverse=True)
    return ranked[0], ranked[1:]
