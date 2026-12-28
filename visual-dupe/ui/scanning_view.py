import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ui.theme import get_theme


class ScanningView(QWidget):
    """Dedicated Scanning progress screen (Phase 1 discovery/hashing & Phase 2 comparison)."""

    def __init__(self, theme: dict | None = None, parent=None):
        super().__init__(parent)
        self._theme = theme or get_theme("dark")
        self._last_phase = 1
        self._setup_ui()
        self.apply_theme(self._theme)

    def _setup_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(32, 32, 32, 32)
        root.setAlignment(Qt.AlignCenter)

        self._card = QFrame()
        self._card.setMinimumWidth(500)
        self._card.setMaximumWidth(680)
        self._card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        cl = QVBoxLayout(self._card)
        cl.setContentsMargins(40, 38, 40, 36)
        cl.setSpacing(18)

        self.lbl_phase = QLabel("PHASE 1 OF 2  ·  READING & FINGERPRINTING")
        self.lbl_phase.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        cl.addWidget(self.lbl_phase, alignment=Qt.AlignCenter)

        self.lbl_title = QLabel("Scanning your photos...")
        self.lbl_title.setAlignment(Qt.AlignCenter)
        cl.addWidget(self.lbl_title)

        self.lbl_current = QLabel("Preparing...")
        self.lbl_current.setAlignment(Qt.AlignCenter)
        self.lbl_current.setWordWrap(False)
        cl.addWidget(self.lbl_current)

        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(True)
        self.progress_bar.setFixedHeight(22)
        self.progress_bar.setRange(0, 0)
        cl.addWidget(self.progress_bar)

        metrics_row = QHBoxLayout()
        metrics_row.setSpacing(12)

        self._metric_cards = []
        self._metric_values = []
        self._metric_labels = []
        for label_text in ("Processed", "Total", "Remaining"):
            mc = QFrame()
            ml = QVBoxLayout(mc)
            ml.setContentsMargins(14, 12, 14, 12)
            ml.setSpacing(2)
            val = QLabel("—")
            val.setAlignment(Qt.AlignCenter)
            lbl = QLabel(label_text)
            lbl.setAlignment(Qt.AlignCenter)
            ml.addWidget(val)
            ml.addWidget(lbl)
            metrics_row.addWidget(mc)
            self._metric_cards.append(mc)
            self._metric_values.append(val)
            self._metric_labels.append(lbl)
        cl.addLayout(metrics_row)

        self.lbl_note = QLabel(
            "All processing runs locally. Previously scanned photos are loaded from cache."
        )
        self.lbl_note.setAlignment(Qt.AlignCenter)
        self.lbl_note.setWordWrap(True)
        cl.addWidget(self.lbl_note)

        self.btn_cancel = QPushButton("Cancel Scan  (Esc)")
        self.btn_cancel.setMinimumWidth(190)
        self.btn_cancel.setCursor(Qt.PointingHandCursor)
        self.btn_cancel.setAccessibleName("Cancel Scan")
        cl.addWidget(self.btn_cancel, alignment=Qt.AlignCenter)

        root.addWidget(self._card, alignment=Qt.AlignCenter)

    def apply_theme(self, theme: dict):
        self._theme = theme
        t = theme
        self.setStyleSheet(f"ScanningView {{ background: {t['bg']}; }}")
        self._card.setStyleSheet(
            f"QFrame {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 20px; }}"
        )
        self.lbl_phase.setStyleSheet(
            f"background: {t['primary_bg']}; color: {t['primary_text']}; "
            f"border: 1px solid {t['primary_border']}; border-radius: 12px; "
            "padding: 5px 14px; font-size: 11px; font-weight: 800;"
        )
        self.lbl_title.setStyleSheet(
            f"font-size: 24px; font-weight: 800; color: {t['text']}; border: none;"
        )
        self.lbl_current.setStyleSheet(
            f"font-size: 13px; color: {t['text_muted']}; border: none;"
        )
        self.progress_bar.setStyleSheet(
            f"QProgressBar {{ background: {t['surface_alt']}; border: 1px solid {t['border']}; "
            f"border-radius: 11px; text-align: center; color: {'#FFFFFF' if t['name'] == 'dark' else t['text']}; "
            "font-weight: 800; font-size: 11px; }"
            f"QProgressBar::chunk {{ border-radius: 10px; "
            f"background: qlineargradient(x1:0, y1:0, x2:1, y2:0, "
            f"stop:0 {t['primary']}, stop:0.55 {t['sim']}, stop:1 {t['keep']}); }}"
        )
        val_colors = [t["sim_text"], t["text"], t["keep_text"]]
        for mc, val, lbl, vc in zip(self._metric_cards, self._metric_values, self._metric_labels, val_colors):
            mc.setStyleSheet(
                f"QFrame {{ background: {t['surface_alt']}; border: 1px solid {t['border']}; border-radius: 12px; }}"
            )
            val.setStyleSheet(f"font-size: 20px; font-weight: 800; color: {vc}; border: none;")
            lbl.setStyleSheet(f"font-size: 11px; font-weight: 600; color: {t['text_muted']}; border: none;")
        self.lbl_note.setStyleSheet(f"font-size: 12px; color: {t['text_muted']}; border: none;")
        self.btn_cancel.setStyleSheet(
            f"QPushButton {{ background: {t['exact_bg']}; color: {t['exact_text']}; "
            f"border: 1px solid {t['exact_border']}; border-radius: 10px; "
            "padding: 10px 22px; font-weight: 700; }}"
            f"QPushButton:hover {{ border-color: {t['exact']}; }}"
            f"QPushButton:disabled {{ background: {t['disabled_bg']}; color: {t['disabled_fg']}; "
            f"border-color: {t['border']}; }}"
        )

    def reset(self):
        self._last_phase = 1
        self.btn_cancel.setEnabled(True)
        self.btn_cancel.setText("Cancel Scan  (Esc)")
        self.lbl_phase.setText("PHASE 1 OF 2  ·  READING & FINGERPRINTING")
        self.lbl_title.setText("Scanning your photos...")
        self.lbl_current.setText("Discovering images...")
        self.progress_bar.setRange(0, 0)
        self.progress_bar.setFormat("%p%")
        self._metric_labels[0].setText("Processed")
        self._metric_labels[1].setText("Total Found")
        self._metric_labels[2].setText("Remaining")
        for val in self._metric_values:
            val.setText("—")

    def show_cancelling(self):
        self.btn_cancel.setEnabled(False)
        self.btn_cancel.setText("Cancelling...")
        self.lbl_title.setText("Stopping scan safely...")

    def update_progress(self, current: int, total: int, text: str):
        if "Analyzing" in text or "Comparing" in text:
            self._last_phase = 2
            self.lbl_phase.setText("PHASE 2 OF 2  ·  COMPARING SIMILARITY")
            self.lbl_title.setText("Finding visual matches...")
            self._metric_labels[0].setText("Pairs Checked")
            self._metric_labels[1].setText("Total Pairs")
            self._metric_labels[2].setText("Remaining")
        elif self._last_phase == 1:
            self.lbl_phase.setText("PHASE 1 OF 2  ·  READING & FINGERPRINTING")
            self.lbl_title.setText("Scanning your photos...")

        display = os.path.basename(text) if ("/" in text or "\\" in text) else text
        metrics = self.lbl_current.fontMetrics()
        elided = metrics.elidedText(display, Qt.ElideMiddle, 520)
        self.lbl_current.setText(elided)
        self.lbl_current.setToolTip(text)

        if total > 0:
            self.progress_bar.setRange(0, total)
            self.progress_bar.setValue(min(current, total))
            remaining = max(0, total - current)
            self._metric_values[0].setText(f"{current:,}")
            self._metric_values[1].setText(f"{total:,}")
            self._metric_values[2].setText(f"{remaining:,}")
        else:
            self.progress_bar.setRange(0, 0)
            self._metric_values[0].setText("—")
            self._metric_values[1].setText("—")
            self._metric_values[2].setText("—")
