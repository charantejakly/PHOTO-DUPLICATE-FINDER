import logging
import os
from typing import Callable, Optional

import send2trash

from core.hash_engine import get_file_hash
from core.paths import canonical_path_key, is_cloud_only_stat, normalize_path

logger = logging.getLogger(__name__)


def find_fully_selected_groups(
    selected_keys: set[str],
    labeled_groups: list[tuple[str, list[dict]]],
) -> list[str]:
    """
    Returns labels of groups where EVERY unique photo in the group is selected
    for deletion (leaving 0 surviving copies).
    """
    blocked = []
    for label, records in labeled_groups:
        group_keys = {
            canonical_path_key(r.get("filepath", ""))
            for r in records
            if r.get("filepath")
        }
        if not group_keys:
            continue
        if group_keys.issubset(selected_keys):
            blocked.append(label)
    return blocked


def verify_file_before_trash(
    record: dict,
    verify_sha256: bool = True,
) -> tuple[bool, str]:
    """
    Re-checks a file right before moving it to the Recycle Bin.
    Returns (ok, reason). Never deletes anything.
    """
    filepath = record.get("filepath", "")
    if not filepath:
        return False, "Missing file path"

    norm = normalize_path(filepath)
    if not os.path.lexists(norm):
        return False, "File no longer exists"
    if os.path.islink(norm):
        return False, "Refusing to delete symbolic link directly"
    if not os.path.isfile(norm):
        return False, "Path is not a regular file"

    try:
        st = os.stat(norm)
    except OSError as e:
        return False, f"Cannot inspect file: {e}"

    if is_cloud_only_stat(st):
        return False, "File is OneDrive online-only (not downloaded locally)"

    expected_size = record.get("file_size")
    if expected_size is not None and st.st_size != expected_size:
        return False, f"File size changed since scan ({expected_size} -> {st.st_size} bytes)"

    expected_mtime = record.get("modified_time")
    if expected_mtime is not None and abs(st.st_mtime - expected_mtime) > 1e-3:
        return False, "File modified time changed since scan"

    expected_sha = record.get("sha256")
    if verify_sha256 and expected_sha:
        current_sha = get_file_hash(norm)
        if not current_sha:
            return False, "Could not re-read file to verify hash"
        if current_sha != expected_sha:
            return False, "File content hash changed since scan"

    return True, "OK"


def recycle_verified_files(
    records_to_delete: list[dict],
    labeled_groups: list[tuple[str, list[dict]]],
    trash_fn: Optional[Callable[[str], None]] = None,
    verify_sha256: bool = True,
) -> dict:
    """
    Safely moves verified files to the OS Recycle Bin (never permanently deletes).
    Hard-blocks if any group would have 0 remaining copies.

    Returns dict with keys:
      blocked_groups: list[str]
      recycled: list[str] (original filepaths)
      failed: list[tuple[str, str]]  (filepath, reason)
    """
    selected_keys = {
        canonical_path_key(r.get("filepath", ""))
        for r in records_to_delete
        if r.get("filepath")
    }
    blocked = find_fully_selected_groups(selected_keys, labeled_groups)
    if blocked:
        return {"blocked_groups": blocked, "recycled": [], "failed": []}

    sender = trash_fn if trash_fn is not None else send2trash.send2trash
    recycled = []
    failed = []
    seen_keys = set()

    for record in records_to_delete:
        fp = record.get("filepath", "")
        key = canonical_path_key(fp)
        if not key or key in seen_keys:
            continue
        seen_keys.add(key)

        ok, reason = verify_file_before_trash(record, verify_sha256=verify_sha256)
        if not ok:
            failed.append((fp, reason))
            continue

        norm = normalize_path(fp)
        try:
            sender(norm)
            recycled.append(fp)
        except Exception as e:
            logger.error(f"Failed to move {norm} to Recycle Bin: {e}")
            failed.append((fp, str(e)))

    return {"blocked_groups": [], "recycled": recycled, "failed": failed}
