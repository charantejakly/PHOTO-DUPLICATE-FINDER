from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QMessageBox, QFrame
)
from PySide6.QtCore import Qt, Signal
from ui.widgets.group_widget import GroupWidget
from core.deletion import find_fully_selected_groups, recycle_verified_files
from core.paths import canonical_path_key
from core.ranking import rank_group
import os


class ResultsView(QWidget):
    go_home = Signal()

    def __init__(
        self,
        exact_groups: list,
        visual_groups: list,
        records: list,
        threshold: float = 85.0,
        db_path: str = None,
        parent=None,
    ):
        super().__init__(parent)
        self.exact_groups = exact_groups
        self.visual_groups = visual_groups
        self.records = records
        self.threshold = threshold
        self.db_path = db_path
        self.exact_copy_counts = {}
        for g in exact_groups:
            rep, others = rank_group(g)
            if rep and others:
                self.exact_copy_counts[canonical_path_key(rep.get('filepath', ''))] = len(others)
        self.selected_files = set()  # canonical_path_key strings
        self._key_to_record = {}
        self._cards_by_key = {}
        self._labeled_groups = []
        self._group_widgets = []
        self._syncing_selection = False

        for r in records:
            key = canonical_path_key(r.get('filepath', ''))
            if key and key not in self._key_to_record:
                self._key_to_record[key] = r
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

        self._lbl_stats = QLabel(self._format_stats_text())
        self._lbl_stats.setStyleSheet(
            "font-size: 12px; color: #AAAAAA; background: #1A1A1E; "
            "border-radius: 4px; padding: 6px 10px;"
        )
        root.addWidget(self._lbl_stats)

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
                label = f"Group #{group_idx} • EXACT DUPLICATE"
                self._labeled_groups.append((label, g))
                gw = GroupWidget(
                    group_idx, g, "EXACT DUPLICATE", similarity=100.0, threshold=100.0
                )
                gw.selection_changed.connect(self._on_selection_changed)
                self._register_group_widget(gw)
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
                label = f"Group #{group_idx} • VISUAL DUPLICATE"
                self._labeled_groups.append((label, g))
                gw = GroupWidget(
                    group_idx,
                    g,
                    "VISUAL DUPLICATE",
                    threshold=self.threshold,
                    exact_copy_counts=self.exact_copy_counts,
                )
                gw.selection_changed.connect(self._on_selection_changed)
                self._register_group_widget(gw)
                groups_layout.addWidget(gw)
                group_idx += 1

        # Empty state
        if not self.exact_groups and not self.visual_groups:
            lbl_empty = QLabel(
                "No duplicate or similar images found.\n\n"
                "If you expected results, try lowering the similarity threshold on the Home screen."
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

    def cancel_pending_thumbnails(self):
        for gw in self._group_widgets:
            for card in gw.cards:
                card.cancel_thumbnail()

    def _register_group_widget(self, gw: GroupWidget):
        self._group_widgets.append(gw)
        for card in gw.cards:
            key = canonical_path_key(card.filepath)
            self._cards_by_key.setdefault(key, []).append(card)

    def _format_stats_text(self) -> str:
        total_images = len(self.records)
        total_recoverable = self._calculate_recoverable_space()
        return (
            f"Total Scanned: {total_images}  •  "
            f"Exact Duplicate Groups: {len(self.exact_groups)}  •  "
            f"Visual Similar Groups: {len(self.visual_groups)}  •  "
            f"Recoverable: {total_recoverable / (1024*1024):.1f} MB"
        )

    def _calculate_recoverable_space(self) -> int:
        """Calculate total unique bytes recoverable if recommended copies are kept."""
        all_group_keys = {}
        kept_keys = set()
        for g in self.exact_groups + self.visual_groups:
            best, _ = rank_group(g)
            if best:
                kept_keys.add(canonical_path_key(best.get('filepath', '')))
            for r in g:
                key = canonical_path_key(r.get('filepath', ''))
                if key:
                    all_group_keys[key] = r.get('file_size', 0)
        return sum(size for key, size in all_group_keys.items() if key not in kept_keys)

    def _on_selection_changed(self, checked: bool, filepath: str):
        if self._syncing_selection:
            return
        key = canonical_path_key(filepath)
        if not key:
            return
        if checked:
            self.selected_files.add(key)
        else:
            self.selected_files.discard(key)

        # Keep duplicate cards for the same canonical path in sync
        self._syncing_selection = True
        try:
            for card in self._cards_by_key.get(key, []):
                if card.is_checked() != checked:
                    card.checkbox.setChecked(checked)
        finally:
            self._syncing_selection = False

        self._update_footer()

    def _update_footer(self):
        count = len(self.selected_files)
        if count == 0:
            self.lbl_selection.setText("No files selected")
            self.btn_delete.setEnabled(False)
        else:
            total_bytes = sum(
                self._key_to_record.get(k, {}).get('file_size', 0)
                for k in self.selected_files
            )
            self.lbl_selection.setText(
                f"Selected: {count} file{'s' if count > 1 else ''}  "
                f"({total_bytes / (1024*1024):.1f} MB)"
            )
            self.btn_delete.setEnabled(True)

    def _delete_selected(self):
        if not self.selected_files:
            return

        # Hard-block deleting every copy in any group
        blocked = find_fully_selected_groups(self.selected_files, self._labeled_groups)
        if blocked:
            names = "\n".join(f"• {name}" for name in blocked[:10])
            extra = f"\n…and {len(blocked) - 10} more" if len(blocked) > 10 else ""
            QMessageBox.warning(
                self,
                "Cannot Delete All Copies",
                "At least one photo must be kept in every group.\n\n"
                f"Uncheck at least one file in:\n{names}{extra}"
            )
            return

        records_to_delete = [
            self._key_to_record[k] for k in sorted(self.selected_files) if k in self._key_to_record
        ]
        count = len(records_to_delete)
        total_bytes = sum(r.get('file_size', 0) for r in records_to_delete)

        reply = QMessageBox.question(
            self, "Confirm Deletion",
            f"You are about to move {count} image{'s' if count > 1 else ''} "
            f"({total_bytes / (1024*1024):.1f} MB) to the Recycle Bin.\n\n"
            "Files will be re-checked before recycling and are NEVER permanently deleted.\n\n"
            "Continue?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )

        if reply != QMessageBox.Yes:
            return

        result = recycle_verified_files(records_to_delete, self._labeled_groups, verify_sha256=True)
        recycled = result["recycled"]
        failed = result["failed"]

        recycled_keys = {canonical_path_key(fp) for fp in recycled}
        self.selected_files -= recycled_keys

        # Prune recycled entries from cache.db if a database path is configured
        if recycled and self.db_path:
            from database.database import CacheDB
            with CacheDB(self.db_path) as db:
                db.remove_paths(recycled)

        # Mark recycled cards disabled/removed from active group records
        for key in recycled_keys:
            for card in self._cards_by_key.get(key, []):
                card.set_checked(False)
                card.setEnabled(False)
                card.checkbox.setText(f"[Recycled] {os.path.basename(card.filepath)}")
        self._labeled_groups = [
            (label, [r for r in recs if canonical_path_key(r.get('filepath', '')) not in recycled_keys])
            for label, recs in self._labeled_groups
        ]

        msg = f"Moved {len(recycled)} file{'s' if len(recycled) != 1 else ''} to Recycle Bin."
        if failed:
            lines = [f"{os.path.basename(fp)}: {reason}" for fp, reason in failed]
            msg += f"\n\nSkipped / Failed ({len(failed)}):\n" + "\n".join(lines)

        QMessageBox.information(self, "Done", msg)
        self._lbl_stats.setText(self._format_stats_text())
        self._update_footer()
