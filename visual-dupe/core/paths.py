import os
import stat
from typing import Optional

# Windows file attribute flags for OneDrive Files On-Demand / cloud placeholders
FILE_ATTRIBUTE_OFFLINE = getattr(stat, "FILE_ATTRIBUTE_OFFLINE", 0x00001000)
FILE_ATTRIBUTE_RECALL_ON_OPEN = getattr(stat, "FILE_ATTRIBUTE_RECALL_ON_OPEN", 0x00040000)
FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS = getattr(stat, "FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS", 0x00400000)
CLOUD_ONLY_MASK = (
    FILE_ATTRIBUTE_OFFLINE
    | FILE_ATTRIBUTE_RECALL_ON_OPEN
    | FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS
)


def normalize_path(path: str) -> str:
    """Returns an absolute path with OS-native separators and collapsed '..'/'.' segments."""
    if not path:
        return ""
    return os.path.normpath(os.path.abspath(path))


def canonical_path_key(path: str) -> str:
    """
    Returns a stable comparison key for deduplication and caching:
    resolves symlinks/junctions (when possible), normalizes separators, and
    normalizes case on case-insensitive filesystems (Windows).
    """
    if not path:
        return ""
    try:
        resolved = os.path.realpath(path)
    except OSError:
        resolved = os.path.abspath(path)
    return os.path.normcase(os.path.normpath(resolved))


def get_file_identity(path: str) -> Optional[tuple[int, int]]:
    """
    Returns (st_dev, st_ino) for hard-link / symlink-target deduplication,
    or None if unavailable or st_ino is 0.
    """
    try:
        st = os.stat(path)
        if st.st_ino and st.st_dev:
            return (st.st_dev, st.st_ino)
    except OSError:
        pass
    return None


def is_cloud_only_stat(st: os.stat_result) -> bool:
    """Returns True if a stat result indicates an unhydrated cloud placeholder on Windows."""
    attrs = getattr(st, "st_file_attributes", 0)
    return bool(attrs & CLOUD_ONLY_MASK)
