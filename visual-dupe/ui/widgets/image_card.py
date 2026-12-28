import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
)

from ui.theme import checkbox_qss, format_file_size, get_theme
from workers.thumbnail_worker import ThumbnailTask, get_thumbnail_pool


class ImageCard(QFrame):
    selection_changed = Signal(bool, str)  # is_checked, filepath
    compare_requested = Signal(dict)       # candidate record

    def __init__(
        self,
        record: dict,
        is_recommended: bool = False,
        match_similarity: float = None,
        is_indirect: bool = False,
        exact_copy_count: int = 0,
        theme: dict | None = None,
        lazy_load: bool = False,
        parent=None,
    ):
        super().__init__(parent)
        self.record = record
        self.filepath = record['filepath']
        self.is_recommended = is_recommended
        self.match_similarity = match_similarity
        self.is_indirect = is_indirect
        self.is_direct_match = not is_indirect
        self.exact_copy_count = exact_copy_count
        self._theme = theme or get_theme("dark")
        self._thumbnail_task = None
        self._thumbnail_loaded_or_started = False
        self._alive = True

        self.setFocusPolicy(Qt.StrongFocus)
        self.setup_ui()
        self.apply_theme(self._theme)

        if not lazy_load:
            self.load_thumbnail()

    def setup_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(6)

        self.setFixedWidth(244)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Preferred)

        # Large crisp thumbnail
        self.lbl_thumb = QLabel("Loading...")
        self.lbl_thumb.setAlignment(Qt.AlignCenter)
        self.lbl_thumb.setFixedSize(222, 146)
        self.lbl_thumb.setCursor(Qt.PointingHandCursor)
        self.lbl_thumb.setToolTip("Double-click to compare side-by-side")
        main_layout.addWidget(self.lbl_thumb, alignment=Qt.AlignCenter)

        # Primary badge (Keep / Exact / Direct / Indirect)
        self._lbl_badge = None
        if self.is_recommended:
            extra = ""
            if self.exact_copy_count > 0:
                noun = "copy" if self.exact_copy_count == 1 else "copies"
                extra = f"  ·  +{self.exact_copy_count} exact {noun}"
            self._lbl_badge = QLabel(f"✓ KEEP{extra}")
            self._lbl_badge.setToolTip(
                "Recommended best copy to keep based on resolution, format, and file size."
            )
            self._badge_role = "keep"
        elif self.is_indirect:
            sim_txt = f" ({self.match_similarity:.1f}%)" if self.match_similarity is not None else ""
            self._lbl_badge = QLabel(f"⚠ Indirect{sim_txt}")
            self._lbl_badge.setToolTip(
                "Grouped through another photo (chain match), not directly matching 'Keep'. "
                "Excluded from auto-selection."
            )
            self._badge_role = "warn"
        elif self.match_similarity is not None:
            if self.match_similarity >= 99.95:
                self._lbl_badge = QLabel("100% Exact match")
                self._badge_role = "exact"
            else:
                self._lbl_badge = QLabel(f"{self.match_similarity:.1f}% Direct match")
                self._badge_role = "sim"
        else:
            self._badge_role = None

        if self._lbl_badge is not None:
            self._lbl_badge.setAlignment(Qt.AlignCenter)
            self._lbl_badge.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            main_layout.addWidget(self._lbl_badge)

        # Filename checkbox (elided cleanly with full tooltip)
        filename = os.path.basename(self.filepath)
        self.checkbox = QCheckBox(filename)
        self.checkbox.setToolTip(self.filepath)
        self.checkbox.setAccessibleName(f"Select {filename} for Recycle Bin")
        self.checkbox.toggled.connect(self._on_check_toggled)
        main_layout.addWidget(self.checkbox)

        # Metadata line
        w = self.record.get('width', 0)
        h = self.record.get('height', 0)
        fmt = self.record.get('format', 'UNKNOWN') or 'UNKNOWN'
        size_txt = format_file_size(self.record.get('file_size', 0))
        self._lbl_meta = QLabel(f"{w} × {h}  ·  {size_txt}  ·  {fmt}")
        self._lbl_meta.setToolTip(self.filepath)
        main_layout.addWidget(self._lbl_meta)

        # Elided folder path line
        folder = os.path.dirname(self.filepath)
        self._lbl_path = QLabel()
        self._lbl_path.setToolTip(self.filepath)
        elided_folder = self._lbl_path.fontMetrics().elidedText(folder, Qt.ElideMiddle, 220)
        self._lbl_path.setText(elided_folder)
        main_layout.addWidget(self._lbl_path)

    def apply_theme(self, theme: dict):
        self._theme = theme
        self._refresh_card_border()
        t = theme
        if not self._thumbnail_loaded_or_started or self.lbl_thumb.pixmap() is None or self.lbl_thumb.pixmap().isNull():
            self.lbl_thumb.setStyleSheet(
                f"background-color: {t['surface']}; border: 1px solid {t['border']}; "
                f"border-radius: 8px; color: {t['text_muted']}; font-size: 11px;"
            )
        if self._lbl_badge is not None and self._badge_role:
            r = self._badge_role
            self._lbl_badge.setStyleSheet(
                f"background: {t[f'{r}_bg']}; color: {t[f'{r}_text']}; "
                f"border: 1px solid {t[f'{r}_border']}; border-radius: 6px; "
                "padding: 3px 6px; font-size: 10px; font-weight: 800;"
            )
        self.checkbox.setStyleSheet(
            checkbox_qss(t, accent=t["exact"]) + "QCheckBox { font-size: 12px; font-weight: 700; }"
        )
        self._lbl_meta.setStyleSheet(f"font-size: 11px; color: {t['text_sec']}; border: none;")
        self._lbl_path.setStyleSheet(f"font-size: 10px; color: {t['text_muted']}; border: none;")

    def _refresh_card_border(self):
        t = self._theme
        if not self.isEnabled():
            bd_color = t["border"]
            bw = "1px"
            bg = t["disabled_bg"]
        elif self.checkbox.isChecked():
            bd_color = t["exact"]
            bw = "2px"
            bg = t["surface_alt"]
        elif self.is_recommended:
            bd_color = t["keep"]
            bw = "2px"
            bg = t["surface_alt"]
        else:
            bd_color = t["border"]
            bw = "1px"
            bg = t["surface_alt"]

        self.setStyleSheet(
            f"ImageCard {{ background-color: {bg}; border-radius: 12px; border: {bw} solid {bd_color}; }}"
            f"ImageCard:focus {{ border: 2px solid {t['sim']}; }}"
            "QLabel { background: transparent; border: none; }"
        )

    def ensure_thumbnail_loaded(self):
        if not self._thumbnail_loaded_or_started and self._alive:
            self.load_thumbnail()

    def load_thumbnail(self):
        if self._thumbnail_loaded_or_started or not self._alive:
            return
        self._thumbnail_loaded_or_started = True
        task = ThumbnailTask(self.filepath, size=(222, 146))
        task.signals.thumbnail_ready.connect(self._set_thumbnail)
        task.signals.thumbnail_failed.connect(self._set_thumbnail_failed)
        self._thumbnail_task = task
        get_thumbnail_pool().start(task)

    def cancel_thumbnail(self):
        self._alive = False
        if self._thumbnail_task is not None:
            self._thumbnail_task.cancel()
            try:
                self._thumbnail_task.signals.thumbnail_ready.disconnect(self._set_thumbnail)
            except (TypeError, RuntimeError):
                pass
            try:
                self._thumbnail_task.signals.thumbnail_failed.disconnect(self._set_thumbnail_failed)
            except (TypeError, RuntimeError):
                pass
            self._thumbnail_task = None

    def _set_thumbnail(self, filepath: str, qimg: QImage):
        if not self._alive or filepath != self.filepath or qimg.isNull():
            return
        pixmap = QPixmap.fromImage(qimg)
        if not pixmap.isNull():
            self.lbl_thumb.setText("")
            self.lbl_thumb.setStyleSheet(
                f"background-color: {self._theme['surface']}; border: none; border-radius: 8px;"
            )
            self.lbl_thumb.setPixmap(
                pixmap.scaled(222, 146, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            )

    def _set_thumbnail_failed(self, filepath: str):
        if not self._alive or filepath != self.filepath:
            return
        t = self._theme
        self.lbl_thumb.setText("Preview\nunavailable")
        self.lbl_thumb.setStyleSheet(
            f"background-color: {t['surface']}; border: 1px solid {t['border']}; "
            f"border-radius: 8px; color: {t['exact_text']}; font-size: 11px;"
        )

    def _on_check_toggled(self, checked: bool):
        self._refresh_card_border()
        self.selection_changed.emit(checked, self.filepath)

    def set_checked(self, state: bool):
        self.checkbox.setChecked(state)

    def is_checked(self) -> bool:
        return self.checkbox.isChecked()

    def set_recycled(self):
        self.set_checked(False)
        self.setEnabled(False)
        self.checkbox.setText(f"[Recycled] {os.path.basename(self.filepath)}")
        self._refresh_card_border()

    def mouseDoubleClickEvent(self, event):
        if self.isEnabled():
            self.compare_requested.emit(self.record)
        super().mouseDoubleClickEvent(event)

    def keyPressEvent(self, event):
        if not self.isEnabled():
            return super().keyPressEvent(event)
        if event.key() == Qt.Key_Space:
            self.checkbox.toggle()
            event.accept()
            return
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.compare_requested.emit(self.record)
            event.accept()
            return
        super().keyPressEvent(event)
