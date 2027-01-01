import os

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from core.deletion import find_fully_selected_groups, recycle_verified_files
from core.grouping import classify_group_matches
from core.paths import canonical_path_key
from core.ranking import rank_group
from ui.theme import format_file_size, get_theme
from ui.widgets.compare_dialog import CompareDialog
from ui.widgets.group_widget import GroupWidget

_LAZY_BATCH_SIZE = 15


class ResultsView(QWidget):
    go_home = Signal()
    rescan_requested = Signal()

    def __init__(
        self,
        exact_groups: list,
        visual_groups: list,
        records: list,
        threshold: float = 85.0,
        db_path: str = None,
        theme: dict | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.exact_groups = exact_groups
        self.visual_groups = visual_groups
        self.records = records
        self.threshold = threshold
        self.db_path = db_path
        self._theme = theme or get_theme("dark")

        self.exact_copy_counts: dict[str, int] = {}
        for g in exact_groups:
            rep, others = rank_group(g)
            if rep and others:
                self.exact_copy_counts[canonical_path_key(rep.get('filepath', ''))] = len(others)

        self.selected_files: set[str] = set()  # canonical_path_key strings
        self._key_to_record: dict[str, dict] = {}
        self._recycled_keys: set[str] = set()
        self._cards_by_key: dict[str, list] = {}
        self._labeled_groups: list[tuple[str, list[dict]]] = []
        self._group_specs: list[dict] = []  # metadata for lazy batch rendering
        self._filtered_specs: list[dict] = []
        self._rendered_count = 0
        self._active_filter = "all"
        self._group_widgets: list[GroupWidget] = []
        self._syncing_selection = False
        self._active_compare: CompareDialog | None = None

        for r in records:
            key = canonical_path_key(r.get('filepath', ''))
            if key and key not in self._key_to_record:
                self._key_to_record[key] = r
        self._record_map = {r['filepath']: r for r in records}

        self._build_group_specs()
        self._setup_ui()
        self.apply_theme(self._theme)
        self._set_filter("all")

        QShortcut(QKeySequence("Ctrl+N"), self, activated=self.go_home.emit)
        QShortcut(QKeySequence("F5"), self, activated=self._trigger_rescan_if_visible)
        QShortcut(QKeySequence("Ctrl+R"), self, activated=self._trigger_rescan_if_visible)

    def _build_group_specs(self):
        idx = 1
        for g in self.exact_groups:
            label = f"Group #{idx} • EXACT DUPLICATE"
            self._labeled_groups.append((label, g))
            self._group_specs.append({
                "index": idx,
                "records": g,
                "group_type": "EXACT DUPLICATE",
                "similarity": 100.0,
                "threshold": 100.0,
                "is_exact": True,
                "has_indirect": False,
            })
            idx += 1

        for g in self.visual_groups:
            label = f"Group #{idx} • VISUAL DUPLICATE"
            self._labeled_groups.append((label, g))
            best, _ = rank_group(g)
            info = classify_group_matches(g, best, threshold=self.threshold, is_exact_group=False)
            has_indirect = any(v["is_indirect"] for v in info.values())
            self._group_specs.append({
                "index": idx,
                "records": g,
                "group_type": "VISUAL DUPLICATE",
                "similarity": None,
                "threshold": self.threshold,
                "is_exact": False,
                "has_indirect": has_indirect,
            })
            idx += 1

    def _setup_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 18, 28, 16)
        root.setSpacing(14)

        # ── Header + Filter pills + New Scan ─────────────────────────────
        hdr = QHBoxLayout()
        hdr.setSpacing(8)

        self._lbl_title = QLabel("Review Matches")
        hdr.addWidget(self._lbl_title)
        hdr.addSpacing(10)

        indirect_total = sum(1 for s in self._group_specs if s["has_indirect"])
        self._filter_buttons: dict[str, QPushButton] = {}
        for key, text in [
            ("all", f"All ({len(self._group_specs)})"),
            ("exact", f"Exact ({len(self.exact_groups)})"),
            ("similar", f"Similar ({len(self.visual_groups)})"),
            ("indirect", f"Indirect ({indirect_total})"),
        ]:
            btn = QPushButton(text)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, k=key: self._set_filter(k))
            hdr.addWidget(btn)
            self._filter_buttons[key] = btn

        hdr.addStretch()

        self.btn_rescan = QPushButton("↻  Refresh / Rescan")
        self.btn_rescan.setCursor(Qt.PointingHandCursor)
        self.btn_rescan.setToolTip(
            "Re-scan the same folders with the same settings to double-check after cleanup (F5)"
        )
        self.btn_rescan.setAccessibleName("Refresh and Rescan")
        self.btn_rescan.clicked.connect(self.rescan_requested.emit)
        self.btn_rescan.setVisible(False)
        hdr.addWidget(self.btn_rescan)

        self.btn_home = QPushButton("←  New Scan")
        self.btn_home.setCursor(Qt.PointingHandCursor)
        self.btn_home.clicked.connect(self.go_home.emit)
        hdr.addWidget(self.btn_home)
        root.addLayout(hdr)

        # ── 4 Summary Cards ──────────────────────────────────────────────
        sgrid = QHBoxLayout()
        sgrid.setSpacing(14)
        self._summary_cards = []

        total_exact_files = sum(len(g) for g in self.exact_groups)
        for key, title, sub, role in [
            ("scanned", "Photos Scanned", "Unique files checked", "primary"),
            ("exact", "Exact Groups", f"{total_exact_files:,} byte-identical files", "exact"),
            ("similar", "Similar Groups", f"{indirect_total} with indirect matches", "sim"),
            ("savings", "Can Free Up", "Keeping best in each group", "keep"),
        ]:
            sc = QFrame()
            sl = QVBoxLayout(sc)
            sl.setContentsMargins(16, 12, 16, 12)
            sl.setSpacing(2)
            lk = QLabel(title)
            lv = QLabel("0")
            ls = QLabel(sub)
            sl.addWidget(lk)
            sl.addWidget(lv)
            sl.addWidget(ls)
            sgrid.addWidget(sc, 1)
            self._summary_cards.append((key, sc, lk, lv, ls, role))
        root.addLayout(sgrid)
        self._refresh_summary_cards()

        # ── Scroll Area with Lazy-Loaded Groups ──────────────────────────
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        self._scroll.verticalScrollBar().valueChanged.connect(self._on_scroll)

        self._container = QWidget()
        self._container.setStyleSheet("background: transparent;")
        self._groups_layout = QVBoxLayout(self._container)
        self._groups_layout.setAlignment(Qt.AlignTop)
        self._groups_layout.setSpacing(14)
        self._groups_layout.setContentsMargins(0, 2, 4, 8)

        self.btn_load_more = QPushButton("Load more groups")
        self.btn_load_more.setCursor(Qt.PointingHandCursor)
        self.btn_load_more.clicked.connect(self._render_next_batch)
        self.btn_load_more.setVisible(False)

        self._lbl_empty = QLabel(
            "No duplicate or similar images found for this view.\n\n"
            "If you expected matches, try lowering the similarity threshold on the Home screen."
        )
        self._lbl_empty.setAlignment(Qt.AlignCenter)
        self._lbl_empty.setVisible(False)

        self._scroll.setWidget(self._container)
        root.addWidget(self._scroll, 1)

        # ── Sticky Bottom Action Bar ─────────────────────────────────────
        self._footer = QFrame()
        fl = QHBoxLayout(self._footer)
        fl.setContentsMargins(18, 12, 18, 12)
        fl.setSpacing(12)

        self.lbl_selection = QLabel("No files selected")
        fl.addWidget(self.lbl_selection)

        self._lbl_safety_note = QLabel("Every group keeps at least 1 photo · Recycle Bin only")
        fl.addWidget(self._lbl_safety_note)
        fl.addStretch()

        self.btn_clear_all = QPushButton("Clear Selection")
        self.btn_clear_all.setCursor(Qt.PointingHandCursor)
        self.btn_clear_all.setEnabled(False)
        self.btn_clear_all.clicked.connect(self._clear_all_selection)
        fl.addWidget(self.btn_clear_all)

        self.btn_delete = QPushButton("Move to Recycle Bin")
        self.btn_delete.setCursor(Qt.PointingHandCursor)
        self.btn_delete.setEnabled(False)
        self.btn_delete.clicked.connect(self._delete_selected)
        fl.addWidget(self.btn_delete)

        root.addWidget(self._footer)

    def apply_theme(self, theme: dict):
        self._theme = theme
        t = theme
        self.setStyleSheet(f"ResultsView {{ background: {t['bg']}; }}")
        self._lbl_title.setStyleSheet(f"font-size: 22px; font-weight: 800; color: {t['text']};")
        self.btn_rescan.setStyleSheet(
            f"QPushButton {{ background: {t['sim_bg']}; color: {t['sim_text']}; "
            f"border: 1px solid {t['sim_border']}; border-radius: 10px; "
            "padding: 7px 16px; font-weight: 700; }}"
            f"QPushButton:hover {{ border-color: {t['sim']}; color: {t['text']}; }}"
        )
        self.btn_home.setStyleSheet(
            f"QPushButton {{ background: {t['surface']}; color: {t['text']}; "
            f"border: 1px solid {t['border_strong']}; border-radius: 10px; "
            "padding: 7px 16px; font-weight: 700; }}"
            f"QPushButton:hover {{ border-color: {t['primary']}; }}"
        )
        self._style_filter_buttons()

        for _, sc, lk, lv, ls, role in self._summary_cards:
            sc.setStyleSheet(
                f"QFrame {{ background: {t['surface']}; border: 1px solid {t['border']}; "
                f"border-top: 3px solid {t[role]}; border-radius: 12px; }}"
            )
            lk.setStyleSheet(f"font-size: 11px; font-weight: 700; color: {t['text_muted']}; border: none;")
            lv.setStyleSheet(f"font-size: 23px; font-weight: 800; color: {t[f'{role}_text']}; border: none;")
            ls.setStyleSheet(f"font-size: 11px; color: {t['text_sec']}; border: none;")

        self._lbl_empty.setStyleSheet(
            f"font-size: 14px; color: {t['text_muted']}; padding: 60px 20px;"
        )
        self.btn_load_more.setStyleSheet(
            f"QPushButton {{ background: {t['surface']}; color: {t['primary_text']}; "
            f"border: 1px solid {t['primary_border']}; border-radius: 10px; "
            "padding: 10px 20px; font-weight: 700; }}"
            f"QPushButton:hover {{ background: {t['primary_bg']}; }}"
        )
        self._footer.setStyleSheet(
            f"QFrame {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 14px; }}"
        )
        self.lbl_selection.setStyleSheet(f"font-size: 14px; font-weight: 800; color: {t['text']}; border: none;")
        self._lbl_safety_note.setStyleSheet(f"font-size: 12px; color: {t['text_muted']}; border: none;")
        self.btn_clear_all.setStyleSheet(
            f"QPushButton {{ background: {t['surface_alt']}; color: {t['text_sec']}; "
            f"border: 1px solid {t['border_strong']}; border-radius: 10px; "
            "padding: 9px 16px; font-weight: 600; }}"
            f"QPushButton:disabled {{ color: {t['disabled_fg']}; border-color: {t['border']}; }}"
        )
        self.btn_delete.setStyleSheet(
            f"QPushButton {{ background: {t['exact']}; color: #FFFFFF; border: none; "
            "border-radius: 10px; padding: 10px 22px; font-size: 13px; font-weight: 800; }}"
            f"QPushButton:hover:enabled {{ background: {t['exact_hover']}; }}"
            f"QPushButton:disabled {{ background: {t['disabled_bg']}; color: {t['disabled_fg']}; }}"
        )
        for gw in self._group_widgets:
            gw.apply_theme(t)
        if self._active_compare is not None:
            self._active_compare.apply_theme(t)

    def _style_filter_buttons(self):
        t = self._theme
        for key, btn in self._filter_buttons.items():
            if key == self._active_filter:
                btn.setStyleSheet(
                    f"QPushButton {{ background: {t['primary']}; color: #FFFFFF; border: none; "
                    "border-radius: 14px; padding: 5px 14px; font-size: 12px; font-weight: 700; }}"
                )
            else:
                btn.setStyleSheet(
                    f"QPushButton {{ background: {t['surface']}; color: {t['text_sec']}; "
                    f"border: 1px solid {t['border']}; border-radius: 14px; "
                    "padding: 5px 14px; font-size: 12px; font-weight: 600; }}"
                    f"QPushButton:hover {{ border-color: {t['primary_border']}; color: {t['text']}; }}"
                )

    def _refresh_summary_cards(self):
        recoverable = self._calculate_recoverable_space()
        values = {
            "scanned": f"{len(self.records):,}",
            "exact": f"{len(self.exact_groups):,}",
            "similar": f"{len(self.visual_groups):,}",
            "savings": format_file_size(recoverable),
        }
        for key, _, _, lv, _, _ in self._summary_cards:
            lv.setText(values[key])

    def _set_filter(self, filter_key: str):
        self._active_filter = filter_key
        self._style_filter_buttons()

        self.cancel_pending_thumbnails()
        self._group_widgets.clear()
        self._cards_by_key.clear()

        # Clear existing widgets from layout (keep reusable empty/load-more widgets detached)
        while self._groups_layout.count():
            item = self._groups_layout.takeAt(0)
            w = item.widget()
            if w is not None and w not in (self._lbl_empty, self.btn_load_more):
                w.deleteLater()

        if filter_key == "exact":
            self._filtered_specs = [s for s in self._group_specs if s["is_exact"]]
        elif filter_key == "similar":
            self._filtered_specs = [s for s in self._group_specs if not s["is_exact"]]
        elif filter_key == "indirect":
            self._filtered_specs = [s for s in self._group_specs if s["has_indirect"]]
        else:
            self._filtered_specs = list(self._group_specs)

        self._rendered_count = 0
        if not self._filtered_specs:
            self._lbl_empty.setVisible(True)
            self.btn_load_more.setVisible(False)
            self._groups_layout.addWidget(self._lbl_empty)
            return

        self._lbl_empty.setVisible(False)
        self._render_next_batch()
        QTimer.singleShot(0, self._load_visible_thumbnails)

    def _render_next_batch(self):
        if self._rendered_count >= len(self._filtered_specs):
            self.btn_load_more.setVisible(False)
            return

        # Detach load-more button before appending new group widgets
        self._groups_layout.removeWidget(self.btn_load_more)

        end = min(len(self._filtered_specs), self._rendered_count + _LAZY_BATCH_SIZE)
        for spec in self._filtered_specs[self._rendered_count:end]:
            gw = GroupWidget(
                spec["index"],
                spec["records"],
                spec["group_type"],
                similarity=spec["similarity"],
                threshold=spec["threshold"],
                exact_copy_counts=self.exact_copy_counts,
                theme=self._theme,
                lazy_thumbnails=True,
            )
            gw.selection_changed.connect(self._on_selection_changed)
            gw.compare_requested.connect(self._open_compare)
            self._register_group_widget(gw)
            self._groups_layout.addWidget(gw)

            # Restore selection & recycled states after filter switches
            self._syncing_selection = True
            try:
                for card in gw.cards:
                    ckey = canonical_path_key(card.filepath)
                    if ckey in self._recycled_keys:
                        card.set_recycled()
                    elif ckey in self.selected_files:
                        card.checkbox.setChecked(True)
            finally:
                self._syncing_selection = False

        self._rendered_count = end
        remaining = len(self._filtered_specs) - self._rendered_count
        if remaining > 0:
            self.btn_load_more.setText(f"Load more groups ({remaining} remaining)")
            self.btn_load_more.setVisible(True)
            self._groups_layout.addWidget(self.btn_load_more)
        else:
            self.btn_load_more.setVisible(False)

        self._load_visible_thumbnails()

    def _on_scroll(self, value: int):
        sb = self._scroll.verticalScrollBar()
        if sb.maximum() > 0 and value >= sb.maximum() - 320:
            if self._rendered_count < len(self._filtered_specs):
                self._render_next_batch()
        self._load_visible_thumbnails()

    def _load_visible_thumbnails(self):
        vp_height = self._scroll.viewport().height() or 600
        scroll_y = self._scroll.verticalScrollBar().value()
        margin = 400
        top_bound = max(0, scroll_y - margin)
        bottom_bound = scroll_y + vp_height + margin
        for gw in self._group_widgets:
            y_top = gw.y()
            y_bot = y_top + (gw.height() or 320)
            if y_bot >= top_bound and y_top <= bottom_bound:
                gw.ensure_thumbnails_loaded()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._load_visible_thumbnails()

    def cancel_pending_thumbnails(self):
        for gw in self._group_widgets:
            for card in gw.cards:
                card.cancel_thumbnail()
        if self._active_compare is not None:
            self._active_compare.close()
            self._active_compare = None

    def _register_group_widget(self, gw: GroupWidget):
        self._group_widgets.append(gw)
        for card in gw.cards:
            key = canonical_path_key(card.filepath)
            self._cards_by_key.setdefault(key, []).append(card)

    def _calculate_recoverable_space(self) -> int:
        """Calculate total unique bytes recoverable if recommended copies are kept."""
        all_group_keys = {}
        kept_keys = set()
        for _, records in self._labeled_groups:
            active = [r for r in records if canonical_path_key(r.get('filepath', '')) not in self._recycled_keys]
            if len(active) <= 1:
                continue
            best, _ = rank_group(active)
            if best:
                kept_keys.add(canonical_path_key(best.get('filepath', '')))
            for r in active:
                key = canonical_path_key(r.get('filepath', ''))
                if key:
                    all_group_keys[key] = r.get('file_size', 0)
        return sum(size for key, size in all_group_keys.items() if key not in kept_keys)

    def _open_compare(self, best_record, candidates, initial_candidate, match_info, group_title):
        dlg = CompareDialog(
            keep_record=best_record,
            candidates=candidates,
            match_info=match_info,
            selected_keys=self.selected_files,
            group_title=group_title,
            initial_candidate=initial_candidate,
            theme=self._theme,
            parent=self,
        )
        dlg.selection_toggled.connect(self._on_selection_changed)
        dlg.finished.connect(lambda _: setattr(self, "_active_compare", None))
        self._active_compare = dlg
        dlg.showMaximized()
        dlg.exec()

    def _on_selection_changed(self, checked: bool, filepath: str):
        if self._syncing_selection:
            return
        key = canonical_path_key(filepath)
        if not key or key in self._recycled_keys:
            return
        if checked:
            self.selected_files.add(key)
        else:
            self.selected_files.discard(key)

        self._syncing_selection = True
        try:
            for card in self._cards_by_key.get(key, []):
                if card.isEnabled() and card.is_checked() != checked:
                    card.checkbox.setChecked(checked)
        finally:
            self._syncing_selection = False

        self._update_footer()

    def _clear_all_selection(self):
        self._syncing_selection = True
        try:
            for key in list(self.selected_files):
                for card in self._cards_by_key.get(key, []):
                    if card.isEnabled():
                        card.checkbox.setChecked(False)
            self.selected_files.clear()
        finally:
            self._syncing_selection = False
        self._update_footer()

    def _update_footer(self):
        count = len(self.selected_files)
        if count == 0:
            self.lbl_selection.setText("No files selected")
            self.btn_delete.setText("Move to Recycle Bin")
            self.btn_delete.setEnabled(False)
            self.btn_clear_all.setEnabled(False)
        else:
            total_bytes = sum(
                self._key_to_record.get(k, {}).get('file_size', 0)
                for k in self.selected_files
            )
            noun = "file" if count == 1 else "files"
            self.lbl_selection.setText(
                f"{count} {noun} selected  ·  {format_file_size(total_bytes)}"
            )
            self.btn_delete.setText(f"Move to Recycle Bin ({count})")
            self.btn_delete.setEnabled(True)
            self.btn_clear_all.setEnabled(True)

    def _trigger_rescan_if_visible(self):
        if not self.btn_rescan.isHidden():
            self.rescan_requested.emit()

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
                f"Uncheck at least one file in:\n{names}{extra}",
            )
            return

        records_to_delete = [
            self._key_to_record[k] for k in sorted(self.selected_files) if k in self._key_to_record
        ]
        count = len(records_to_delete)
        total_bytes = sum(r.get('file_size', 0) for r in records_to_delete)
        noun = "image" if count == 1 else "images"

        reply = QMessageBox.question(
            self,
            "Confirm Recycle",
            f"You are about to move {count} {noun} "
            f"({format_file_size(total_bytes)}) to the Recycle Bin.\n\n"
            "Files will be re-checked before recycling and are NEVER permanently deleted.\n\n"
            "Continue?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return

        result = recycle_verified_files(records_to_delete, self._labeled_groups, verify_sha256=True)
        recycled = result["recycled"]
        failed = result["failed"]

        recycled_keys = {canonical_path_key(fp) for fp in recycled}
        self._recycled_keys |= recycled_keys
        self.selected_files -= recycled_keys

        if recycled and self.db_path:
            from database.database import CacheDB
            with CacheDB(self.db_path) as db:
                db.remove_paths(recycled)

        for key in recycled_keys:
            for card in self._cards_by_key.get(key, []):
                card.set_recycled()
        self._labeled_groups = [
            (label, [r for r in recs if canonical_path_key(r.get('filepath', '')) not in recycled_keys])
            for label, recs in self._labeled_groups
        ]

        msg = f"Moved {len(recycled)} file{'s' if len(recycled) != 1 else ''} to Recycle Bin."
        if recycled:
            self.btn_rescan.setVisible(True)
            msg += "\n\nClick '↻ Refresh / Rescan' (or press F5) to re-scan with the same settings and double-check."
        if failed:
            lines = [f"{os.path.basename(fp)}: {reason}" for fp, reason in failed]
            msg += f"\n\nSkipped / Failed ({len(failed)}):\n" + "\n".join(lines)

        QMessageBox.information(self, "Done", msg)
        self._refresh_summary_cards()
        self._update_footer()
