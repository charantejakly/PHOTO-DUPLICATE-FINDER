import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QDragEnterEvent, QDragLeaveEvent, QDropEvent, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from config.settings import app_settings, validate_threshold
from core.paths import canonical_path_key, normalize_path
from ui.theme import checkbox_qss, get_theme, similarity_explanation


class _DropZoneFrame(QFrame):
    """Large rounded drag-and-drop area with live hover highlight."""

    folders_dropped = Signal(list)
    files_skipped = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self._dragging = False
        self._theme = get_theme("dark")

    def set_theme(self, theme: dict):
        self._theme = theme
        self._refresh_style()

    def _refresh_style(self):
        t = self._theme
        bg = t["drop_bg_active"] if self._dragging else t["drop_bg"]
        bd = t["drop_border_active"] if self._dragging else t["drop_border"]
        self.setStyleSheet(
            f"_DropZoneFrame {{ background: {bg}; border: 2px dashed {bd}; border-radius: 16px; }}"
        )

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            self._dragging = True
            self._refresh_style()
            event.acceptProposedAction()

    def dragLeaveEvent(self, event: QDragLeaveEvent):
        self._dragging = False
        self._refresh_style()
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QDropEvent):
        self._dragging = False
        self._refresh_style()
        added = []
        skipped = 0
        for url in event.mimeData().urls():
            path = url.toLocalFile()
            if os.path.isdir(path):
                added.append(path)
            else:
                skipped += 1
        if added:
            self.folders_dropped.emit(added)
        if skipped:
            self.files_skipped.emit(skipped)


class HomeView(QWidget):
    start_scan = Signal(list)  # emits normalized directory paths

    def __init__(self, theme: dict | None = None, parent=None):
        super().__init__(parent)
        self._theme = theme or get_theme("dark")
        self.directories: dict[str, str] = {}  # canonical_path_key -> normalized display path
        self.setAcceptDrops(True)
        self._setup_ui()
        self.apply_theme(self._theme)

        # Keyboard shortcuts
        self._sc_scan = QShortcut(QKeySequence("Ctrl+Return"), self)
        self._sc_scan.activated.connect(self._on_start_scan)
        self._sc_scan_enter = QShortcut(QKeySequence("Ctrl+Enter"), self)
        self._sc_scan_enter.activated.connect(self._on_start_scan)
        self._sc_del = QShortcut(QKeySequence(Qt.Key_Delete), self)
        self._sc_del.activated.connect(self._remove_selected_folder)

    def _setup_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 22, 28, 22)
        root.setSpacing(16)

        self.lbl_heading = QLabel("Clean up duplicate photos in seconds")
        root.addWidget(self.lbl_heading)

        self.lbl_sub = QLabel(
            "Add one or more folders below. Visual Dupe compares pixels — not just filenames — and never permanently deletes."
        )
        self.lbl_sub.setWordWrap(True)
        root.addWidget(self.lbl_sub)

        cols = QHBoxLayout()
        cols.setSpacing(22)

        # ── Left column: Drop zone + Selected folders ────────────────────
        left = QVBoxLayout()
        left.setSpacing(14)

        self._drop_zone = _DropZoneFrame()
        self._drop_zone.setMinimumHeight(210)
        self._drop_zone.folders_dropped.connect(self.add_directories)
        self._drop_zone.files_skipped.connect(
            lambda n: self.show_status(f"Ignored {n} dropped file(s); please drop folders.")
        )
        dl = QVBoxLayout(self._drop_zone)
        dl.setAlignment(Qt.AlignCenter)
        dl.setSpacing(10)

        self._lbl_drop_ico = QLabel("↑")
        self._lbl_drop_ico.setAlignment(Qt.AlignCenter)
        self._lbl_drop_ico.setFixedSize(56, 56)
        dl.addWidget(self._lbl_drop_ico, alignment=Qt.AlignCenter)

        self._lbl_drop_title = QLabel("Drop photo folders here")
        self._lbl_drop_title.setAlignment(Qt.AlignCenter)
        dl.addWidget(self._lbl_drop_title)

        self._lbl_drop_sub = QLabel("Supports JPG, PNG, WEBP, BMP, TIFF, HEIC and HEIF")
        self._lbl_drop_sub.setAlignment(Qt.AlignCenter)
        dl.addWidget(self._lbl_drop_sub)

        self.btn_add = QPushButton("+  Choose Folder")
        self.btn_add.setCursor(Qt.PointingHandCursor)
        self.btn_add.setAccessibleName("Choose Folder to Scan")
        self.btn_add.clicked.connect(self._add_folder)
        dl.addWidget(self.btn_add, alignment=Qt.AlignCenter)

        left.addWidget(self._drop_zone)

        # Selected folders card
        self._folders_card = QFrame()
        fcl = QVBoxLayout(self._folders_card)
        fcl.setContentsMargins(16, 14, 16, 14)
        fcl.setSpacing(10)

        fh = QHBoxLayout()
        self._lbl_folders_title = QLabel("Selected folders")
        fh.addWidget(self._lbl_folders_title)

        self._lbl_folder_count = QLabel("0")
        self._lbl_folder_count.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        fh.addWidget(self._lbl_folder_count)
        fh.addStretch()

        self.btn_remove = QPushButton("Remove Selected")
        self.btn_remove.setCursor(Qt.PointingHandCursor)
        self.btn_remove.clicked.connect(self._remove_selected_folder)
        fh.addWidget(self.btn_remove)
        fcl.addLayout(fh)

        self.list_folders = QListWidget()
        self.list_folders.setMinimumHeight(130)
        self.list_folders.setSelectionMode(QListWidget.ExtendedSelection)
        self.list_folders.setAccessibleName("Folders to scan")
        fcl.addWidget(self.list_folders, 1)

        left.addWidget(self._folders_card, 1)
        cols.addLayout(left, 3)

        # ── Right column: Scan Settings card ─────────────────────────────
        self._settings_card = QFrame()
        self._settings_card.setMinimumWidth(320)
        self._settings_card.setMaximumWidth(390)
        rl = QVBoxLayout(self._settings_card)
        rl.setContentsMargins(22, 22, 22, 22)
        rl.setSpacing(16)

        self._lbl_settings_title = QLabel("Scan Settings")
        rl.addWidget(self._lbl_settings_title)

        self.chk_subfolders = QCheckBox("Include subfolders")
        self.chk_subfolders.setChecked(bool(app_settings.get("include_subfolders", True)))
        self.chk_subfolders.toggled.connect(
            lambda checked: app_settings.set("include_subfolders", checked)
        )
        rl.addWidget(self.chk_subfolders)

        self._lbl_sub_desc = QLabel(
            "Scan every nested folder inside the folders you add. Duplicate links and overlapping folders are automatically merged."
        )
        self._lbl_sub_desc.setWordWrap(True)
        rl.addWidget(self._lbl_sub_desc)

        self._sep = QFrame()
        self._sep.setFrameShape(QFrame.HLine)
        self._sep.setFixedHeight(1)
        rl.addWidget(self._sep)

        sim_row = QHBoxLayout()
        self._lbl_sim_prompt = QLabel("How close is a match?")
        sim_row.addWidget(self._lbl_sim_prompt)
        sim_row.addStretch()

        initial_thr = int(round(validate_threshold(app_settings.get("similar_threshold", 85.0))))
        initial_thr = max(50, min(100, initial_thr))

        self._lbl_sim_val = QLabel(f"{initial_thr}%")
        self._lbl_sim_val.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        sim_row.addWidget(self._lbl_sim_val)
        rl.addLayout(sim_row)

        self.slider_threshold = QSlider(Qt.Horizontal)
        self.slider_threshold.setRange(50, 100)
        self.slider_threshold.setValue(initial_thr)
        self.slider_threshold.setSingleStep(1)
        self.slider_threshold.setPageStep(5)
        self.slider_threshold.setAccessibleName("Similarity threshold percentage")
        self.slider_threshold.valueChanged.connect(self._on_threshold_changed)
        rl.addWidget(self.slider_threshold)

        self._hint_box = QFrame()
        hl = QVBoxLayout(self._hint_box)
        hl.setContentsMargins(12, 10, 12, 10)
        hl.setSpacing(4)
        self._lbl_hint_title = QLabel()
        self._lbl_hint_body = QLabel()
        self._lbl_hint_body.setWordWrap(True)
        hl.addWidget(self._lbl_hint_title)
        hl.addWidget(self._lbl_hint_body)
        rl.addWidget(self._hint_box)

        self._lbl_legend = QLabel("Match types you'll see:")
        rl.addWidget(self._lbl_legend)

        lr = QHBoxLayout()
        lr.setSpacing(6)
        self._legend_pills = []
        for text, role in (("EXACT", "exact"), ("SIMILAR", "sim"), ("INDIRECT", "warn")):
            pill = QLabel(text)
            pill.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
            lr.addWidget(pill)
            self._legend_pills.append((pill, role))
        lr.addStretch()
        rl.addLayout(lr)

        rl.addStretch()

        self.btn_scan = QPushButton("Scan Photos  →")
        self.btn_scan.setMinimumHeight(50)
        self.btn_scan.setCursor(Qt.PointingHandCursor)
        self.btn_scan.setAccessibleName("Scan Photos")
        self.btn_scan.clicked.connect(self._on_start_scan)
        rl.addWidget(self.btn_scan)

        self._lbl_kb = QLabel("Shortcut: Ctrl+Enter to scan · Ctrl+T theme")
        self._lbl_kb.setAlignment(Qt.AlignCenter)
        rl.addWidget(self._lbl_kb)

        cols.addWidget(self._settings_card)
        root.addLayout(cols, 1)

        self.lbl_status = QLabel("")
        self.lbl_status.setAlignment(Qt.AlignCenter)
        self.lbl_status.setVisible(False)
        root.addWidget(self.lbl_status)

        self._update_threshold_hint(initial_thr)

    def apply_theme(self, theme: dict):
        self._theme = theme
        t = theme
        self.setStyleSheet(f"HomeView {{ background: {t['bg']}; }}")
        self.lbl_heading.setStyleSheet(f"font-size: 26px; font-weight: 800; color: {t['text']};")
        self.lbl_sub.setStyleSheet(f"font-size: 14px; color: {t['text_sec']};")

        self._drop_zone.set_theme(t)
        self._lbl_drop_ico.setStyleSheet(
            f"font-size: 28px; font-weight: bold; color: {t['primary_text']}; "
            f"background: {t['primary_bg']}; border: 1px solid {t['primary_border']}; border-radius: 28px;"
        )
        self._lbl_drop_title.setStyleSheet(
            f"font-size: 18px; font-weight: 700; color: {t['primary_text']}; border: none;"
        )
        self._lbl_drop_sub.setStyleSheet(f"font-size: 12px; color: {t['text_muted']}; border: none;")
        self.btn_add.setStyleSheet(
            f"QPushButton {{ background: {t['surface']}; color: {t['primary_text']}; "
            f"border: 1px solid {t['primary_border']}; border-radius: 10px; "
            "padding: 9px 22px; font-weight: 700; font-size: 13px; }}"
            f"QPushButton:hover {{ background: {t['primary_bg']}; }}"
        )

        self._folders_card.setStyleSheet(
            f"QFrame {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 14px; }}"
        )
        self._lbl_folders_title.setStyleSheet(
            f"font-size: 13px; font-weight: 700; color: {t['text']}; border: none;"
        )
        self._lbl_folder_count.setStyleSheet(
            f"background: {t['sim_bg']}; color: {t['sim_text']}; border: 1px solid {t['sim_border']}; "
            "border-radius: 10px; padding: 1px 9px; font-size: 11px; font-weight: 700;"
        )
        self.btn_remove.setStyleSheet(
            f"QPushButton {{ background: {t['surface_alt']}; color: {t['text_sec']}; "
            f"border: 1px solid {t['border_strong']}; border-radius: 8px; padding: 5px 12px; font-size: 12px; }}"
            f"QPushButton:hover {{ color: {t['exact_text']}; border-color: {t['exact_border']}; background: {t['exact_bg']}; }}"
        )
        self.list_folders.setStyleSheet(
            f"QListWidget {{ background: {t['surface_alt']}; border: 1px solid {t['border']}; border-radius: 8px; "
            f"padding: 6px; color: {t['text']}; font-size: 13px; }}"
            f"QListWidget::item {{ padding: 8px; border-radius: 6px; }}"
            f"QListWidget::item:selected {{ background: {t['primary_bg']}; color: {t['primary_text']}; }}"
        )

        self._settings_card.setStyleSheet(
            f"QFrame {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 16px; }}"
        )
        self._lbl_settings_title.setStyleSheet(
            f"font-size: 16px; font-weight: 800; color: {t['text']}; border: none;"
        )
        self.chk_subfolders.setStyleSheet(
            checkbox_qss(t, accent=t["primary"]) + "QCheckBox { font-weight: 700; }"
        )
        self._lbl_sub_desc.setStyleSheet(
            f"font-size: 12px; color: {t['text_muted']}; margin-left: 24px; border: none;"
        )
        self._sep.setStyleSheet(f"background: {t['border']}; border: none;")
        self._lbl_sim_prompt.setStyleSheet(f"font-weight: 700; color: {t['text']}; border: none;")
        self._lbl_sim_val.setStyleSheet(
            f"background: {t['sim_bg']}; color: {t['sim_text']}; border: 1px solid {t['sim_border']}; "
            "font-weight: 800; border-radius: 8px; padding: 3px 10px;"
        )
        self.slider_threshold.setStyleSheet(
            f"QSlider::groove:horizontal {{ height: 6px; background: {t['border_strong']}; border-radius: 3px; }}"
            f"QSlider::sub-page:horizontal {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, "
            f"stop:0 {t['primary']}, stop:1 {t['sim']}); border-radius: 3px; }}"
            f"QSlider::handle:horizontal {{ width: 18px; height: 18px; margin: -6px 0; border-radius: 9px; "
            f"background: {t['surface']}; border: 2px solid {t['sim']}; }}"
        )
        self._hint_box.setStyleSheet(
            f"QFrame {{ background: {t['surface_alt']}; border: 1px solid {t['border']}; border-radius: 10px; }}"
        )
        self._lbl_hint_body.setStyleSheet(f"font-size: 12px; color: {t['text_sec']}; border: none;")
        self._lbl_legend.setStyleSheet(
            f"font-size: 11px; font-weight: 700; color: {t['text_muted']}; border: none;"
        )
        for pill, role in self._legend_pills:
            pill.setStyleSheet(
                f"background: {t[f'{role}_bg']}; color: {t[f'{role}_text']}; "
                f"border: 1px solid {t[f'{role}_border']}; border-radius: 8px; "
                "padding: 3px 8px; font-size: 10px; font-weight: 800;"
            )
        self.btn_scan.setStyleSheet(
            f"QPushButton {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, "
            f"stop:0 {t['primary']}, stop:1 {t['primary_end']}); color: #FFFFFF; border: none; "
            "border-radius: 12px; font-size: 16px; font-weight: 800; padding: 12px; }}"
            f"QPushButton:hover {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, "
            f"stop:0 {t['primary_hover']}, stop:1 {t['primary']}); }}"
            f"QPushButton:disabled {{ background: {t['disabled_bg']}; color: {t['disabled_fg']}; }}"
        )
        self._lbl_kb.setStyleSheet(f"font-size: 11px; color: {t['text_muted']}; border: none;")
        self.lbl_status.setStyleSheet(
            f"background: {t['warn_bg']}; color: {t['warn_text']}; border: 1px solid {t['warn_border']}; "
            "border-radius: 10px; padding: 8px 14px; font-size: 12px; font-weight: 600;"
        )
        self._update_threshold_hint(self.slider_threshold.value())

    # ── Drag and drop on entire Home view ────────────────────────────────
    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent):
        added = []
        skipped = 0
        for url in event.mimeData().urls():
            path = url.toLocalFile()
            if os.path.isdir(path):
                added.append(path)
            else:
                skipped += 1
        self.add_directories(added)
        if skipped:
            self.show_status(f"Ignored {skipped} dropped file(s); please drop folders.")

    # ── Folder management ────────────────────────────────────────────────
    def add_directories(self, folder_list: list):
        for folder in folder_list:
            if os.path.isdir(folder):
                norm = normalize_path(folder)
                key = canonical_path_key(norm)
                if key and key not in self.directories:
                    self.directories[key] = norm
        self._refresh_list()

    def _add_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Folder to Scan")
        if folder:
            self.add_directories([folder])

    def _remove_selected_folder(self):
        for item in self.list_folders.selectedItems():
            self.directories.pop(canonical_path_key(item.text()), None)
        self._refresh_list()

    def _refresh_list(self):
        self.list_folders.clear()
        for d in sorted(self.directories.values(), key=canonical_path_key):
            self.list_folders.addItem(d)
        self._lbl_folder_count.setText(str(len(self.directories)))

    # ── Similarity slider ────────────────────────────────────────────────
    def _on_threshold_changed(self, value: int):
        app_settings.set("similar_threshold", float(value))
        self._update_threshold_hint(value)

    def _update_threshold_hint(self, value: int):
        self._lbl_sim_val.setText(f"{value}%")
        heading, body, role = similarity_explanation(value)
        self._lbl_hint_title.setText(heading)
        self._lbl_hint_title.setStyleSheet(
            f"font-size: 12px; font-weight: 700; color: {self._theme[f'{role}_text']}; border: none;"
        )
        self._lbl_hint_body.setText(body)

    # ── Scan control ─────────────────────────────────────────────────────
    def _on_start_scan(self):
        if not self.directories:
            QMessageBox.warning(self, "No Folders", "Please add at least one folder to scan.")
            return
        self.btn_scan.setEnabled(False)
        self.lbl_status.setVisible(False)
        self.start_scan.emit(list(self.directories.values()))

    def show_status(self, message: str):
        self.lbl_status.setText(message)
        self.lbl_status.setVisible(bool(message))

    def reset_ui(self):
        self.btn_scan.setEnabled(True)
