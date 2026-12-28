import os
import time
from pathlib import Path

from PIL import Image, ImageDraw
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMessageBox

import config.settings as settings_mod
from core.paths import canonical_path_key
from ui.home_view import HomeView
from ui.main_window import MainWindow
from ui.results_view import ResultsView
from ui.scanning_view import ScanningView
from ui.theme import get_theme, similarity_explanation
from ui.widgets.compare_dialog import CompareDialog
from ui.widgets.group_widget import GroupWidget


def _make_gen_img(path: Path, color: tuple[int, int, int], size=(320, 240)):
    img = Image.new("RGB", size, color)
    d = ImageDraw.Draw(img)
    d.rectangle([20, 20, size[0] - 40, size[1] - 40], fill=(245, 200, 60))
    d.ellipse([60, 40, 180, 160], fill=(40, 180, 220))
    img.save(path, "JPEG", quality=92)


def _rec(path: Path, sha: str, h: str, size=(320, 240), fsize=50000, fmt="JPEG") -> dict:
    return {
        "filepath": str(path),
        "sha256": sha,
        "phash": h,
        "dhash": h,
        "ahash": h,
        "width": size[0],
        "height": size[1],
        "file_size": fsize,
        "format": fmt,
    }


def test_similarity_plain_word_explanations():
    assert "Nearly identical" in similarity_explanation(98)[0]
    assert "Balanced" in similarity_explanation(85)[0]
    assert "Broad" in similarity_explanation(75)[0]
    assert "Very broad" in similarity_explanation(55)[0]


def test_theme_settings_validation_and_toggle(tmp_path: Path, monkeypatch):
    tmp_cfg = tmp_path / "config.json"
    isolated = settings_mod.Settings(str(tmp_cfg))
    monkeypatch.setattr(settings_mod, "app_settings", isolated)
    import ui.main_window as mw_mod
    import ui.home_view as hv_mod
    monkeypatch.setattr(mw_mod, "app_settings", isolated)
    monkeypatch.setattr(hv_mod, "app_settings", isolated)

    assert settings_mod.validate_theme("LIGHT") == "light"
    assert settings_mod.validate_theme("dark") == "dark"
    assert settings_mod.validate_theme("invalid") == "dark"

    _ = QApplication.instance() or QApplication([])
    win = MainWindow(db_path=str(tmp_path / "cache.db"))
    assert win._theme["name"] == "dark"
    assert win.btn_theme.text() == "Light"

    win.toggle_theme()
    assert win._theme["name"] == "light"
    assert win.btn_theme.text() == "Dark"
    assert isolated.get("theme") == "light"

    win.toggle_theme()
    assert win._theme["name"] == "dark"
    assert isolated.get("theme") == "dark"
    win.close()


def test_scanning_view_phases_and_counts():
    _ = QApplication.instance() or QApplication([])
    sv = ScanningView(theme=get_theme("dark"))
    sv.reset()
    sv.update_progress(40, 100, r"C:\tmp\photo_40.jpg")
    assert sv.progress_bar.maximum() == 100
    assert sv.progress_bar.value() == 40
    assert sv._metric_values[0].text() == "40"
    assert sv._metric_values[1].text() == "100"
    assert sv._metric_values[2].text() == "60"

    sv.update_progress(0, 0, "Analyzing visual similarity...")
    assert "PHASE 2" in sv.lbl_phase.text()
    assert sv.progress_bar.maximum() == 0

    sv.show_cancelling()
    assert not sv.btn_cancel.isEnabled()
    sv.close()


def test_results_lazy_loading_filters_and_safety_across_unrendered_groups(tmp_path: Path, monkeypatch):
    _ = QApplication.instance() or QApplication([])
    exact_groups = []
    all_records = []
    h0 = "0000000000000000"
    # Create 30 exact groups (more than _LAZY_BATCH_SIZE=15)
    for i in range(30):
        p1 = tmp_path / f"g{i}_a.jpg"
        p2 = tmp_path / f"g{i}_b.jpg"
        r1 = _rec(p1, f"sha_{i}", h0, fsize=1000)
        r2 = _rec(p2, f"sha_{i}", h0, fsize=1000)
        exact_groups.append([r1, r2])
        all_records.extend([r1, r2])

    # Add 1 visual group with an indirect chain match
    hb = "00000000000000ff"  # 87.5% vs h0
    hc = "000000000000ffff"  # 75.0% vs h0 (indirect!)
    va = _rec(tmp_path / "v_keep.jpg", "sv1", h0, size=(2000, 1500), fsize=5000, fmt="PNG")
    vb = _rec(tmp_path / "v_dir.jpg", "sv2", hb, size=(1000, 750), fsize=2000)
    vc = _rec(tmp_path / "v_ind.jpg", "sv3", hc, size=(800, 600), fsize=1000)
    visual_groups = [[va, vb, vc]]
    all_records.extend([va, vb, vc])

    rv = ResultsView(exact_groups, visual_groups, all_records, threshold=85.0, theme=get_theme("dark"))
    # Only first 15 groups rendered initially (lazy loading!)
    assert len(rv._group_widgets) == 15
    assert not rv.btn_load_more.isHidden()

    # Load next batch
    rv._render_next_batch()
    assert len(rv._group_widgets) == 30
    rv._render_next_batch()
    assert len(rv._group_widgets) == 31
    assert rv.btn_load_more.isHidden()

    # Filter pills work cleanly
    rv._set_filter("indirect")
    assert len(rv._group_widgets) == 1
    assert rv._group_widgets[0].has_indirect is True
    # Auto-select on indirect group skips chained photo vc!
    rv._group_widgets[0]._select_all_except_best()
    assert canonical_path_key(va["filepath"]) not in rv.selected_files
    assert canonical_path_key(vb["filepath"]) in rv.selected_files
    assert canonical_path_key(vc["filepath"]) not in rv.selected_files

    # Deletion safety hard-blocks deleting EVERY copy in an unrendered exact group!
    rv.selected_files.add(canonical_path_key(exact_groups[29][0]["filepath"]))
    rv.selected_files.add(canonical_path_key(exact_groups[29][1]["filepath"]))
    warned = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args, **kwargs: warned.append(args[1]))
    rv._delete_selected()
    assert warned == ["Cannot Delete All Copies"]

    rv.cancel_pending_thumbnails()
    rv.close()


def test_compare_dialog_syncs_selection_and_cycles_candidates(tmp_path: Path):
    _ = QApplication.instance() or QApplication([])
    p_keep = tmp_path / "keep.jpg"
    p_c1 = tmp_path / "c1.jpg"
    p_c2 = tmp_path / "c2.jpg"
    _make_gen_img(p_keep, (10, 120, 200), (400, 300))
    _make_gen_img(p_c1, (10, 120, 200), (200, 150))
    _make_gen_img(p_c2, (120, 50, 200), (200, 150))

    r_keep = _rec(p_keep, "s1", "0" * 16, (400, 300), p_keep.stat().st_size, "PNG")
    r_c1 = _rec(p_c1, "s2", "0" * 16, (200, 150), p_c1.stat().st_size, "JPEG")
    r_c2 = _rec(p_c2, "s3", "0" * 14 + "ff", (200, 150), p_c2.stat().st_size, "JPEG")

    match_info = {
        canonical_path_key(str(p_keep)): {"similarity": 100.0, "is_direct": True, "is_indirect": False},
        canonical_path_key(str(p_c1)): {"similarity": 95.0, "is_direct": True, "is_indirect": False},
        canonical_path_key(str(p_c2)): {"similarity": 75.0, "is_direct": False, "is_indirect": True},
    }
    selected = set()
    toggled = []

    dlg = CompareDialog(
        r_keep, [r_c1, r_c2], match_info, selected, "Group #1 (SIMILAR)", theme=get_theme("dark")
    )
    dlg.selection_toggled.connect(lambda ch, fp: toggled.append((ch, fp)))
    dlg.chk_select_cand.setChecked(True)
    assert toggled == [(True, str(p_c1))]

    dlg._next()
    assert dlg._index == 1
    assert "Indirect" in dlg._lbl_cand_badge.text()

    dlg._prev()
    assert dlg._index == 0

    deadline = time.time() + 3
    while (dlg._keep_pixmap is None or dlg._cand_pixmap is None) and time.time() < deadline:
        QApplication.processEvents()
        time.sleep(0.02)

    dlg.close()


def test_home_view_keeps_folders_and_slider_sync(tmp_path: Path, monkeypatch):
    tmp_cfg = tmp_path / "config.json"
    isolated = settings_mod.Settings(str(tmp_cfg))
    import ui.home_view as hv_mod
    monkeypatch.setattr(hv_mod, "app_settings", isolated)

    _ = QApplication.instance() or QApplication([])
    home = HomeView(theme=get_theme("dark"))
    d = tmp_path / "pics"
    d.mkdir()
    home.add_directories([str(d)])
    assert home._lbl_folder_count.text() == "1"

    home.slider_threshold.setValue(96)
    assert isolated.get("similar_threshold") == 96.0
    assert "Nearly identical" in home._lbl_hint_title.text()
    home.close()
