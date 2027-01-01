import os

import numpy as np
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QImage, QKeySequence, QPainter, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSlider,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.paths import canonical_path_key
from ui.theme import checkbox_qss, format_file_size, get_theme
from workers.thumbnail_worker import ThumbnailTask, get_thumbnail_pool


def _qimage_to_rgb_array(qimg: QImage) -> np.ndarray:
    """Converts a QImage to an (H, W, 3) uint8 numpy array, respecting Qt row padding."""
    rgb = qimg.convertToFormat(QImage.Format_RGB888)
    w, h = rgb.width(), rgb.height()
    bpl = rgb.bytesPerLine()
    buf = np.frombuffer(rgb.constBits(), dtype=np.uint8, count=bpl * h)
    return buf.reshape((h, bpl))[:, : w * 3].reshape((h, w, 3)).copy()


def _rgb_array_to_qimage(arr: np.ndarray) -> QImage:
    """Converts an (H, W, 3) uint8 numpy array into an owning QImage (Format_RGB888)."""
    contig = np.ascontiguousarray(arr, dtype=np.uint8)
    h, w, _ = contig.shape
    return QImage(contig.data, w, h, w * 3, QImage.Format_RGB888).copy()


def build_overlay_blend(keep_qimg: QImage, cand_qimg: QImage, opacity: float) -> QImage:
    """
    Produces a pixel-aligned transparent overlay image:
      opacity = 0.0 -> 100% Keep
      opacity = 0.5 -> 50/50 blend
      opacity = 1.0 -> 100% Candidate
    """
    alpha = max(0.0, min(1.0, float(opacity)))
    base = keep_qimg.convertToFormat(QImage.Format_RGB888)
    if alpha <= 0.0:
        return base.copy()

    w, h = base.width(), base.height()
    cand_aligned = cand_qimg.convertToFormat(QImage.Format_RGB888)
    if cand_aligned.size() != base.size():
        cand_aligned = cand_aligned.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    if alpha >= 1.0:
        return cand_aligned.copy()

    out = base.copy()
    painter = QPainter(out)
    painter.setOpacity(alpha)
    painter.drawImage(0, 0, cand_aligned)
    painter.end()
    return out


def build_pixel_diff(
    keep_qimg: QImage,
    cand_qimg: QImage,
    gain: float = 4.0,
) -> tuple[QImage, dict]:
    """
    Computes pixel-by-pixel absolute difference aligned to Keep's dimensions.
    Identical pixels are pure black; differences are amplified by `gain`.
    Returns (diff_qimg, {'mean_diff': float, 'pct_changed': float, 'max_diff': int}).
    """
    base = keep_qimg.convertToFormat(QImage.Format_RGB888)
    cand_aligned = cand_qimg.convertToFormat(QImage.Format_RGB888)
    if cand_aligned.size() != base.size():
        cand_aligned = cand_aligned.scaled(
            base.width(), base.height(), Qt.IgnoreAspectRatio, Qt.SmoothTransformation
        )

    a = _qimage_to_rgb_array(base).astype(np.int16)
    b = _qimage_to_rgb_array(cand_aligned).astype(np.int16)
    abs_diff = np.abs(a - b)
    boosted = np.clip(abs_diff.astype(np.float32) * float(gain), 0, 255).astype(np.uint8)

    changed_mask = np.any(abs_diff > 0, axis=2)
    stats = {
        "mean_diff": float(abs_diff.mean()),
        "pct_changed": float(changed_mask.mean() * 100.0),
        "max_diff": int(abs_diff.max()) if abs_diff.size else 0,
    }
    return _rgb_array_to_qimage(boosted), stats


class CompareDialog(QDialog):
    """Maximized compare dialog with Side-by-Side and Overlay (Pixel-to-Pixel) modes."""

    selection_toggled = Signal(bool, str)  # checked, filepath

    def __init__(
        self,
        keep_record: dict,
        candidates: list[dict],
        match_info: dict,
        selected_keys: set[str],
        group_title: str,
        initial_candidate: dict | None = None,
        theme: dict | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.keep_record = keep_record
        self.candidates = candidates
        self.match_info = match_info
        self.selected_keys = selected_keys
        self._group_title = group_title
        self._theme = theme or get_theme("dark")
        self._index = 0
        if initial_candidate is not None:
            for i, c in enumerate(candidates):
                if c is initial_candidate:
                    self._index = i
                    break

        self._active_tasks: list[ThumbnailTask] = []
        self._keep_qimg: QImage | None = None
        self._cand_qimg: QImage | None = None
        self._keep_pixmap: QPixmap | None = None
        self._cand_pixmap: QPixmap | None = None
        self._overlay_pixmap: QPixmap | None = None
        self._diff_cache: dict[tuple[int, int], tuple[QImage, dict]] = {}
        self._compare_mode = "side_by_side"  # "side_by_side" | "overlay"
        self._overlay_mode = "blend"         # "blend" | "diff"
        self._meta_keys: list[tuple[QLabel, QLabel]] = []
        self._syncing_checkbox = False
        self._raw_title = ""
        self._raw_ov_keep = ""
        self._raw_ov_cand = ""

        self.setWindowTitle(f"Compare — {group_title}")
        self.setWindowFlags(
            self.windowFlags()
            | Qt.WindowMaximizeButtonHint
            | Qt.WindowMinimizeButtonHint
            | Qt.WindowCloseButtonHint
        )
        self.setMinimumSize(940, 600)
        screen = (
            parent.screen()
            if (parent is not None and parent.screen() is not None)
            else QApplication.primaryScreen()
        )
        if screen is not None:
            self._avail_geo = screen.availableGeometry()
            self.setGeometry(self._avail_geo)
        else:
            self._avail_geo = None
            self.resize(1400, 860)
        self.setWindowState(self.windowState() | Qt.WindowMaximized)

        self._setup_ui()
        self.apply_theme(self._theme)
        self._load_keep_preview()
        self._show_candidate(self._index)

        QShortcut(QKeySequence(Qt.Key_Left), self, activated=self._prev)
        QShortcut(QKeySequence(Qt.Key_Right), self, activated=self._next)
        QShortcut(QKeySequence(Qt.Key_Escape), self, activated=self.close)
        QShortcut(QKeySequence("O"), self, activated=self._toggle_compare_mode)
        QShortcut(QKeySequence("D"), self, activated=self._toggle_diff_shortcut)
        QShortcut(QKeySequence(Qt.Key_Space), self, activated=self._blink_overlay_shortcut)

    def _setup_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 12, 16, 12)
        root.setSpacing(12)

        # ── Shared header with mode toggle + candidate navigation ────────
        header = QHBoxLayout()
        header.setSpacing(8)
        self._lbl_title = QLabel()
        self._lbl_title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self._lbl_title.setMinimumWidth(120)
        header.addWidget(self._lbl_title, 1)

        self.btn_mode_side = QPushButton("Side-by-Side")
        self.btn_mode_side.setCursor(Qt.PointingHandCursor)
        self.btn_mode_side.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        self.btn_mode_side.setToolTip("Show Keep and Candidate next to each other (O)")
        self.btn_mode_side.clicked.connect(lambda: self.set_compare_mode("side_by_side"))
        header.addWidget(self.btn_mode_side)

        self.btn_mode_overlay = QPushButton("Overlay (Pixel-to-Pixel)")
        self.btn_mode_overlay.setCursor(Qt.PointingHandCursor)
        self.btn_mode_overlay.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        self.btn_mode_overlay.setToolTip("Stack both photos for transparent pixel-to-pixel comparison (O)")
        self.btn_mode_overlay.clicked.connect(lambda: self.set_compare_mode("overlay"))
        header.addWidget(self.btn_mode_overlay)

        header.addSpacing(8)

        self.btn_prev = QPushButton("← Prev")
        self.btn_prev.setCursor(Qt.PointingHandCursor)
        self.btn_prev.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        self.btn_prev.clicked.connect(self._prev)
        header.addWidget(self.btn_prev)

        self.btn_next = QPushButton("Next →")
        self.btn_next.setCursor(Qt.PointingHandCursor)
        self.btn_next.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        self.btn_next.clicked.connect(self._next)
        header.addWidget(self.btn_next)

        self.btn_close = QPushButton("Close  (Esc)")
        self.btn_close.setCursor(Qt.PointingHandCursor)
        self.btn_close.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        self.btn_close.clicked.connect(self.close)
        header.addWidget(self.btn_close)
        root.addLayout(header)

        # ── Stacked body: Side-by-Side | Overlay ─────────────────────────
        self._stack = QStackedWidget()
        self._stack.addWidget(self._build_side_by_side_page())
        self._stack.addWidget(self._build_overlay_page())
        root.addWidget(self._stack, 1)

    def _build_side_by_side_page(self) -> QWidget:
        page = QWidget()
        pair = QHBoxLayout(page)
        pair.setContentsMargins(0, 0, 0, 0)
        pair.setSpacing(18)

        # Left panel: Keep photo
        self._keep_panel = QFrame()
        self._keep_panel.setObjectName("keepPanel")
        kp = QVBoxLayout(self._keep_panel)
        kp.setContentsMargins(12, 10, 12, 10)
        kp.setSpacing(8)

        kh = QHBoxLayout()
        self._lbl_keep_name = QLabel(os.path.basename(self.keep_record["filepath"]))
        self._lbl_keep_name.setToolTip(self.keep_record["filepath"])
        kh.addWidget(self._lbl_keep_name, alignment=Qt.AlignVCenter)
        kh.addStretch()
        self._lbl_keep_badge = QLabel("✓ KEEP  ·  Recommended")
        self._lbl_keep_badge.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        kh.addWidget(self._lbl_keep_badge, alignment=Qt.AlignVCenter)
        kp.addLayout(kh)

        self.lbl_keep_img = QLabel("Loading preview...")
        self.lbl_keep_img.setAlignment(Qt.AlignCenter)
        self.lbl_keep_img.setMinimumSize(380, 260)
        self.lbl_keep_img.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        kp.addWidget(self.lbl_keep_img, 1)

        self._keep_meta_labels = self._build_meta_grid(kp)
        self._lbl_keep_note = QLabel("Protected: recommended photo to keep")
        kp.addWidget(self._lbl_keep_note)
        pair.addWidget(self._keep_panel, 1)

        # Right panel: Candidate photo
        self._cand_panel = QFrame()
        self._cand_panel.setObjectName("candPanel")
        cp = QVBoxLayout(self._cand_panel)
        cp.setContentsMargins(12, 10, 12, 10)
        cp.setSpacing(8)

        ch = QHBoxLayout()
        self._lbl_cand_name = QLabel()
        ch.addWidget(self._lbl_cand_name, alignment=Qt.AlignVCenter)
        ch.addStretch()
        self._lbl_cand_badge = QLabel()
        self._lbl_cand_badge.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        ch.addWidget(self._lbl_cand_badge, alignment=Qt.AlignVCenter)
        cp.addLayout(ch)

        self.lbl_cand_img = QLabel("Loading preview...")
        self.lbl_cand_img.setAlignment(Qt.AlignCenter)
        self.lbl_cand_img.setMinimumSize(380, 260)
        self.lbl_cand_img.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        cp.addWidget(self.lbl_cand_img, 1)

        self._cand_meta_labels = self._build_meta_grid(cp)

        self.chk_select_cand = QCheckBox("Select this copy for Recycle Bin")
        self.chk_select_cand.toggled.connect(self._on_cand_toggled)
        cp.addWidget(self.chk_select_cand)
        pair.addWidget(self._cand_panel, 1)

        return page

    def _build_overlay_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        self._overlay_panel = QFrame()
        self._overlay_panel.setObjectName("overlayPanel")
        ol = QVBoxLayout(self._overlay_panel)
        ol.setContentsMargins(14, 12, 14, 12)
        ol.setSpacing(10)

        # Top overlay info strip
        oh = QHBoxLayout()
        oh.setSpacing(8)
        self._lbl_ov_keep = QLabel()
        oh.addWidget(self._lbl_ov_keep, alignment=Qt.AlignVCenter)
        self._lbl_ov_vs = QLabel("vs")
        self._lbl_ov_vs.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        oh.addWidget(self._lbl_ov_vs, alignment=Qt.AlignVCenter)
        self._lbl_ov_cand = QLabel()
        oh.addWidget(self._lbl_ov_cand, alignment=Qt.AlignVCenter)
        self._lbl_ov_badge = QLabel()
        self._lbl_ov_badge.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        oh.addWidget(self._lbl_ov_badge, alignment=Qt.AlignVCenter)
        oh.addStretch()
        self._lbl_ov_status = QLabel("Loading previews...")
        self._lbl_ov_status.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        oh.addWidget(self._lbl_ov_status, alignment=Qt.AlignVCenter)
        ol.addLayout(oh)

        # Main stacked canvas
        self.lbl_overlay_img = QLabel("Loading overlay preview...")
        self.lbl_overlay_img.setAlignment(Qt.AlignCenter)
        self.lbl_overlay_img.setMinimumSize(480, 300)
        self.lbl_overlay_img.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        ol.addWidget(self.lbl_overlay_img, 1)

        # Controls bar
        ctrl = QHBoxLayout()
        ctrl.setSpacing(10)

        self.btn_ov_blend = QPushButton("Blend")
        self.btn_ov_blend.setCursor(Qt.PointingHandCursor)
        self.btn_ov_blend.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        self.btn_ov_blend.setToolTip("Transparent overlay controlled by Opacity slider")
        self.btn_ov_blend.clicked.connect(lambda: self.set_overlay_mode("blend"))
        ctrl.addWidget(self.btn_ov_blend)

        self.btn_ov_diff = QPushButton("Pixel Diff")
        self.btn_ov_diff.setCursor(Qt.PointingHandCursor)
        self.btn_ov_diff.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        self.btn_ov_diff.setToolTip("Pure black = identical pixels; bright = changed pixels (D)")
        self.btn_ov_diff.clicked.connect(lambda: self.set_overlay_mode("diff"))
        ctrl.addWidget(self.btn_ov_diff)

        ctrl.addSpacing(10)

        self._lbl_slider_left = QLabel("Keep 0%")
        ctrl.addWidget(self._lbl_slider_left)

        self.slider_opacity = QSlider(Qt.Horizontal)
        self.slider_opacity.setRange(0, 100)
        self.slider_opacity.setValue(50)
        self.slider_opacity.setMinimumWidth(220)
        self.slider_opacity.setAccessibleName("Overlay opacity percentage")
        self.slider_opacity.valueChanged.connect(self._on_opacity_changed)
        ctrl.addWidget(self.slider_opacity, 1)

        self._lbl_slider_right = QLabel("Candidate 100%")
        ctrl.addWidget(self._lbl_slider_right)

        self._lbl_slider_val = QLabel("50%")
        self._lbl_slider_val.setFixedWidth(48)
        self._lbl_slider_val.setAlignment(Qt.AlignCenter)
        ctrl.addWidget(self._lbl_slider_val)

        self.btn_blink = QPushButton("Blink / Flip  (Space)")
        self.btn_blink.setCursor(Qt.PointingHandCursor)
        self.btn_blink.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        self.btn_blink.setToolTip("Snap instantly between 0% (Keep) and 100% (Candidate)")
        self.btn_blink.clicked.connect(self._blink_overlay)
        ctrl.addWidget(self.btn_blink)

        # Diff gain slider (visible only in Pixel Diff mode)
        self._diff_spacer = QWidget()
        self._diff_spacer.setVisible(False)
        self._diff_spacer.setStyleSheet("background: transparent; border: none;")
        ctrl.addWidget(self._diff_spacer, 1)

        self._lbl_gain = QLabel("Diff Gain:")
        self._lbl_gain.setVisible(False)
        ctrl.addWidget(self._lbl_gain)

        self.slider_diff_gain = QSlider(Qt.Horizontal)
        self.slider_diff_gain.setRange(1, 12)
        self.slider_diff_gain.setValue(4)
        self.slider_diff_gain.setFixedWidth(180)
        self.slider_diff_gain.setVisible(False)
        self.slider_diff_gain.setToolTip("Amplify faint pixel differences")
        self.slider_diff_gain.valueChanged.connect(self._on_diff_gain_changed)
        ctrl.addWidget(self.slider_diff_gain)

        self._lbl_gain_val = QLabel("4×")
        self._lbl_gain_val.setFixedWidth(34)
        self._lbl_gain_val.setAlignment(Qt.AlignCenter)
        self._lbl_gain_val.setVisible(False)
        ctrl.addWidget(self._lbl_gain_val)

        ol.addLayout(ctrl)

        # Bottom selection row synced with Side-by-Side checkbox
        bot = QHBoxLayout()
        self.chk_select_cand_overlay = QCheckBox("Select this copy for Recycle Bin")
        self.chk_select_cand_overlay.toggled.connect(self._on_cand_toggled)
        bot.addWidget(self.chk_select_cand_overlay)
        bot.addStretch()
        self._lbl_ov_hint = QLabel("Shortcuts: O switch mode · D pixel diff · Space blink · ←/→ prev/next")
        bot.addWidget(self._lbl_ov_hint)
        ol.addLayout(bot)

        layout.addWidget(self._overlay_panel, 1)
        return page

    def _build_meta_grid(self, parent_layout: QVBoxLayout) -> dict[str, QLabel]:
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(5)
        labels = {}
        for r, (key, title) in enumerate([
            ("res", "Resolution"),
            ("size", "File Size"),
            ("format", "Format"),
            ("path", "Folder"),
        ]):
            kl = QLabel(title)
            vl = QLabel("—")
            vl.setWordWrap(False)
            grid.addWidget(kl, r, 0)
            grid.addWidget(vl, r, 1)
            self._meta_keys.append((kl, vl))
            labels[key] = vl
        parent_layout.addLayout(grid)
        return labels

    def apply_theme(self, theme: dict):
        self._theme = theme
        t = theme
        self.setStyleSheet(f"CompareDialog {{ background: {t['bg']}; color: {t['text']}; }}")
        self._lbl_title.setStyleSheet(f"font-size: 16px; font-weight: 800; color: {t['text']};")
        for btn in (self.btn_prev, self.btn_next, self.btn_close, self.btn_blink):
            btn.setStyleSheet(
                f"QPushButton {{ background: {t['surface']}; color: {t['text']}; "
                f"border: 1px solid {t['border_strong']}; border-radius: 8px; "
                "padding: 6px 12px; font-weight: 600; }}"
                f"QPushButton:hover {{ border-color: {t['primary']}; }}"
                f"QPushButton:disabled {{ color: {t['disabled_fg']}; background: {t['disabled_bg']}; }}"
            )
        self._style_mode_buttons()

        self._keep_panel.setStyleSheet(
            f"#keepPanel {{ background: {t['surface']}; border: 2px solid {t['keep']}; border-radius: 16px; }}"
        )
        self._lbl_keep_name.setStyleSheet(f"font-size: 15px; font-weight: 800; color: {t['text']}; border: none;")
        self._lbl_keep_badge.setStyleSheet(
            f"background: {t['keep_bg']}; color: {t['keep_text']}; border: 1px solid {t['keep_border']}; "
            "border-radius: 10px; padding: 4px 12px; font-size: 11px; font-weight: 800;"
        )
        for lbl in (self.lbl_keep_img, self.lbl_cand_img, self.lbl_overlay_img):
            lbl.setStyleSheet(
                f"background: {t['surface_alt']}; border: none; border-radius: 10px; color: {t['text_muted']};"
            )
        self._lbl_keep_note.setStyleSheet(
            f"font-size: 12px; font-weight: 700; color: {t['keep_text']}; border: none;"
        )
        self._lbl_cand_name.setStyleSheet(f"font-size: 15px; font-weight: 800; color: {t['text']}; border: none;")
        for kl, vl in self._meta_keys:
            kl.setStyleSheet(f"font-size: 12px; color: {t['text_muted']}; font-weight: 600; border: none;")
            vl.setStyleSheet(f"font-size: 12px; color: {t['text']}; font-weight: 700; border: none;")

        cb_style = checkbox_qss(t, accent=t["exact"], text_color=t["exact_text"]) + "QCheckBox { font-weight: 700; }"
        self.chk_select_cand.setStyleSheet(cb_style)
        self.chk_select_cand_overlay.setStyleSheet(cb_style)

        self._lbl_ov_keep.setStyleSheet(f"font-size: 12px; font-weight: 700; color: {t['keep_text']}; border: none;")
        self._lbl_ov_vs.setStyleSheet(f"font-size: 12px; font-weight: 700; color: {t['text_muted']}; border: none;")
        self._lbl_ov_cand.setStyleSheet(f"font-size: 12px; font-weight: 700; color: {t['text']}; border: none;")
        self._lbl_ov_status.setStyleSheet(
            f"background: {t['surface_alt']}; color: {t['text_sec']}; border: 1px solid {t['border']}; "
            "border-radius: 8px; padding: 3px 10px; font-size: 11px; font-weight: 700;"
        )
        for lbl in (self._lbl_slider_left, self._lbl_slider_right, self._lbl_gain):
            lbl.setStyleSheet(f"font-size: 12px; color: {t['text_sec']}; font-weight: 600; border: none;")
        for lbl in (self._lbl_slider_val, self._lbl_gain_val):
            lbl.setStyleSheet(
                f"background: {t['sim_bg']}; color: {t['sim_text']}; border: 1px solid {t['sim_border']}; "
                "border-radius: 6px; padding: 2px 6px; font-size: 11px; font-weight: 800;"
            )
        self._lbl_ov_hint.setStyleSheet(f"font-size: 11px; color: {t['text_muted']}; border: none;")

        slider_qss = (
            "QSlider { min-height: 24px; background: transparent; }"
            f"QSlider::groove:horizontal {{ height: 6px; background: {t['border_strong']}; border-radius: 3px; }}"
            f"QSlider::sub-page:horizontal {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, "
            f"stop:0 {t['keep']}, stop:1 {t['sim']}); border-radius: 3px; }}"
            f"QSlider::handle:horizontal {{ width: 14px; height: 14px; margin: -6px 0; border-radius: 9px; "
            f"background: {t['surface']}; border: 2px solid {t['sim']}; }}"
        )
        self.slider_opacity.setStyleSheet(slider_qss)
        self.slider_diff_gain.setStyleSheet(slider_qss)
        self._refresh_cand_style()

    def _style_mode_buttons(self):
        t = self._theme

        def _pill(active: bool) -> str:
            if active:
                return (
                    f"QPushButton {{ background: {t['primary']}; color: #FFFFFF; border: none; "
                    "border-radius: 10px; padding: 6px 14px; font-weight: 800; font-size: 12px; }}"
                )
            return (
                f"QPushButton {{ background: {t['surface']}; color: {t['text_sec']}; "
                f"border: 1px solid {t['border_strong']}; border-radius: 10px; "
                "padding: 6px 14px; font-weight: 700; font-size: 12px; }}"
                f"QPushButton:hover {{ border-color: {t['primary']}; color: {t['text']}; }}"
            )

        self.btn_mode_side.setStyleSheet(_pill(self._compare_mode == "side_by_side"))
        self.btn_mode_overlay.setStyleSheet(_pill(self._compare_mode == "overlay"))
        self.btn_ov_blend.setStyleSheet(_pill(self._overlay_mode == "blend"))
        self.btn_ov_diff.setStyleSheet(_pill(self._overlay_mode == "diff"))

    def _refresh_cand_style(self):
        t = self._theme
        bd = t["exact"] if self.chk_select_cand.isChecked() else t["border_strong"]
        self._cand_panel.setStyleSheet(
            f"#candPanel {{ background: {t['surface']}; border: 2px solid {bd}; border-radius: 16px; }}"
        )
        self._overlay_panel.setStyleSheet(
            f"#overlayPanel {{ background: {t['surface']}; border: 2px solid {bd}; border-radius: 16px; }}"
        )

    # ── Mode switching ───────────────────────────────────────────────────
    def set_compare_mode(self, mode: str):
        if mode not in ("side_by_side", "overlay"):
            return
        self._compare_mode = mode
        self._stack.setCurrentIndex(0 if mode == "side_by_side" else 1)
        self._style_mode_buttons()
        if mode == "overlay":
            self._update_overlay_view()
        QTimer.singleShot(0, self._rescale_previews)

    def _toggle_compare_mode(self):
        self.set_compare_mode("overlay" if self._compare_mode == "side_by_side" else "side_by_side")

    def set_overlay_mode(self, submode: str):
        if submode not in ("blend", "diff"):
            return
        self._overlay_mode = submode
        is_diff = submode == "diff"
        self._lbl_slider_left.setVisible(not is_diff)
        self.slider_opacity.setVisible(not is_diff)
        self._lbl_slider_right.setVisible(not is_diff)
        self._lbl_slider_val.setVisible(not is_diff)
        self.btn_blink.setVisible(not is_diff)
        self._diff_spacer.setVisible(is_diff)
        self._lbl_gain.setVisible(is_diff)
        self.slider_diff_gain.setVisible(is_diff)
        self._lbl_gain_val.setVisible(is_diff)
        self._style_mode_buttons()
        self._update_overlay_view()

    def _toggle_diff_shortcut(self):
        if self._compare_mode == "overlay":
            self.set_overlay_mode("blend" if self._overlay_mode == "diff" else "diff")

    def _blink_overlay(self):
        self.slider_opacity.setValue(0 if self.slider_opacity.value() >= 50 else 100)

    def _blink_overlay_shortcut(self):
        if self._compare_mode == "overlay" and self._overlay_mode == "blend":
            self._blink_overlay()

    def _on_opacity_changed(self, value: int):
        self._lbl_slider_val.setText(f"{value}%")
        if self._compare_mode == "overlay" and self._overlay_mode == "blend":
            self._update_overlay_view()

    def _on_diff_gain_changed(self, value: int):
        self._lbl_gain_val.setText(f"{value}×")
        if self._compare_mode == "overlay" and self._overlay_mode == "diff":
            self._update_overlay_view()

    # ── Preview loading ──────────────────────────────────────────────────
    def _preview_decode_size(self) -> tuple[int, int]:
        if self._avail_geo is not None:
            w = max(1600, min(2560, int(self._avail_geo.width() * 0.9)))
            h = max(1200, min(1920, int(self._avail_geo.height() * 0.9)))
            return (w, h)
        return (1600, 1200)

    def _load_keep_preview(self):
        fp = self.keep_record["filepath"]
        task = ThumbnailTask(fp, size=self._preview_decode_size())
        task.signals.thumbnail_ready.connect(self._on_keep_ready)
        task.signals.thumbnail_failed.connect(self._on_keep_failed)
        self._active_tasks.append(task)
        get_thumbnail_pool().start(task)

    def _show_candidate(self, index: int):
        self._index = index
        cand = self.candidates[index]
        self._raw_title = (
            f"{self._group_title}  ·  {index + 1} / {len(self.candidates)}"
        )
        self._lbl_title.setToolTip(
            f"{self._group_title}  ·  Candidate {index + 1} of {len(self.candidates)}"
        )
        self.btn_prev.setEnabled(index > 0)
        self.btn_next.setEnabled(index < len(self.candidates) - 1)

        cand_name = os.path.basename(cand["filepath"])
        self._lbl_cand_name.setText(cand_name)
        self._lbl_cand_name.setToolTip(cand["filepath"])

        ckey = canonical_path_key(cand["filepath"])
        info = self.match_info.get(ckey, {"similarity": 0.0, "is_indirect": False})
        t = self._theme
        if info["is_indirect"]:
            badge_txt = f"⚠ Indirect match ({info['similarity']:.1f}%)"
            role = "warn"
        elif info["similarity"] >= 99.95:
            badge_txt = "100% Exact match"
            role = "exact"
        else:
            badge_txt = f"{info['similarity']:.1f}% Direct match"
            role = "sim"
        badge_qss = (
            f"background: {t[f'{role}_bg']}; color: {t[f'{role}_text']}; "
            f"border: 1px solid {t[f'{role}_border']}; border-radius: 10px; "
            "padding: 4px 12px; font-size: 11px; font-weight: 800;"
        )
        self._lbl_cand_badge.setText(badge_txt)
        self._lbl_cand_badge.setStyleSheet(badge_qss)
        self._lbl_ov_badge.setText(badge_txt)
        self._lbl_ov_badge.setStyleSheet(badge_qss)

        keep = self.keep_record
        self._raw_ov_keep = (
            f"Keep: {os.path.basename(keep['filepath'])} ({keep.get('width', 0)}×{keep.get('height', 0)})"
        )
        self._raw_ov_cand = (
            f"Candidate: {cand_name} ({cand.get('width', 0)}×{cand.get('height', 0)})"
        )
        self._lbl_ov_keep.setToolTip(f"{keep['filepath']}  ({keep.get('width', 0)}×{keep.get('height', 0)})")
        self._lbl_ov_cand.setToolTip(f"{cand['filepath']}  ({cand.get('width', 0)}×{cand.get('height', 0)})")
        self._update_elided_labels()

        self._populate_meta(keep, cand)

        is_sel = ckey in self.selected_keys
        self._syncing_checkbox = True
        try:
            self.chk_select_cand.setChecked(is_sel)
            self.chk_select_cand_overlay.setChecked(is_sel)
        finally:
            self._syncing_checkbox = False
        self._refresh_cand_style()

        self._cand_qimg = None
        self._cand_pixmap = None
        self._overlay_pixmap = None
        self.lbl_cand_img.setPixmap(QPixmap())
        self.lbl_cand_img.setText("Loading preview...")
        self.lbl_overlay_img.setPixmap(QPixmap())
        self.lbl_overlay_img.setText("Loading overlay preview...")
        self._lbl_ov_status.setText("Loading previews...")

        fp = cand["filepath"]
        task = ThumbnailTask(fp, size=self._preview_decode_size())
        task.signals.thumbnail_ready.connect(self._on_cand_ready)
        task.signals.thumbnail_failed.connect(self._on_cand_failed)
        self._active_tasks.append(task)
        get_thumbnail_pool().start(task)

    def _populate_meta(self, keep: dict, cand: dict):
        kpix = (keep.get("width", 0) or 0) * (keep.get("height", 0) or 0)
        cpix = (cand.get("width", 0) or 0) * (cand.get("height", 0) or 0)
        k_res = f"{keep.get('width', 0)} × {keep.get('height', 0)}" + (" (Higher)" if kpix > cpix else "")
        c_res = f"{cand.get('width', 0)} × {cand.get('height', 0)}" + (" (Higher)" if cpix > kpix else "")

        ksz = keep.get("file_size", 0) or 0
        csz = cand.get("file_size", 0) or 0
        k_sz = format_file_size(ksz) + (" (Larger)" if ksz > csz else "")
        c_sz = format_file_size(csz) + (" (Smaller)" if csz < ksz else "")

        self._keep_meta_labels["res"].setText(k_res)
        self._cand_meta_labels["res"].setText(c_res)
        self._keep_meta_labels["size"].setText(k_sz)
        self._cand_meta_labels["size"].setText(c_sz)
        self._keep_meta_labels["format"].setText(str(keep.get("format") or "UNKNOWN"))
        self._cand_meta_labels["format"].setText(str(cand.get("format") or "UNKNOWN"))

        kdir = os.path.dirname(keep["filepath"])
        cdir = os.path.dirname(cand["filepath"])
        self._keep_meta_labels["path"].setText(
            self._keep_meta_labels["path"].fontMetrics().elidedText(kdir, Qt.ElideMiddle, 560)
        )
        self._keep_meta_labels["path"].setToolTip(keep["filepath"])
        self._cand_meta_labels["path"].setText(
            self._cand_meta_labels["path"].fontMetrics().elidedText(cdir, Qt.ElideMiddle, 560)
        )
        self._cand_meta_labels["path"].setToolTip(cand["filepath"])

    def _on_keep_ready(self, filepath: str, qimg: QImage):
        if filepath != self.keep_record["filepath"] or qimg.isNull():
            return
        self._keep_qimg = qimg
        self._keep_pixmap = QPixmap.fromImage(qimg)
        self._diff_cache.clear()
        self._update_overlay_view()
        self._rescale_previews()

    def _on_keep_failed(self, filepath: str):
        if filepath == self.keep_record["filepath"]:
            self.lbl_keep_img.setText("Preview unavailable")
            self.lbl_overlay_img.setText("Preview unavailable")
            self._lbl_ov_status.setText("Preview failed")

    def _on_cand_ready(self, filepath: str, qimg: QImage):
        if filepath != self.candidates[self._index]["filepath"] or qimg.isNull():
            return
        self._cand_qimg = qimg
        self._cand_pixmap = QPixmap.fromImage(qimg)
        self._update_overlay_view()
        self._rescale_previews()

    def _on_cand_failed(self, filepath: str):
        if filepath == self.candidates[self._index]["filepath"]:
            self.lbl_cand_img.setText("Preview unavailable")
            self.lbl_overlay_img.setText("Preview unavailable")
            self._lbl_ov_status.setText("Preview failed")

    def _update_overlay_view(self):
        if self._keep_qimg is None or self._cand_qimg is None:
            return
        if self._compare_mode != "overlay":
            return

        kw, kh = self._keep_qimg.width(), self._keep_qimg.height()
        cw, ch = self._cand_qimg.width(), self._cand_qimg.height()
        k_ratio = kw / kh if kh else 1.0
        c_ratio = cw / ch if ch else 1.0
        ratio_differs = abs(k_ratio - c_ratio) > 0.02

        if self._overlay_mode == "blend":
            alpha = self.slider_opacity.value() / 100.0
            blended = build_overlay_blend(self._keep_qimg, self._cand_qimg, alpha)
            self._overlay_pixmap = QPixmap.fromImage(blended)
            if ratio_differs:
                self._lbl_ov_status.setText("Aspect ratios differ — aligned to Keep")
            elif (kw, kh) != (cw, ch):
                self._lbl_ov_status.setText(f"Scaled to Keep ({kw}×{kh})")
            else:
                self._lbl_ov_status.setText(f"Pixel-aligned ({kw}×{kh})")
        else:
            gain = self.slider_diff_gain.value()
            cache_key = (self._index, gain)
            if cache_key not in self._diff_cache:
                self._diff_cache[cache_key] = build_pixel_diff(
                    self._keep_qimg, self._cand_qimg, gain=float(gain)
                )
            diff_qimg, stats = self._diff_cache[cache_key]
            self._overlay_pixmap = QPixmap.fromImage(diff_qimg)
            suffix = " · aspect differs" if ratio_differs else ""
            self._lbl_ov_status.setText(
                f"{stats['pct_changed']:.2f}% pixels differ  ·  mean Δ {stats['mean_diff']:.1f}{suffix}"
            )
        self._update_elided_labels()
        self._rescale_previews()

    def _update_elided_labels(self):
        if self._raw_title:
            avail_title = max(
                140,
                self.width()
                - self.btn_mode_side.sizeHint().width()
                - self.btn_mode_overlay.sizeHint().width()
                - self.btn_prev.sizeHint().width()
                - self.btn_next.sizeHint().width()
                - self.btn_close.sizeHint().width()
                - 96,
            )
            self._lbl_title.setText(
                self._lbl_title.fontMetrics().elidedText(self._raw_title, Qt.ElideRight, avail_title)
            )
        if self._raw_ov_keep or self._raw_ov_cand:
            panel_w = self._overlay_panel.width()
            if panel_w < 200:
                panel_w = max(860, self.width() - 36)
            fixed_w = (
                self._lbl_ov_vs.sizeHint().width()
                + self._lbl_ov_badge.sizeHint().width()
                + self._lbl_ov_status.sizeHint().width()
                + 84
            )
            per_label = max(140, (panel_w - fixed_w) // 2)
            if self._raw_ov_keep:
                self._lbl_ov_keep.setText(
                    self._lbl_ov_keep.fontMetrics().elidedText(
                        self._raw_ov_keep, Qt.ElideMiddle, per_label
                    )
                )
            if self._raw_ov_cand:
                self._lbl_ov_cand.setText(
                    self._lbl_ov_cand.fontMetrics().elidedText(
                        self._raw_ov_cand, Qt.ElideMiddle, per_label
                    )
                )

    def _rescale_previews(self):
        if self._keep_pixmap and not self._keep_pixmap.isNull():
            self.lbl_keep_img.setText("")
            self.lbl_keep_img.setPixmap(
                self._keep_pixmap.scaled(
                    self.lbl_keep_img.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation
                )
            )
        if self._cand_pixmap and not self._cand_pixmap.isNull():
            self.lbl_cand_img.setText("")
            self.lbl_cand_img.setPixmap(
                self._cand_pixmap.scaled(
                    self.lbl_cand_img.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation
                )
            )
        if self._overlay_pixmap and not self._overlay_pixmap.isNull():
            self.lbl_overlay_img.setText("")
            self.lbl_overlay_img.setPixmap(
                self._overlay_pixmap.scaled(
                    self.lbl_overlay_img.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation
                )
            )

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self._update_elided_labels)
        QTimer.singleShot(0, self._rescale_previews)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_elided_labels()
        self._rescale_previews()

    def _on_cand_toggled(self, checked: bool):
        if self._syncing_checkbox:
            return
        self._syncing_checkbox = True
        try:
            self.chk_select_cand.setChecked(checked)
            self.chk_select_cand_overlay.setChecked(checked)
        finally:
            self._syncing_checkbox = False
        cand = self.candidates[self._index]
        self._refresh_cand_style()
        self.selection_toggled.emit(checked, cand["filepath"])

    def _prev(self):
        if self._index > 0:
            self._show_candidate(self._index - 1)

    def _next(self):
        if self._index < len(self.candidates) - 1:
            self._show_candidate(self._index + 1)

    def closeEvent(self, event):
        for task in self._active_tasks:
            task.cancel()
        self._active_tasks.clear()
        super().closeEvent(event)
