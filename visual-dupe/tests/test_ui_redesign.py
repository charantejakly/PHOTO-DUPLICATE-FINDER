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
    assert bool(dlg.windowState() & Qt.WindowMaximized)
    assert bool(dlg.windowFlags() & Qt.WindowMaximizeButtonHint)
    dw, dh = dlg._preview_decode_size()
    assert dw >= 1600 and dh >= 1200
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


def test_compare_overlay_blend_and_pixel_diff_math():
    from PySide6.QtGui import QColor, QImage
    from ui.widgets.compare_dialog import build_overlay_blend, build_pixel_diff

    # Use odd width (33) to catch any Qt 4-byte row padding bugs!
    a = QImage(33, 20, QImage.Format_RGB888)
    a.fill(QColor(0, 0, 0))
    b = QImage(33, 20, QImage.Format_RGB888)
    b.fill(QColor(100, 200, 50))

    blend0 = build_overlay_blend(a, b, 0.0)
    assert blend0.pixelColor(5, 5).getRgb()[:3] == (0, 0, 0)
    blend1 = build_overlay_blend(a, b, 1.0)
    assert blend1.pixelColor(5, 5).getRgb()[:3] == (100, 200, 50)
    blend50 = build_overlay_blend(a, b, 0.5)
    r, g, bl = blend50.pixelColor(5, 5).getRgb()[:3]
    assert 48 <= r <= 52 and 98 <= g <= 102 and 23 <= bl <= 27

    # Identical images -> 0% changed, pure black diff
    diff_same, stats_same = build_pixel_diff(b, b, gain=4.0)
    assert stats_same["pct_changed"] == 0.0
    assert stats_same["mean_diff"] == 0.0
    assert diff_same.pixelColor(10, 10).getRgb()[:3] == (0, 0, 0)

    # Single changed pixel with mismatched candidate resolution
    c = QImage(66, 40, QImage.Format_RGB888)
    c.fill(QColor(0, 0, 0))
    c.setPixelColor(10, 10, QColor(20, 0, 0))
    c.setPixelColor(11, 10, QColor(20, 0, 0))
    diff_img, stats_diff = build_pixel_diff(a, c, gain=4.0)
    assert diff_img.size() == a.size()
    assert stats_diff["pct_changed"] > 0.0
    assert stats_diff["max_diff"] > 0


def test_compare_dialog_overlay_mode_ui_and_checkbox_sync(tmp_path: Path):
    _ = QApplication.instance() or QApplication([])
    p_keep = tmp_path / "k.jpg"
    p_cand = tmp_path / "c.jpg"
    _make_gen_img(p_keep, (20, 120, 200), (320, 240))
    _make_gen_img(p_cand, (200, 60, 80), (320, 240))

    r_keep = _rec(p_keep, "sk", "0" * 16, (320, 240), p_keep.stat().st_size, "PNG")
    r_cand = _rec(p_cand, "sc", "0" * 16, (320, 240), p_cand.stat().st_size, "JPEG")
    match_info = {
        canonical_path_key(str(p_keep)): {"similarity": 100.0, "is_direct": True, "is_indirect": False},
        canonical_path_key(str(p_cand)): {"similarity": 92.0, "is_direct": True, "is_indirect": False},
    }
    toggled = []
    dlg = CompareDialog(r_keep, [r_cand], match_info, set(), "Group #1", theme=get_theme("dark"))
    dlg.selection_toggled.connect(lambda ch, fp: toggled.append((ch, fp)))

    deadline = time.time() + 3
    while (dlg._keep_qimg is None or dlg._cand_qimg is None) and time.time() < deadline:
        QApplication.processEvents()
        time.sleep(0.02)
    assert dlg._keep_qimg is not None and dlg._cand_qimg is not None

    # Default is Side-by-Side
    assert dlg._stack.currentIndex() == 0

    # Switch to Overlay Blend mode
    dlg.btn_mode_overlay.click()
    assert dlg._stack.currentIndex() == 1
    assert dlg._overlay_pixmap is not None and not dlg._overlay_pixmap.isNull()
    assert "Pixel-aligned" in dlg._lbl_ov_status.text()

    # Blink flips 50% -> 0% -> 100%
    dlg.btn_blink.click()
    assert dlg.slider_opacity.value() == 0
    dlg.btn_blink.click()
    assert dlg.slider_opacity.value() == 100

    # Switch to Pixel Diff mode
    dlg.btn_ov_diff.click()
    assert dlg._overlay_mode == "diff"
    assert "pixels differ" in dlg._lbl_ov_status.text()
    assert not dlg.slider_diff_gain.isHidden()

    # Checkbox syncs both ways between Overlay and Side-by-Side
    dlg.chk_select_cand_overlay.setChecked(True)
    assert dlg.chk_select_cand.isChecked() is True
    assert toggled[-1] == (True, str(p_cand))

    dlg.btn_mode_side.click()
    dlg.chk_select_cand.setChecked(False)
    assert dlg.chk_select_cand_overlay.isChecked() is False
    assert toggled[-1] == (False, str(p_cand))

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


def test_refresh_rescan_button_appears_after_recycle_and_rescans_same_settings(tmp_path: Path, monkeypatch):
    import ui.results_view as rv_mod
    import ui.main_window as mw_mod
    from core.hash_engine import get_file_hash

    _ = QApplication.instance() or QApplication([])
    p_keep = tmp_path / "keep.jpg"
    p_dup = tmp_path / "dup.jpg"
    _make_gen_img(p_keep, (20, 120, 200), (320, 240))
    p_dup.write_bytes(p_keep.read_bytes())

    st1, st2 = p_keep.stat(), p_dup.stat()
    sha = get_file_hash(str(p_keep))
    r_keep = {**_rec(p_keep, sha, "0" * 16, (320, 240), st1.st_size, "JPEG"), "modified_time": st1.st_mtime}
    r_dup = {**_rec(p_dup, sha, "0" * 16, (320, 240), st2.st_size, "JPEG"), "modified_time": st2.st_mtime}

    # Test 1: button hidden before recycling, stays hidden if user cancels confirmation
    rv = ResultsView([[r_keep, r_dup]], [], [r_keep, r_dup], threshold=91.0, theme=get_theme("dark"))
    assert rv.btn_rescan.isHidden()

    rv.selected_files.add(canonical_path_key(str(p_dup)))
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.No)
    rv._delete_selected()
    assert rv.btn_rescan.isHidden()

    # Test 2: button stays hidden if 0 files actually recycled (all failed)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.Yes)
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: None)
    monkeypatch.setattr(
        rv_mod,
        "recycle_verified_files",
        lambda *a, **k: {"blocked_groups": [], "recycled": [], "failed": [(str(p_dup), "mock fail")]},
    )
    rv._delete_selected()
    assert rv.btn_rescan.isHidden()

    # Test 3: button appears once at least 1 file is recycled, and emits rescan_requested
    monkeypatch.setattr(
        rv_mod,
        "recycle_verified_files",
        lambda *a, **k: {"blocked_groups": [], "recycled": [str(p_dup)], "failed": []},
    )
    emitted = []
    rv.rescan_requested.connect(lambda: emitted.append(True))
    rv._delete_selected()
    assert not rv.btn_rescan.isHidden()
    rv.btn_rescan.click()
    assert emitted == [True]
    rv.cancel_pending_thumbnails()
    rv.close()

    # Test 4: MainWindow._rescan_last re-runs ScanWorker with the exact same dirs, threshold & recursive
    tmp_cfg = tmp_path / "config.json"
    isolated = settings_mod.Settings(str(tmp_cfg))
    isolated.set("similar_threshold", 91.0)
    isolated.set("include_subfolders", False)
    monkeypatch.setattr(mw_mod, "app_settings", isolated)

    captured_calls = []

    class DummyWorker:
        def __init__(self, directories, recursive=True, threshold=85.0, db_path="cache.db"):
            captured_calls.append({
                "directories": list(directories),
                "recursive": recursive,
                "threshold": threshold,
                "db_path": db_path,
            })
            self.is_cancelled = False

            class _Sig:
                def connect(self, fn):
                    pass

            self.progress = _Sig()
            self.finished_scan = _Sig()
            self.error = _Sig()

        def isRunning(self):
            return False

        def start(self):
            pass

        def cancel(self):
            self.is_cancelled = True

        def wait(self, ms=0):
            return True

    monkeypatch.setattr(mw_mod, "ScanWorker", DummyWorker)
    win = MainWindow(db_path=str(tmp_path / "cache.db"))
    win._start_scan([str(tmp_path)])
    # Change app_settings afterwards to confirm _rescan_last uses the exact previous scan settings
    isolated.set("similar_threshold", 70.0)
    isolated.set("include_subfolders", True)
    win._on_scan_finished([[r_keep, r_dup]], [], [r_keep, r_dup])
    assert win._stack.currentWidget() is win._results_view

    win._results_view.rescan_requested.emit()
    assert win._stack.currentWidget() is win._scanning
    assert win._results_view is None
    assert len(captured_calls) == 2
    assert captured_calls[1] == captured_calls[0]
    assert captured_calls[1]["threshold"] == 91.0
    assert captured_calls[1]["recursive"] is False
    assert captured_calls[1]["directories"] == [str(tmp_path)]
    win.close()

