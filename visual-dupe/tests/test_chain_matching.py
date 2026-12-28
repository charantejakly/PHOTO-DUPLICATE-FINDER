from core.grouping import classify_group_matches, group_similar_images


def test_chain_matching_marks_indirect_and_excludes_from_auto_select():
    # Construct 3 64-bit hashes: A-B differ slightly (>=85%), B-C differ slightly (>=85%),
    # A-C differ significantly (<85%).
    # 16 hex chars = 64 bits. 1 bit flip = 1/64 -> 98.4375% similarity.
    # Flip 8 bits from A to B (87.5% match) and 8 different bits from B to C (87.5% match).
    # Then A vs C has 16 bits flipped = 75.0% match (< 85% threshold)!
    h_a = "0000000000000000"  # 0 bits set
    h_b = "00000000000000ff"  # 8 bits set (dist A-B = 8 -> 87.5%)
    h_c = "000000000000ffff"  # 16 bits set (dist B-C = 8 -> 87.5%, dist A-C = 16 -> 75.0%)

    rec_a = {"filepath": "A.jpg", "sha256": "sa", "phash": h_a, "dhash": h_a, "ahash": h_a}
    rec_b = {"filepath": "B.jpg", "sha256": "sb", "phash": h_b, "dhash": h_b, "ahash": h_b}
    rec_c = {"filepath": "C.jpg", "sha256": "sc", "phash": h_c, "dhash": h_c, "ahash": h_c}

    sim_matrix = [("A.jpg", "B.jpg", 87.5), ("B.jpg", "C.jpg", 87.5)]
    groups = group_similar_images([rec_a, rec_b, rec_c], sim_matrix, threshold=85.0)
    assert len(groups) == 1
    assert {r["filepath"] for r in groups[0]} == {"A.jpg", "B.jpg", "C.jpg"}

    # Classify relative to kept photo A.jpg
    info = classify_group_matches(groups[0], rec_a, threshold=85.0)
    # Find keys safely regardless of cwd normalization
    by_name = {next(r["filepath"] for r in groups[0] if k.endswith(r["filepath"].lower())): v for k, v in info.items()}
    assert by_name["A.jpg"]["is_direct"] and not by_name["A.jpg"]["is_indirect"]
    assert by_name["B.jpg"]["is_direct"] and not by_name["B.jpg"]["is_indirect"]
    assert by_name["B.jpg"]["similarity"] == 87.5
    assert not by_name["C.jpg"]["is_direct"] and by_name["C.jpg"]["is_indirect"]
    assert by_name["C.jpg"]["similarity"] == 75.0


def test_group_widget_auto_select_skips_indirect_matches(tmp_path):
    from PySide6.QtWidgets import QApplication
    from ui.widgets.group_widget import GroupWidget

    _ = QApplication.instance() or QApplication([])
    h_a = "0000000000000000"
    h_b = "00000000000000ff"
    h_c = "000000000000ffff"

    # Make A the highest-resolution kept photo
    rec_a = {"filepath": str(tmp_path / "A.jpg"), "sha256": "sa", "phash": h_a, "dhash": h_a, "ahash": h_a, "width": 4000, "height": 3000, "file_size": 5_000_000, "format": "PNG"}
    rec_b = {"filepath": str(tmp_path / "B.jpg"), "sha256": "sb", "phash": h_b, "dhash": h_b, "ahash": h_b, "width": 2000, "height": 1500, "file_size": 2_000_000, "format": "JPEG"}
    rec_c = {"filepath": str(tmp_path / "C.jpg"), "sha256": "sc", "phash": h_c, "dhash": h_c, "ahash": h_c, "width": 1000, "height": 750, "file_size": 500_000, "format": "JPEG"}

    gw = GroupWidget(1, [rec_a, rec_b, rec_c], "VISUAL DUPLICATE", threshold=85.0)
    gw._select_all_except_best()
    checked = {card.filepath: card.is_checked() for card in gw.cards}
    assert checked[rec_a["filepath"]] is False   # kept photo
    assert checked[rec_b["filepath"]] is True    # direct match (87.5%)
    assert checked[rec_c["filepath"]] is False   # indirect chain match (75.0%)
    gw.close()
