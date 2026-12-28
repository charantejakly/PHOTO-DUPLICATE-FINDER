import shutil
from pathlib import Path

from PIL import Image, ImageDraw
import numpy as np

from core.paths import canonical_path_key
from core.ranking import rank_group
from core.scanner import Scanner


def _make_photo(seed: int, size=(400, 300)) -> Image.Image:
    rng = np.random.RandomState(seed)
    arr = rng.randint(20, 230, (size[1], size[0], 3), dtype=np.uint8)
    img = Image.fromarray(arr, "RGB")
    draw = ImageDraw.Draw(img)
    for _ in range(6):
        x0, x1 = sorted(rng.randint(0, size[0], 2).tolist())
        y0, y1 = sorted(rng.randint(0, size[1], 2).tolist())
        c = tuple(rng.randint(0, 255, 3).tolist())
        draw.rectangle([x0, y0, x1, y1], fill=c)
    return img


def test_exact_secondaries_excluded_from_visual_groups(tmp_path: Path):
    base = _make_photo(42)
    a = tmp_path / "a.jpg"
    b = tmp_path / "b.jpg"
    c = tmp_path / "c.jpg"
    resized = tmp_path / "resized.jpg"
    other = tmp_path / "other.jpg"

    base.save(a, "JPEG", quality=95)
    shutil.copy2(a, b)
    shutil.copy2(a, c)
    base.resize((200, 150), Image.Resampling.LANCZOS).save(resized, "JPEG", quality=90)
    _make_photo(999).save(other, "JPEG", quality=95)

    scanner = Scanner(db_path=str(tmp_path / "cache.db"))
    records = scanner.scan_directories([str(tmp_path)], recursive=False)
    exact_groups, visual_groups, _ = scanner.analyze_similarity(records, sim_threshold=85.0)

    assert len(exact_groups) == 1
    assert len(exact_groups[0]) == 3
    rep, others = rank_group(exact_groups[0])
    other_keys = {canonical_path_key(o["filepath"]) for o in others}
    rep_key = canonical_path_key(rep["filepath"])

    assert len(visual_groups) == 1
    vis_keys = {canonical_path_key(r["filepath"]) for r in visual_groups[0]}
    # Zero secondary overlap!
    assert vis_keys.isdisjoint(other_keys)
    # Only the single representative + the resized copy
    assert vis_keys == {rep_key, canonical_path_key(str(resized))}


def test_results_view_syncs_rep_checkbox_and_deduplicates_space(tmp_path: Path):
    from PySide6.QtWidgets import QApplication
    from ui.results_view import ResultsView

    _ = QApplication.instance() or QApplication([])
    h = "0000000000000000"
    ra = {"filepath": str(tmp_path / "a.jpg"), "sha256": "s1", "phash": h, "dhash": h, "ahash": h, "width": 1000, "height": 1000, "file_size": 1000, "format": "JPEG"}
    rb = {"filepath": str(tmp_path / "b.jpg"), "sha256": "s1", "phash": h, "dhash": h, "ahash": h, "width": 1000, "height": 1000, "file_size": 1000, "format": "JPEG"}
    rc = {"filepath": str(tmp_path / "c.jpg"), "sha256": "s2", "phash": h, "dhash": h, "ahash": h, "width": 500, "height": 500, "file_size": 400, "format": "JPEG"}

    rv = ResultsView([[ra, rb]], [[ra, rc]], [ra, rb, rc], threshold=85.0)
    # Total recoverable = b (1000) + c (400) = 1400 bytes, NEVER double-counting a or b!
    assert rv._calculate_recoverable_space() == 1400
    rep_key = canonical_path_key(ra["filepath"])
    assert rv.exact_copy_counts[rep_key] == 1
    assert len(rv._cards_by_key[rep_key]) == 2

    # Checking rep in Exact group must automatically sync rep card in Visual group
    c1, c2 = rv._cards_by_key[rep_key]
    c1.set_checked(True)
    assert c2.is_checked() is True
    assert rep_key in rv.selected_files
    c2.set_checked(False)
    assert c1.is_checked() is False
    assert rep_key not in rv.selected_files
    rv.close()
