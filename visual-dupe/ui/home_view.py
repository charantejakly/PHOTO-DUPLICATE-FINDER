from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QListWidget, QProgressBar, QFileDialog, QFrame,
    QCheckBox, QDoubleSpinBox
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from config.settings import app_settings, validate_threshold
from core.paths import canonical_path_key, normalize_path
import os


class HomeView(QWidget):
    start_scan = Signal(list)  # emits list of directory paths

    def __init__(self, parent=None):
        super().__init__(parent)
        self.directories = {}  # canonical_path_key -> normalized display path
        self.setAcceptDrops(True)
        self._setup_ui()

    def _setup_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(60, 40, 60, 40)
        root.setSpacing(16)
        root.setAlignment(Qt.AlignCenter)

        # ── Title ────────────────────────────────────────────────────────
        lbl_title = QLabel("VISUAL DUPE")
        lbl_title.setStyleSheet(
            "font-size: 52px; font-weight: 900; color: #00BCD4; letter-spacing: 4px;"
        )
        lbl_title.setAlignment(Qt.AlignCenter)
        root.addWidget(lbl_title)

        lbl_subtitle = QLabel(
            "Find duplicate and visually similar images\n"
            "— by what they actually look like, not their filenames."
        )
        lbl_subtitle.setStyleSheet("font-size: 15px; color: #888888;")
        lbl_subtitle.setAlignment(Qt.AlignCenter)
        root.addWidget(lbl_subtitle)

        root.addSpacing(20)

        # ── Folder list ──────────────────────────────────────────────────
        lbl_folders = QLabel("Folders to scan:")
        lbl_folders.setStyleSheet("font-size: 13px; color: #CCCCCC;")
        root.addWidget(lbl_folders)

        self.list_folders = QListWidget()
        self.list_folders.setStyleSheet("""
            QListWidget {
                background-color: #1A1A1E;
                border: 1px solid #333340;
                border-radius: 6px;
                padding: 4px;
                color: #DDDDDD;
                font-size: 12px;
            }
            QListWidget::item:selected {
                background: #00374A;
            }
        """)
        root.addWidget(self.list_folders)

        # ── Folder action buttons ────────────────────────────────────────
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        btn_add = QPushButton("+ Add Folder")
        btn_add.setStyleSheet(
            "QPushButton { background:#1A3A4A; color:#00BCD4; border:1px solid #00677A; "
            "border-radius:5px; padding:7px 20px; font-size:13px; }"
            "QPushButton:hover { background:#1E4A5A; }"
        )
        btn_add.clicked.connect(self._add_folder)
        btn_row.addWidget(btn_add)

        btn_remove = QPushButton("Remove Selected")
        btn_remove.setStyleSheet(
            "QPushButton { background:#2A2A2E; color:#AAAAAA; border:1px solid #444; "
            "border-radius:5px; padding:7px 20px; font-size:13px; }"
            "QPushButton:hover { background:#3A3A3E; }"
        )
        btn_remove.clicked.connect(self._remove_selected_folder)
        btn_row.addWidget(btn_remove)

        btn_row.addStretch()

        # ── Inline scan options ──────────────────────────────────────────
        lbl_thr = QLabel("Similarity:")
        lbl_thr.setStyleSheet("font-size: 12px; color: #CCCCCC;")
        btn_row.addWidget(lbl_thr)

        self.spin_threshold = QDoubleSpinBox()
        self.spin_threshold.setRange(50.0, 100.0)
        self.spin_threshold.setSingleStep(1.0)
        self.spin_threshold.setSuffix("%")
        self.spin_threshold.setValue(validate_threshold(app_settings.get("similar_threshold", 85.0)))
        self.spin_threshold.setStyleSheet(
            "QDoubleSpinBox { background:#1A1A1E; color:#E0E0E0; border:1px solid #444; "
            "border-radius:4px; padding:4px 8px; }"
        )
        self.spin_threshold.valueChanged.connect(lambda v: app_settings.set("similar_threshold", v))
        btn_row.addWidget(self.spin_threshold)

        self.chk_subfolders = QCheckBox("Include subfolders")
        self.chk_subfolders.setChecked(bool(app_settings.get("include_subfolders", True)))
        self.chk_subfolders.setStyleSheet("font-size: 12px; color: #CCCCCC;")
        self.chk_subfolders.toggled.connect(lambda checked: app_settings.set("include_subfolders", checked))
        btn_row.addWidget(self.chk_subfolders)

        root.addLayout(btn_row)

        # ── Scan button ──────────────────────────────────────────────────
        root.addSpacing(10)

        self.btn_scan = QPushButton("SCAN IMAGES")
        self.btn_scan.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #00838F, stop:1 #00ACC1);
                color: #000000;
                font-size: 18px;
                font-weight: bold;
                border-radius: 8px;
                padding: 16px 40px;
                min-width: 220px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #00939F, stop:1 #00BCD4);
            }
            QPushButton:disabled {
                background: #333340;
                color: #666666;
            }
        """)
        self.btn_scan.clicked.connect(self._on_start_scan)
        scan_row = QHBoxLayout()
        scan_row.setAlignment(Qt.AlignCenter)
        scan_row.addWidget(self.btn_scan)
        root.addLayout(scan_row)

        # ── Progress section (hidden by default) ─────────────────────────
        self._progress_frame = QFrame()
        self._progress_frame.setStyleSheet(
            "QFrame { background: #1A1A1E; border-radius: 8px; border: 1px solid #333340; }"
        )
        prog_layout = QVBoxLayout(self._progress_frame)
        prog_layout.setContentsMargins(16, 12, 16, 12)
        prog_layout.setSpacing(8)

        self.lbl_progress = QLabel("Ready")
        self.lbl_progress.setStyleSheet("font-size: 13px; color: #CCCCCC;")
        self.lbl_progress.setAlignment(Qt.AlignCenter)
        prog_layout.addWidget(self.lbl_progress)

        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(True)
        self.progress_bar.setStyleSheet("""
            QProgressBar {
                background: #2A2A2E;
                border-radius: 4px;
                height: 16px;
                text-align: center;
                color: white;
                font-size: 11px;
            }
            QProgressBar::chunk {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #00838F, stop:1 #00BCD4);
                border-radius: 4px;
            }
        """)
        prog_layout.addWidget(self.progress_bar)

        self.btn_cancel = QPushButton("Cancel Scan")
        self.btn_cancel.setStyleSheet(
            "QPushButton { background:#2A1010; color:#FF8080; border:1px solid #5A2020; "
            "border-radius:4px; padding:5px 14px; font-size:12px; }"
            "QPushButton:hover { background:#3A1515; }"
        )
        prog_layout.addWidget(self.btn_cancel, alignment=Qt.AlignCenter)

        self._progress_frame.setVisible(False)
        root.addWidget(self._progress_frame)

        self.lbl_status = QLabel("")
        self.lbl_status.setStyleSheet("font-size: 12px; color: #FFB74D;")
        self.lbl_status.setAlignment(Qt.AlignCenter)
        self.lbl_status.setVisible(False)
        root.addWidget(self.lbl_status)

        # ── Privacy note ─────────────────────────────────────────────────
        root.addStretch()
        lbl_privacy = QLabel("Your images never leave this device. All processing is 100% local.")
        lbl_privacy.setStyleSheet("font-size: 11px; color: #444455;")
        lbl_privacy.setAlignment(Qt.AlignCenter)
        root.addWidget(lbl_privacy)

    # ── Drag and Drop ────────────────────────────────────────────────────
    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent):
        added = []
        skipped_files = 0
        for url in event.mimeData().urls():
            path = url.toLocalFile()
            if os.path.isdir(path):
                added.append(path)
            else:
                skipped_files += 1
        self.add_directories(added)
        if skipped_files:
            self.show_status(f"Ignored {skipped_files} dropped file(s); please drop folders.")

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

    # ── Scan control ──────────────────────────────────────────────────────
    def _on_start_scan(self):
        if not self.directories:
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.warning(self, "No Folders", "Please add at least one folder to scan.")
            return

        self.btn_scan.setEnabled(False)
        self.btn_cancel.setEnabled(True)
        self.lbl_status.setVisible(False)
        self._progress_frame.setVisible(True)
        self.progress_bar.setValue(0)
        self.progress_bar.setMaximum(0)  # Indeterminate while discovering
        self.lbl_progress.setText("Discovering images...")

        self.start_scan.emit(list(self.directories.values()))

    def update_progress(self, current: int, total: int, text: str):
        # Show only filename, not full path (handle both / and \ on Windows)
        display = os.path.basename(text) if ("/" in text or "\\" in text) else text
        self.lbl_progress.setText(display)
        if total > 0:
            self.progress_bar.setMaximum(total)
            self.progress_bar.setValue(current)
        else:
            self.progress_bar.setMaximum(0)  # Keep indeterminate

    def show_status(self, message: str):
        self.lbl_status.setText(message)
        self.lbl_status.setVisible(bool(message))

    def reset_ui(self):
        self.btn_scan.setEnabled(True)
        self.btn_cancel.setEnabled(True)
        self._progress_frame.setVisible(False)
        self.progress_bar.setValue(0)
        self.lbl_progress.setText("Ready")
