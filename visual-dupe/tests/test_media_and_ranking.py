import numpy as np
from pathlib import Path
from PIL import Image, ImageDraw, ImageOps

from core.image_loader import HEIF_SUPPORTED, extract_metadata, load_image_safe
from core.ranking import calculate_quality_score, rank_group
from core.scanner import Scanner


def test_all_exif_orientations_match_pillow_exif_transpose(tmp_path: Path):
    img = Image.new("RGB", (100, 60), (255, 0, 0))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 25, 25], fill=(0, 255, 0))     # top-left green
    d.rectangle([75, 35, 100, 60], fill=(0, 0, 255))  # bottom-right blue

    for orient in range(1, 9):
        p = tmp_path / f"orient_{orient}.jpg"
        exif = img.getexif()
        exif[274] = orient
        img.save(p, "JPEG", exif=exif)

        with Image.open(p) as raw:
            expected = ImageOps.exif_transpose(raw).convert("RGB")
        got = load_image_safe(str(p), max_size=None)
        assert got is not None
        assert got.size == expected.size, f"orient={orient} size mismatch"
        diff = float(np.abs(np.array(expected, dtype=float) - np.array(got, dtype=float)).mean())
        assert diff == 0.0, f"orient={orient} pixel diff={diff}"

        meta = extract_metadata(str(p))
        assert (meta["width"], meta["height"]) == expected.size, f"orient={orient} meta dims mismatch"


def test_rgba_transparent_png_composites_onto_white(tmp_path: Path):
    p_white = tmp_path / "tw.png"
    p_black = tmp_path / "tb.png"
    Image.new("RGBA", (60, 60), (255, 255, 255, 0)).save(p_white, "PNG")
    Image.new("RGBA", (60, 60), (0, 0, 0, 0)).save(p_black, "PNG")

    assert load_image_safe(str(p_white)).getpixel((0, 0)) == (255, 255, 255)
    assert load_image_safe(str(p_black)).getpixel((0, 0)) == (255, 255, 255)


def test_real_heic_file_decodes_and_matches_jpeg_copy(tmp_path: Path):
    assert HEIF_SUPPORTED is True
    rng = np.random.RandomState(7)
    arr = rng.randint(30, 220, (300, 400, 3), dtype=np.uint8)
    img = Image.fromarray(arr, "RGB")
    draw = ImageDraw.Draw(img)
    draw.rectangle([20, 20, 180, 180], fill=(240, 40, 40))
    draw.ellipse([200, 80, 360, 240], fill=(40, 120, 240))

    heic_path = tmp_path / "real_photo.heic"
    jpg_path = tmp_path / "converted_photo.jpg"
    img.save(heic_path, format="HEIF", quality=90)
    img.save(jpg_path, format="JPEG", quality=92)

    meta = extract_metadata(str(heic_path))
    assert meta["format"] == "HEIF"
    assert (meta["width"], meta["height"]) == (400, 300)

    loaded = load_image_safe(str(heic_path))
    assert loaded is not None

    with Scanner(db_path=str(tmp_path / "cache.db")) as scanner:
        records = scanner.scan_directories([str(tmp_path)], recursive=False)
        assert len(records) == 2
        assert all(r["phash"] and r["dhash"] and r["ahash"] for r in records)
        _, visual_groups, _ = scanner.analyze_similarity(records, sim_threshold=85.0)
        assert len(visual_groups) == 1


def test_ranking_resolution_first_then_format_then_size_and_null_safe():
    # Uncapped resolution: 48MP JPEG beats 4K PNG
    r_48mp_jpg = {"filepath": "big.jpg", "width": 8000, "height": 6000, "file_size": 4_000_000, "format": "JPEG"}
    r_4k_png = {"filepath": "4k.png", "width": 3840, "height": 2160, "file_size": 6_000_000, "format": "PNG"}
    best, _ = rank_group([r_4k_png, r_48mp_jpg])
    assert best["filepath"] == "big.jpg"
    assert calculate_quality_score(r_48mp_jpg) > calculate_quality_score(r_4k_png)

    # Same resolution: lossless 4K PNG (2MB) beats bloated 4K BMP (25MB)
    r_4k_bmp = {"filepath": "huge.bmp", "width": 3840, "height": 2160, "file_size": 25_000_000, "format": "BMP"}
    r_4k_png_small = {"filepath": "small.png", "width": 3840, "height": 2160, "file_size": 2_000_000, "format": "PNG"}
    best2, _ = rank_group([r_4k_bmp, r_4k_png_small])
    assert best2["filepath"] == "small.png"

    # Same resolution & format: larger file size wins
    r_j_hi = {"filepath": "hi.jpg", "width": 1920, "height": 1080, "file_size": 3_000_000, "format": "JPEG"}
    r_j_lo = {"filepath": "lo.jpg", "width": 1920, "height": 1080, "file_size": 500_000, "format": "JPEG"}
    best3, _ = rank_group([r_j_lo, r_j_hi])
    assert best3["filepath"] == "hi.jpg"

    # Exact duplicate tie-breaker prefers clean name over "copy"/"(1)" and is order-independent
    r_copy = {"filepath": "photo - Copy.jpg", "width": 1000, "height": 1000, "file_size": 100_000, "format": "JPEG"}
    r_orig = {"filepath": "photo.jpg", "width": 1000, "height": 1000, "file_size": 100_000, "format": "JPEG"}
    assert rank_group([r_copy, r_orig])[0]["filepath"] == "photo.jpg"
    assert rank_group([r_orig, r_copy])[0]["filepath"] == "photo.jpg"

    # format=None must never crash
    r_none = {"filepath": "none.jpg", "width": 100, "height": 100, "file_size": 100, "format": None}
    assert calculate_quality_score(r_none) >= 0.0
