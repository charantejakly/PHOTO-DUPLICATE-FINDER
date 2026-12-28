from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel, QCheckBox
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QImage, QPixmap
from workers.thumbnail_worker import ThumbnailTask, get_thumbnail_pool
import os


class ImageCard(QWidget):
    selection_changed = Signal(bool, str)  # is_checked, filepath

    def __init__(
        self,
        record: dict,
        is_recommended: bool = False,
        match_similarity: float = None,
        is_indirect: bool = False,
        exact_copy_count: int = 0,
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
        self._thumbnail_task = None
        self._alive = True

        self.setup_ui()
        self.load_thumbnail()

    def setup_ui(self):
        # Use a local variable, NOT self.layout (avoids shadowing Qt's layout() method)
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(8, 8, 8, 8)
        main_layout.setSpacing(4)

        self.setStyleSheet("""
            ImageCard {
                background-color: #2A2A2E;
                border-radius: 8px;
                border: 1px solid #3A3A3F;
            }
            QLabel {
                color: #E0E0E0;
                background: transparent;
            }
            QCheckBox {
                color: #FFFFFF;
                background: transparent;
            }
        """)
        self.setMinimumWidth(180)
        self.setMaximumWidth(210)

        # Thumbnail label
        self.lbl_thumb = QLabel()
        self.lbl_thumb.setAlignment(Qt.AlignCenter)
        self.lbl_thumb.setFixedSize(160, 130)
        self.lbl_thumb.setStyleSheet("background-color: #1A1A1E; border-radius: 4px; color: #666;")
        self.lbl_thumb.setText("Loading...")
        main_layout.addWidget(self.lbl_thumb, alignment=Qt.AlignCenter)

        # Recommendation / match status badges
        if self.is_recommended:
            lbl_rec = QLabel("✓ Keep This")
            lbl_rec.setStyleSheet(
                "color: #4CAF50; font-weight: bold; font-size: 11px; "
                "background: #1A3A1A; border-radius: 3px; padding: 2px 4px;"
            )
            lbl_rec.setAlignment(Qt.AlignCenter)
            main_layout.addWidget(lbl_rec)
        elif self.is_indirect:
            sim_txt = f" ({self.match_similarity:.1f}%)" if self.match_similarity is not None else ""
            lbl_ind = QLabel(f"⚠ Indirect match{sim_txt}")
            lbl_ind.setToolTip(
                "Grouped through another photo (chain match), not directly matching 'Keep This'. "
                "Excluded from auto-selection."
            )
            lbl_ind.setStyleSheet(
                "color: #FFB74D; font-weight: bold; font-size: 10px; "
                "background: #3A2A10; border: 1px solid #805500; border-radius: 3px; padding: 2px 4px;"
            )
            lbl_ind.setAlignment(Qt.AlignCenter)
            main_layout.addWidget(lbl_ind)
        elif self.match_similarity is not None:
            lbl_sim = QLabel(f"{self.match_similarity:.1f}% match")
            lbl_sim.setStyleSheet(
                "color: #00BCD4; font-size: 10px; "
                "background: #0D2A30; border-radius: 3px; padding: 1px 4px;"
            )
            lbl_sim.setAlignment(Qt.AlignCenter)
            main_layout.addWidget(lbl_sim)

        if self.exact_copy_count > 0:
            noun = "copy" if self.exact_copy_count == 1 else "copies"
            lbl_exact = QLabel(f"+{self.exact_copy_count} exact {noun}")
            lbl_exact.setToolTip("Best representative of an Exact Duplicate group.")
            lbl_exact.setStyleSheet(
                "color: #80DEEA; font-size: 10px; "
                "background: #103038; border-radius: 3px; padding: 1px 4px;"
            )
            lbl_exact.setAlignment(Qt.AlignCenter)
            main_layout.addWidget(lbl_exact)

        # Filename checkbox (used for selection)
        filename = os.path.basename(self.filepath)
        self.checkbox = QCheckBox(filename)
        self.checkbox.setStyleSheet("font-size: 10px; font-weight: bold;")
        self.checkbox.toggled.connect(self._on_check_toggled)
        main_layout.addWidget(self.checkbox)

        # Image details
        w = self.record.get('width', 0)
        h = self.record.get('height', 0)
        size_mb = self.record.get('file_size', 0) / (1024 * 1024)
        fmt = self.record.get('format', 'UNKNOWN')
        details = f"{w} × {h}  |  {_format_file_size(self.record.get('file_size', 0))}\n{fmt}\n{self.filepath}"

        lbl_details = QLabel(details)
        lbl_details.setStyleSheet("font-size: 9px; color: #AAAAAA;")
        lbl_details.setWordWrap(True)
        lbl_details.setToolTip(self.filepath)
        main_layout.addWidget(lbl_details)

    def load_thumbnail(self):
        task = ThumbnailTask(self.filepath, size=(160, 130))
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
        # Convert QImage -> QPixmap safely on the GUI thread
        pixmap = QPixmap.fromImage(qimg)
        if not pixmap.isNull():
            self.lbl_thumb.setText("")
            self.lbl_thumb.setPixmap(
                pixmap.scaled(160, 130, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            )

    def _set_thumbnail_failed(self, filepath: str):
        if not self._alive or filepath != self.filepath:
            return
        self.lbl_thumb.setText("Preview\nunavailable")
        self.lbl_thumb.setStyleSheet(
            "background-color: #1A1A1E; border-radius: 4px; color: #996666; font-size: 10px;"
        )

    def _on_check_toggled(self, checked: bool):
        self.selection_changed.emit(checked, self.filepath)

    def set_checked(self, state: bool):
        self.checkbox.setChecked(state)

    def is_checked(self) -> bool:
        return self.checkbox.isChecked()


def _format_file_size(size_bytes: int) -> str:
    if size_bytes < 1024:
        return f"{size_bytes} B"
    if size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    return f"{size_bytes / (1024 * 1024):.1f} MB"
