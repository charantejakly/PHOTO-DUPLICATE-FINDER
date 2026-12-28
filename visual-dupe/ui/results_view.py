from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QMessageBox, QFrame, QSizePolicy
)
from PySide6.QtCore import Qt, Signal
from ui.widgets.group_widget import GroupWidget
import send2trash
import os


class ResultsView(QWidget):
    go_home = Signal()

    def __init__(self, exact_groups: list, visual_groups: list, records: list, parent=None):
        super().__init__(parent)
        self.exact_groups = exact_groups
        self.visual_groups = visual_groups
        self.records = records
        self.selected_files = set()
        # Build a fast lookup: filepath → record
        self._record_map = {r['filepath']: r for r in records}

        self._setup_ui()

    def _setup_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 12)
        root.setSpacing(10)

        # ── Header ──────────────────────────────────────────────────────
        header_row = QHBoxLayout()

        lbl_title = QLabel("SCAN RESULTS")
        lbl_title.setStyleSheet("font-size: 22px; font-weight: bold; color: #00BCD4;")
        header_row.addWidget(lbl_title)
        header_row.addStretch()

        btn_home = QPushButton("← New Scan")
        btn_home.setStyleSheet(
            "QPushButton { background:#222226; color:#CCCCCC; border:1px solid #444; "
            "border-radius:4px; padding:6px 14px; }"
            "QPushButton:hover { background:#2E2E34; }"
        )
        btn_home.clicked.connect(self.go_home.emit)
        header_row.addWidget(btn_home)

        root.addLayout(header_row)

        # ── Statistics bar ───────────────────────────────────────────────
        total_images = len(self.records)
        exact_count = sum(len(g) for g in self.exact_groups)
        visual_count = sum(len(g) for g in self.visual_groups)
        total_recoverable = self._calculate_recoverable_space()

        stats_text = (
            f"Total Scanned: {total_images}  •  "
            f"Exact Duplicate Groups: {len(self.exact_groups)}  •  "
            f"Visual Similar Groups: {len(self.visual_groups)}  •  "
            f"Recoverable: {total_recoverable / (1024*1024):.1f} MB"
        )
        lbl_stats = QLabel(stats_text)
        lbl_stats.setStyleSheet(
            "font-size: 12px; color: #AAAAAA; background: #1A1A1E; "
            "border-radius: 4px; padding: 6px 10px;"
        )
        root.addWidget(lbl_stats)

        # ── Scroll area with groups ──────────────────────────────────────
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { border: none; background-color: #121212; }")

        container = QWidget()
        container.setStyleSheet("background: #121212;")
        groups_layout = QVBoxLayout(container)
        groups_layout.setAlignment(Qt.AlignTop)
        groups_layout.setSpacing(12)
        groups_layout.setContentsMargins(0, 4, 0, 4)

        group_idx = 1

        # Exact duplicate groups
        if self.exact_groups:
            lbl_exact = QLabel("EXACT DUPLICATES")
            lbl_exact.setStyleSheet(
                "font-size: 16px; font-weight: bold; color: #FF7043; margin-top: 4px;"
            )
            groups_layout.addWidget(lbl_exact)

            for g in self.exact_groups:
                gw = GroupWidget(group_idx, g, "EXACT DUPLICATE", similarity=100.0)
                gw.selection_changed.connect(self._on_selection_changed)
                groups_layout.addWidget(gw)
                group_idx += 1

        # Visual / similar groups
        if self.visual_groups:
            lbl_vis = QLabel("VISUALLY SIMILAR")
            lbl_vis.setStyleSheet(
                "font-size: 16px; font-weight: bold; color: #FFA726; margin-top: 8px;"
            )
            groups_layout.addWidget(lbl_vis)

            for g in self.visual_groups:
                gw = GroupWidget(group_idx, g, "VISUAL DUPLICATE")
                gw.selection_changed.connect(self._on_selection_changed)
                groups_layout.addWidget(gw)
                group_idx += 1

        # Empty state
        if not self.exact_groups and not self.visual_groups:
            lbl_empty = QLabel(
                "No duplicate or similar images found.\n\n"
                "If you expected results, try lowering the similarity threshold in Settings."
            )
            lbl_empty.setAlignment(Qt.AlignCenter)
            lbl_empty.setStyleSheet("font-size: 15px; color: #666666; margin: 60px 0;")
            groups_layout.addWidget(lbl_empty)

        scroll.setWidget(container)
        root.addWidget(scroll)

        # ── Footer action bar ────────────────────────────────────────────
        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setStyleSheet("color: #333333;")
        root.addWidget(sep)

        footer = QHBoxLayout()

        self.lbl_selection = QLabel("No files selected")
        self.lbl_selection.setStyleSheet("font-size: 13px; color: #AAAAAA;")
        footer.addWidget(self.lbl_selection)
        footer.addStretch()

        self.btn_delete = QPushButton("Move Selected to Recycle Bin")
        self.btn_delete.setEnabled(False)
        self.btn_delete.setStyleSheet(
            "QPushButton { background:#6A1515; color:#FFCCCC; font-weight:bold; "
            "border:1px solid #8B2020; border-radius:5px; padding:8px 18px; }"
            "QPushButton:enabled { background:#C62828; color:white; border-color:#E53935; }"
            "QPushButton:hover:enabled { background:#D32F2F; }"
        )
        self.btn_delete.clicked.connect(self._delete_selected)
        footer.addWidget(self.btn_delete)

        root.addLayout(footer)

    def _calculate_recoverable_space(self) -> int:
        """Calculate total bytes recoverable if best copies are kept."""
        from core.ranking import rank_group
        total = 0
        for g in self.exact_groups + self.visual_groups:
            group_size = sum(r.get('file_size', 0) for r in g)
            best, _ = rank_group(g)
            best_size = best.get('file_size', 0) if best else 0
            total += (group_size - best_size)
        return total

    def _on_selection_changed(self, checked: bool, filepath: str):
        if checked:
            self.selected_files.add(filepath)
        else:
            self.selected_files.discard(filepath)
        self._update_footer()

    def _update_footer(self):
        count = len(self.selected_files)
        if count == 0:
            self.lbl_selection.setText("No files selected")
            self.btn_delete.setEnabled(False)
        else:
            total_bytes = sum(
                self._record_map.get(f, {}).get('file_size', 0)
                for f in self.selected_files
            )
            self.lbl_selection.setText(
                f"Selected: {count} file{'s' if count > 1 else ''}  "
                f"({total_bytes / (1024*1024):.1f} MB)"
            )
            self.btn_delete.setEnabled(True)

    def _delete_selected(self):
        if not self.selected_files:
            return

        count = len(self.selected_files)
        total_bytes = sum(
            self._record_map.get(f, {}).get('file_size', 0) for f in self.selected_files
        )

        reply = QMessageBox.question(
            self, "Confirm Deletion",
            f"You are about to move {count} image{'s' if count > 1 else ''} "
            f"({total_bytes / (1024*1024):.1f} MB) to the Recycle Bin.\n\n"
            "This action is reversible — files can be restored from the Recycle Bin.\n\n"
            "Continue?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )

        if reply != QMessageBox.Yes:
            return

        success, failed, failed_paths = 0, 0, []
        for filepath in list(self.selected_files):
            try:
                send2trash.send2trash(os.path.normpath(filepath))
                success += 1
                self.selected_files.discard(filepath)
            except Exception as e:
                failed += 1
                failed_paths.append(f"{os.path.basename(filepath)}: {e}")

        msg = f"Moved {success} file{'s' if success != 1 else ''} to Recycle Bin."
        if failed:
            msg += f"\n\nFailed ({failed}):\n" + "\n".join(failed_paths)

        QMessageBox.information(self, "Done", msg)
        self._update_footer()
