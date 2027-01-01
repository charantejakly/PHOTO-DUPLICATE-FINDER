import os

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QImage, QKeySequence, QPixmap, QShortcut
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
    QVBoxLayout,
)

from core.paths import canonical_path_key
from ui.theme import checkbox_qss, format_file_size, get_theme
from workers.thumbnail_worker import ThumbnailTask, get_thumbnail_pool


class CompareDialog(QDialog):
    """Side-by-side high-resolution comparison of the recommended Keep photo vs group candidates."""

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
        self._keep_pixmap: QPixmap | None = None
        self._cand_pixmap: QPixmap | None = None

        self.setWindowTitle(f"Side-by-Side Compare — {group_title}")
        self.setWindowFlags(
            self.windowFlags()
            | Qt.WindowMaximizeButtonHint
            | Qt.WindowMinimizeButtonHint
            | Qt.WindowCloseButtonHint
        )
        self.setMinimumSize(940, 600)
        screen = parent.screen() if (parent is not None and parent.screen() is not None) else QApplication.primaryScreen()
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

    def _setup_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 12, 16, 12)
        root.setSpacing(12)

        header = QHBoxLayout()
        self._lbl_title = QLabel()
        header.addWidget(self._lbl_title)
        header.addStretch()

        self.btn_prev = QPushButton("← Prev")
        self.btn_prev.setCursor(Qt.PointingHandCursor)
        self.btn_prev.clicked.connect(self._prev)
        header.addWidget(self.btn_prev)

        self.btn_next = QPushButton("Next →")
        self.btn_next.setCursor(Qt.PointingHandCursor)
        self.btn_next.clicked.connect(self._next)
        header.addWidget(self.btn_next)

        self.btn_close = QPushButton("Close  (Esc)")
        self.btn_close.setCursor(Qt.PointingHandCursor)
        self.btn_close.clicked.connect(self.close)
        header.addWidget(self.btn_close)
        root.addLayout(header)

        pair = QHBoxLayout()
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

        root.addLayout(pair, 1)

    def _build_meta_grid(self, parent_layout: QVBoxLayout) -> dict[str, QLabel]:
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(5)
        labels = {}
        self._meta_keys = getattr(self, "_meta_keys", [])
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
        self._lbl_title.setStyleSheet(f"font-size: 18px; font-weight: 800; color: {t['text']};")
        for btn in (self.btn_prev, self.btn_next, self.btn_close):
            btn.setStyleSheet(
                f"QPushButton {{ background: {t['surface']}; color: {t['text']}; "
                f"border: 1px solid {t['border_strong']}; border-radius: 8px; "
                "padding: 6px 14px; font-weight: 600; }}"
                f"QPushButton:hover {{ border-color: {t['primary']}; }}"
                f"QPushButton:disabled {{ color: {t['disabled_fg']}; background: {t['disabled_bg']}; }}"
            )
        self._keep_panel.setStyleSheet(
            f"#keepPanel {{ background: {t['surface']}; border: 2px solid {t['keep']}; border-radius: 16px; }}"
        )
        self._lbl_keep_name.setStyleSheet(f"font-size: 15px; font-weight: 800; color: {t['text']}; border: none;")
        self._lbl_keep_badge.setStyleSheet(
            f"background: {t['keep_bg']}; color: {t['keep_text']}; border: 1px solid {t['keep_border']}; "
            "border-radius: 10px; padding: 4px 12px; font-size: 11px; font-weight: 800;"
        )
        self.lbl_keep_img.setStyleSheet(
            f"background: {t['surface_alt']}; border: none; border-radius: 10px; color: {t['text_muted']};"
        )
        self.lbl_cand_img.setStyleSheet(
            f"background: {t['surface_alt']}; border: none; border-radius: 10px; color: {t['text_muted']};"
        )
        self._lbl_keep_note.setStyleSheet(
            f"font-size: 12px; font-weight: 700; color: {t['keep_text']}; border: none;"
        )
        self._lbl_cand_name.setStyleSheet(f"font-size: 15px; font-weight: 800; color: {t['text']}; border: none;")
        for kl, vl in self._meta_keys:
            kl.setStyleSheet(f"font-size: 12px; color: {t['text_muted']}; font-weight: 600; border: none;")
            vl.setStyleSheet(f"font-size: 12px; color: {t['text']}; font-weight: 700; border: none;")
        self.chk_select_cand.setStyleSheet(
            checkbox_qss(t, accent=t["exact"], text_color=t["exact_text"]) + "QCheckBox { font-weight: 700; }"
        )
        self._refresh_cand_style()

    def _refresh_cand_style(self):
        t = self._theme
        bd = t["exact"] if self.chk_select_cand.isChecked() else t["border_strong"]
        self._cand_panel.setStyleSheet(
            f"#candPanel {{ background: {t['surface']}; border: 2px solid {bd}; border-radius: 16px; }}"
        )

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
        task.signals.thumbnail_failed.connect(lambda _: self.lbl_keep_img.setText("Preview unavailable"))
        self._active_tasks.append(task)
        get_thumbnail_pool().start(task)

    def _show_candidate(self, index: int):
        self._index = index
        cand = self.candidates[index]
        self._lbl_title.setText(
            f"{self._group_title}  ·  Candidate {index + 1} of {len(self.candidates)}"
        )
        self.btn_prev.setEnabled(index > 0)
        self.btn_next.setEnabled(index < len(self.candidates) - 1)

        self._lbl_cand_name.setText(os.path.basename(cand["filepath"]))
        self._lbl_cand_name.setToolTip(cand["filepath"])

        ckey = canonical_path_key(cand["filepath"])
        info = self.match_info.get(ckey, {"similarity": 0.0, "is_indirect": False})
        t = self._theme
        if info["is_indirect"]:
            self._lbl_cand_badge.setText(f"⚠ Indirect match ({info['similarity']:.1f}%)")
            role = "warn"
        elif info["similarity"] >= 99.95:
            self._lbl_cand_badge.setText("100% Exact match")
            role = "exact"
        else:
            self._lbl_cand_badge.setText(f"{info['similarity']:.1f}% Direct match")
            role = "sim"
        self._lbl_cand_badge.setStyleSheet(
            f"background: {t[f'{role}_bg']}; color: {t[f'{role}_text']}; "
            f"border: 1px solid {t[f'{role}_border']}; border-radius: 10px; "
            "padding: 4px 12px; font-size: 11px; font-weight: 800;"
        )

        self._populate_meta(self.keep_record, cand)

        self.chk_select_cand.blockSignals(True)
        self.chk_select_cand.setChecked(ckey in self.selected_keys)
        self.chk_select_cand.blockSignals(False)
        self._refresh_cand_style()

        self._cand_pixmap = None
        self.lbl_cand_img.setPixmap(QPixmap())
        self.lbl_cand_img.setText("Loading preview...")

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
        self._keep_pixmap = QPixmap.fromImage(qimg)
        self._rescale_previews()

    def _on_cand_ready(self, filepath: str, qimg: QImage):
        if filepath != self.candidates[self._index]["filepath"] or qimg.isNull():
            return
        self._cand_pixmap = QPixmap.fromImage(qimg)
        self._rescale_previews()

    def _on_cand_failed(self, filepath: str):
        if filepath == self.candidates[self._index]["filepath"]:
            self.lbl_cand_img.setText("Preview unavailable")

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

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self._rescale_previews)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._rescale_previews()

    def _on_cand_toggled(self, checked: bool):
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
