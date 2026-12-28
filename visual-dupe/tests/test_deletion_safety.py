import os
import time
from pathlib import Path

from core.deletion import (
    find_fully_selected_groups,
    recycle_verified_files,
    verify_file_before_trash,
)
from core.hash_engine import get_file_hash
from core.paths import canonical_path_key


def _make_record(path: Path) -> dict:
    st = os.stat(path)
    return {
        "filepath": str(path),
        "file_size": st.st_size,
        "modified_time": st.st_mtime,
        "sha256": get_file_hash(str(path)),
    }


def test_blocks_deleting_every_copy_in_group(tmp_path: Path):
    f1 = tmp_path / "a.jpg"
    f2 = tmp_path / "b.jpg"
    f1.write_bytes(b"imgdata")
    f2.write_bytes(b"imgdata")
    r1, r2 = _make_record(f1), _make_record(f2)
    groups = [("Group #1 • EXACT DUPLICATE", [r1, r2])]

    trashed = []
    res = recycle_verified_files([r1, r2], groups, trash_fn=trashed.append)
    assert res["blocked_groups"] == ["Group #1 • EXACT DUPLICATE"]
    assert res["recycled"] == []
    assert trashed == []
    assert f1.exists() and f2.exists()


def test_allows_deleting_duplicate_when_one_copy_remains(tmp_path: Path):
    f1 = tmp_path / "keep.jpg"
    f2 = tmp_path / "dup.jpg"
    f1.write_bytes(b"imgdata")
    f2.write_bytes(b"imgdata")
    r1, r2 = _make_record(f1), _make_record(f2)
    groups = [("Group #1 • EXACT DUPLICATE", [r1, r2])]

    trashed = []
    res = recycle_verified_files([r2], groups, trash_fn=trashed.append)
    assert res["blocked_groups"] == []
    assert res["recycled"] == [str(f2)]
    assert res["failed"] == []
    assert len(trashed) == 1
    assert canonical_path_key(trashed[0]) == canonical_path_key(str(f2))


def test_verify_rejects_modified_or_missing_or_swapped_file(tmp_path: Path):
    f_missing = tmp_path / "missing.jpg"
    f_missing.write_bytes(b"12345")
    r_missing = _make_record(f_missing)
    f_missing.unlink()
    ok, reason = verify_file_before_trash(r_missing)
    assert not ok and "no longer exists" in reason.lower()

    f_mod = tmp_path / "mod.jpg"
    f_mod.write_bytes(b"12345")
    r_mod = _make_record(f_mod)
    f_mod.write_bytes(b"123456789")
    ok, reason = verify_file_before_trash(r_mod)
    assert not ok and "size changed" in reason.lower()

    # Same size, different bytes, same mtime
    f_swap = tmp_path / "swap.jpg"
    f_swap.write_bytes(b"AAAAA")
    r_swap = _make_record(f_swap)
    orig_mtime = r_swap["modified_time"]
    f_swap.write_bytes(b"BBBBB")
    os.utime(f_swap, (orig_mtime, orig_mtime))
    ok, reason = verify_file_before_trash(r_swap, verify_sha256=True)
    assert not ok and "hash changed" in reason.lower()

    # Mtime changed alone
    f_time = tmp_path / "time.jpg"
    f_time.write_bytes(b"CCCCC")
    r_time = _make_record(f_time)
    os.utime(f_time, (orig_mtime + 10, orig_mtime + 10))
    ok, reason = verify_file_before_trash(r_time)
    assert not ok and "modified time changed" in reason.lower()


def test_blocks_cross_group_all_copies_deleted(tmp_path: Path):
    a, b, c = tmp_path / "a.jpg", tmp_path / "b.jpg", tmp_path / "c.jpg"
    for p, data in [(a, b"exact"), (b, b"exact"), (c, b"visual")]:
        p.write_bytes(data)
    ra, rb, rc = _make_record(a), _make_record(b), _make_record(c)
    groups = [
        ("Group #1 • EXACT", [ra, rb]),
        ("Group #2 • VISUAL", [ra, rc]),
    ]
    blocked = find_fully_selected_groups(
        {canonical_path_key(str(a)), canonical_path_key(str(b))}, groups
    )
    assert blocked == ["Group #1 • EXACT"]
