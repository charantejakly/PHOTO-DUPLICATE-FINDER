from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from core.grouping import classify_group_matches
from core.paths import canonical_path_key
from core.ranking import rank_group
from ui.theme import format_file_size, get_theme
from ui.widgets.image_card import ImageCard


class GroupWidget(QFrame):
    """Displays a group of duplicate/similar images with badges, compare trigger, and selection controls."""

    selection_changed = Signal(bool, str)
    compare_requested = Signal(object, object, dict, dict, str)
    # (best_record, candidates_list, initial_candidate_or_None, match_info, group_title)

    def __init__(
        self,
        group_index: int,
        group_records: list,
        group_type: str,
        similarity: float = None,
        threshold: float = 85.0,
        exact_copy_counts: dict = None,
        theme: dict | None = None,
        lazy_thumbnails: bool = False,
        parent=None,
    ):
        super().__init__(parent)
        self.group_index = group_index
        self.records = group_records
        self.group_type = group_type
        self.similarity = similarity
        self.threshold = threshold
        self.exact_copy_counts = exact_copy_counts or {}
        self._theme = theme or get_theme("dark")
        self._lazy_thumbnails = lazy_thumbnails
        self.cards: list[ImageCard] = []
        self.best_record = None
        self.match_info = {}
        self.has_indirect = False
        self._thumbnails_started = False

        self.setFrameShape(QFrame.StyledPanel)
        self._setup_ui()
        self.apply_theme(self._theme)

    def _setup_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 12, 16, 14)
        outer.setSpacing(10)

        # ── Header ───────────────────────────────────────────────────────
        header = QHBoxLayout()
        header.setSpacing(8)

        self._lbl_title = QLabel(f"Group #{self.group_index}")
        header.addWidget(self._lbl_title)

        is_exact = (self.group_type == "EXACT DUPLICATE")
        self._is_exact = is_exact
        self._lbl_kind = QLabel("EXACT" if is_exact else "SIMILAR")
        self._lbl_kind.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        header.addWidget(self._lbl_kind)

        self.best_record, _ = rank_group(self.records)
        self.match_info = classify_group_matches(
            self.records, self.best_record, threshold=self.threshold, is_exact_group=is_exact
        )

        # Similarity summary pill
        badge_text = None
        if self.similarity is not None:
            badge_text = "100% identical" if self.similarity >= 99.95 else f"{self.similarity:.1f}% similar"
        else:
            best_key = canonical_path_key(self.best_record.get('filepath', '')) if self.best_record else ""
            other_sims = [v["similarity"] for k, v in self.match_info.items() if k != best_key]
            if other_sims:
                lo, hi = min(other_sims), max(other_sims)
                badge_text = f"{lo:.1f}% similar" if abs(lo - hi) < 0.05 else f"{lo:.1f}–{hi:.1f}% vs kept"
        self._lbl_sim = QLabel(badge_text) if badge_text else None
        if self._lbl_sim is not None:
            self._lbl_sim.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
            header.addWidget(self._lbl_sim)

        indirect_count = sum(1 for v in self.match_info.values() if v["is_indirect"])
        self.has_indirect = indirect_count > 0
        self._lbl_chain = None
        if indirect_count:
            self._lbl_chain = QLabel(f"{indirect_count} indirect")
            self._lbl_chain.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
            self._lbl_chain.setToolTip(
                "Indirect (chained) matches do not directly meet the threshold against 'Keep' "
                "and are skipped by 'Select Duplicates'."
            )
            header.addWidget(self._lbl_chain)

        total_size = sum(r.get('file_size', 0) for r in self.records)
        best_size = self.best_record.get('file_size', 0) if self.best_record else 0
        saved_bytes = max(0, total_size - best_size)
        self._lbl_saved = QLabel(f"Save ~{format_file_size(saved_bytes)}")
        header.addWidget(self._lbl_saved)

        header.addStretch()

        self.btn_compare = QPushButton("⇄  Compare")
        self.btn_compare.setCursor(Qt.PointingHandCursor)
        self.btn_compare.setToolTip("Open side-by-side comparison against the recommended Keep photo")
        self.btn_compare.clicked.connect(lambda: self._emit_compare(None))
        header.addWidget(self.btn_compare)

        self.btn_keep_best = QPushButton("Select Duplicates")
        self.btn_keep_best.setCursor(Qt.PointingHandCursor)
        self.btn_keep_best.setToolTip(
            "Select direct matches only, leaving 'Keep' and any indirect chain matches unchecked"
        )
        self.btn_keep_best.clicked.connect(self._select_all_except_best)
        header.addWidget(self.btn_keep_best)

        self.btn_clear = QPushButton("Clear")
        self.btn_clear.setCursor(Qt.PointingHandCursor)
        self.btn_clear.clicked.connect(self._clear_selection)
        header.addWidget(self.btn_clear)

        outer.addLayout(header)

        # ── Horizontal scroll area of large image cards ──────────────────
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFixedHeight(274)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self._scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")

        cards_container = QWidget()
        cards_container.setStyleSheet("background: transparent;")
        cards_row = QHBoxLayout(cards_container)
        cards_row.setAlignment(Qt.AlignLeft)
        cards_row.setSpacing(12)
        cards_row.setContentsMargins(0, 2, 0, 2)

        for record in self.records:
            is_recommended = (record is self.best_record)
            rec_key = canonical_path_key(record.get('filepath', ''))
            info = self.match_info.get(rec_key, {"similarity": None, "is_indirect": False})
            exact_copies = 0 if is_exact else self.exact_copy_counts.get(rec_key, 0)
            card = ImageCard(
                record,
                is_recommended=is_recommended,
                match_similarity=None if is_recommended else info["similarity"],
                is_indirect=info["is_indirect"],
                exact_copy_count=exact_copies,
                theme=self._theme,
                lazy_load=self._lazy_thumbnails,
            )
            card.selection_changed.connect(self.selection_changed.emit)
            card.compare_requested.connect(self._emit_compare)
            self.cards.append(card)
            cards_row.addWidget(card)

        cards_row.addStretch()
        self._scroll.setWidget(cards_container)
        outer.addWidget(self._scroll)

        if not self._lazy_thumbnails:
            self._thumbnails_started = True

    def ensure_thumbnails_loaded(self):
        if self._thumbnails_started:
            return
        self._thumbnails_started = True
        for card in self.cards:
            card.ensure_thumbnail_loaded()

    def apply_theme(self, theme: dict):
        self._theme = theme
        t = theme
        self.setStyleSheet(
            f"GroupWidget {{ background-color: {t['surface']}; border: 1px solid {t['border']}; border-radius: 14px; }}"
        )
        self._lbl_title.setStyleSheet(f"font-size: 14px; font-weight: 800; color: {t['text']}; border: none;")

        kind_role = "exact" if self._is_exact else "sim"
        self._lbl_kind.setStyleSheet(
            f"background: {t[f'{kind_role}_bg']}; color: {t[f'{kind_role}_text']}; "
            f"border: 1px solid {t[f'{kind_role}_border']}; border-radius: 8px; "
            "padding: 2px 10px; font-size: 10px; font-weight: 800;"
        )
        if self._lbl_sim is not None:
            self._lbl_sim.setStyleSheet(
                f"background: {t['surface_alt']}; color: {t['text_sec']}; "
                f"border: 1px solid {t['border']}; border-radius: 8px; "
                "padding: 2px 9px; font-size: 11px; font-weight: 600;"
            )
        if self._lbl_chain is not None:
            self._lbl_chain.setStyleSheet(
                f"background: {t['warn_bg']}; color: {t['warn_text']}; "
                f"border: 1px solid {t['warn_border']}; border-radius: 8px; "
                "padding: 2px 9px; font-size: 10px; font-weight: 800;"
            )
        self._lbl_saved.setStyleSheet(
            f"font-size: 12px; font-weight: 700; color: {t['keep_text']}; border: none;"
        )
        self.btn_compare.setStyleSheet(
            f"QPushButton {{ background: {t['primary_bg']}; color: {t['primary_text']}; "
            f"border: 1px solid {t['primary_border']}; border-radius: 8px; "
            "padding: 5px 12px; font-size: 12px; font-weight: 700; }}"
            f"QPushButton:hover {{ border-color: {t['primary']}; }}"
        )
        self.btn_keep_best.setStyleSheet(
            f"QPushButton {{ background: {t['keep_bg']}; color: {t['keep_text']}; "
            f"border: 1px solid {t['keep_border']}; border-radius: 8px; "
            "padding: 5px 12px; font-size: 12px; font-weight: 700; }}"
            f"QPushButton:hover {{ border-color: {t['keep']}; }}"
        )
        self.btn_clear.setStyleSheet(
            f"QPushButton {{ background: {t['surface_alt']}; color: {t['text_sec']}; "
            f"border: 1px solid {t['border_strong']}; border-radius: 8px; "
            "padding: 5px 12px; font-size: 12px; font-weight: 600; }}"
            f"QPushButton:hover {{ color: {t['text']}; }}"
        )
        for card in self.cards:
            card.apply_theme(t)

    def _emit_compare(self, candidate_record):
        candidates = [r for r in self.records if r is not self.best_record]
        if not candidates or self.best_record is None:
            return
        initial = candidate_record if candidate_record in candidates else candidates[0]
        kind = "EXACT" if self._is_exact else "SIMILAR"
        title = f"Group #{self.group_index} ({kind})"
        self.compare_requested.emit(self.best_record, candidates, initial, self.match_info, title)

    def _select_all_except_best(self):
        for card in self.cards:
            if not card.isEnabled():
                continue
            should_check = (card.record is not self.best_record) and card.is_direct_match
            card.set_checked(should_check)

    def _clear_selection(self):
        for card in self.cards:
            if card.isEnabled():
                card.set_checked(False)
