from PySide6.QtWidgets import (
    QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QScrollArea, QFrame, QWidget
)
from PySide6.QtCore import Qt, Signal
from ui.widgets.image_card import ImageCard
from core.grouping import classify_group_matches
from core.paths import canonical_path_key
from core.ranking import rank_group


class GroupWidget(QFrame):
    """Displays a group of duplicate/similar images with selection controls."""

    selection_changed = Signal(bool, str)

    def __init__(
        self,
        group_index: int,
        group_records: list,
        group_type: str,
        similarity: float = None,
        threshold: float = 85.0,
        exact_copy_counts: dict = None,
        parent=None,
    ):
        super().__init__(parent)
        self.group_index = group_index
        self.records = group_records
        self.group_type = group_type
        self.similarity = similarity
        self.threshold = threshold
        self.exact_copy_counts = exact_copy_counts or {}
        self.cards = []
        self.best_record = None
        self.match_info = {}

        self.setFrameShape(QFrame.StyledPanel)
        self.setStyleSheet("""
            GroupWidget, QFrame {
                background-color: #1C1C20;
                border: 1px solid #333340;
                border-radius: 10px;
            }
        """)

        self._setup_ui()

    def _setup_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 10, 12, 10)
        outer.setSpacing(8)

        # --- Header ---
        header = QHBoxLayout()
        header.setSpacing(10)

        # Title
        title_text = f"Group #{self.group_index}  •  {self.group_type}"
        lbl_title = QLabel(title_text)
        lbl_title.setStyleSheet("font-size: 13px; font-weight: bold; color: #00BCD4;")
        header.addWidget(lbl_title)

        # Space saved & match classification
        self.best_record, _ = rank_group(self.records)
        is_exact = (self.group_type == "EXACT DUPLICATE")
        self.match_info = classify_group_matches(
            self.records, self.best_record, threshold=self.threshold, is_exact_group=is_exact
        )

        # Compute summary similarity badge for visual groups if not explicitly provided
        badge_text = None
        if self.similarity is not None:
            badge_text = f"{self.similarity:.1f}% similar"
        else:
            other_sims = [
                v["similarity"] for k, v in self.match_info.items()
                if self.best_record and k != canonical_path_key(self.best_record.get('filepath', ''))
            ]
            if other_sims:
                lo, hi = min(other_sims), max(other_sims)
                badge_text = f"{lo:.1f}% similar" if abs(lo - hi) < 0.05 else f"{lo:.1f}–{hi:.1f}% vs kept"
        if badge_text:
            lbl_sim = QLabel(badge_text)
            lbl_sim.setStyleSheet(
                "font-size: 11px; color: #00BCD4; background: #0D2A30; "
                "border-radius: 4px; padding: 2px 6px;"
            )
            header.addWidget(lbl_sim)

        indirect_count = sum(1 for v in self.match_info.values() if v["is_indirect"])
        if indirect_count:
            lbl_chain = QLabel(f"{indirect_count} indirect")
            lbl_chain.setToolTip(
                "Indirect (chained) matches do not directly meet the threshold against 'Keep This' "
                "and are skipped by 'Select Duplicates'."
            )
            lbl_chain.setStyleSheet(
                "font-size: 11px; color: #FFB74D; background: #3A2A10; "
                "border: 1px solid #805500; border-radius: 4px; padding: 2px 6px;"
            )
            header.addWidget(lbl_chain)

        total_size = sum(r.get('file_size', 0) for r in self.records)
        best_size = self.best_record.get('file_size', 0) if self.best_record else 0
        saved_bytes = total_size - best_size
        lbl_saved = QLabel(f"Save ~{saved_bytes / (1024*1024):.1f} MB")
        lbl_saved.setStyleSheet("font-size: 11px; color: #888888;")
        header.addWidget(lbl_saved)

        header.addStretch()

        # Buttons
        btn_keep_best = QPushButton("Select Duplicates")
        btn_keep_best.setToolTip("Select all images except the recommended one to keep")
        btn_keep_best.setStyleSheet(
            "QPushButton { background:#1A3A1A; color:#4CAF50; border:1px solid #2D5A2D; "
            "border-radius:4px; padding:4px 10px; font-size:11px; }"
            "QPushButton:hover { background:#224422; }"
        )
        btn_keep_best.clicked.connect(self._select_all_except_best)
        header.addWidget(btn_keep_best)

        btn_clear = QPushButton("Clear")
        btn_clear.setStyleSheet(
            "QPushButton { background:#2A2A2E; color:#AAAAAA; border:1px solid #444; "
            "border-radius:4px; padding:4px 10px; font-size:11px; }"
            "QPushButton:hover { background:#3A3A3E; }"
        )
        btn_clear.clicked.connect(self._clear_selection)
        header.addWidget(btn_clear)

        outer.addLayout(header)

        # --- Horizontal scroll area of image cards ---
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFixedHeight(290)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")

        cards_container = QWidget()
        cards_container.setStyleSheet("background: transparent;")
        cards_row = QHBoxLayout(cards_container)
        cards_row.setAlignment(Qt.AlignLeft)
        cards_row.setSpacing(8)
        cards_row.setContentsMargins(0, 0, 0, 0)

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
            )
            card.selection_changed.connect(self.selection_changed.emit)
            self.cards.append(card)
            cards_row.addWidget(card)

        scroll.setWidget(cards_container)
        outer.addWidget(scroll)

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
