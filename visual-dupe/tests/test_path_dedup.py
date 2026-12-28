import os
import subprocess
from pathlib import Path

from PIL import Image

from core.grouping import group_exact_duplicates, group_similar_images
from core.paths import canonical_path_key
from core.scanner import Scanner


def _make_img(path: Path, color=(120, 60, 200), size=(200, 150)):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color).save(path, "JPEG", quality=95)


def test_scanner_deduplicates_overlapping_folders_slashes_and_case(tmp_path: Path):
    parent = tmp_path / "Photos"
    child = parent / "2026"
    img_path = child / "only_copy.jpg"
    _make_img(img_path)

    fwd = str(parent).replace("\\", "/")
    upper_child = str(child).upper()
    db_path = tmp_path / "cache.db"
    scanner = Scanner(db_path=str(db_path))

    records = scanner.scan_directories([str(parent), str(child), fwd, upper_child], recursive=True)
    assert len(records) == 1
    exact_groups, visual_groups, _ = scanner.analyze_similarity(records, sim_threshold=85.0)
    assert exact_groups == []
    assert visual_groups == []


def test_scanner_deduplicates_hard_link_to_same_file(tmp_path: Path):
    src = tmp_path / "a" / "orig.jpg"
    link = tmp_path / "b" / "hardlink.jpg"
    _make_img(src)
    link.parent.mkdir(parents=True, exist_ok=True)
    os.link(src, link)

    scanner = Scanner(db_path=str(tmp_path / "cache.db"))
    records = scanner.scan_directories([str(tmp_path)], recursive=True)
    assert len(records) == 1
    exact_groups, _, _ = scanner.analyze_similarity(records, sim_threshold=85.0)
    assert exact_groups == []


def test_scanner_deduplicates_junction_or_symlink_dir(tmp_path: Path):
    real_dir = tmp_path / "real_photos"
    img_path = real_dir / "pic.jpg"
    _make_img(img_path)
    junc_dir = tmp_path / "junction_photos"
    # Directory junction works on Windows without admin privileges
    res = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(junc_dir), str(real_dir)],
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, res.stderr

    scanner = Scanner(db_path=str(tmp_path / "cache.db"))
    records = scanner.scan_directories([str(real_dir), str(junc_dir)], recursive=True)
    assert len(records) == 1
    exact_groups, _, _ = scanner.analyze_similarity(records, sim_threshold=85.0)
    assert exact_groups == []


def test_grouping_deduplicates_paths_with_slash_and_case_mismatch(tmp_path: Path):
    f = tmp_path / "only.jpg"
    _make_img(f)
    p1 = str(f).replace("\\", "/")
    p2 = str(f).upper()
    records = [
        {"filepath": p1, "sha256": "same", "file_size": 100},
        {"filepath": p2, "sha256": "same", "file_size": 100},
    ]
    assert group_exact_duplicates(records) == []

    sim = [(p1, p2, 100.0)]
    assert group_similar_images(records, sim, threshold=85.0) == []


def test_home_view_deduplicates_directories(tmp_path: Path, qapp=None):
    from PySide6.QtWidgets import QApplication
    from ui.home_view import HomeView

    app = QApplication.instance() or QApplication([])
    home = HomeView()
    d = tmp_path / "Pics"
    d.mkdir()
    home.add_directories([str(d), str(d).replace("\\", "/"), str(d).upper()])
    assert len(home.directories) == 1
    assert canonical_path_key(str(d)) in home.directories
    assert home.list_folders.count() == 1
    del app
