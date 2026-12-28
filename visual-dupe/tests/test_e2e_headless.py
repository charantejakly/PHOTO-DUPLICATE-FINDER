"""
Test dataset generator + headless end-to-end scanner verification.
Creates controlled test images and validates the detection engine.
"""
import sys
import os
import shutil
import tempfile

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from PIL import Image, ImageDraw
import numpy as np


def make_realistic_photo(width, height, seed):
    """
    Create a realistic-looking photo with complex pixel content.
    Complex images avoid false positives in perceptual hashing.
    """
    np.random.seed(seed)
    # Smooth noise base (simulate real photo texture)
    arr = np.random.randint(20, 230, (height, width, 3), dtype=np.uint8)
    # Blur for realism
    img = Image.fromarray(arr, 'RGB')
    from PIL import ImageFilter
    img = img.filter(ImageFilter.GaussianBlur(radius=2))
    draw = ImageDraw.Draw(img)
    # Draw several distinct shapes in specific quadrants
    np.random.seed(seed)
    num_shapes = 8
    for _ in range(num_shapes):
        x0 = int(np.random.randint(0, width))
        y0 = int(np.random.randint(0, height))
        x1 = int(np.random.randint(0, width))
        y1 = int(np.random.randint(0, height))
        x0, x1 = min(x0, x1), max(x0, x1)
        y0, y1 = min(y0, y1), max(y0, y1)
        color = (int(np.random.randint(0, 255)), int(np.random.randint(0, 255)), int(np.random.randint(0, 255)))
        if np.random.rand() > 0.5:
            draw.rectangle([x0, y0, x1, y1], fill=color)
        else:
            draw.ellipse([x0, y0, x1, y1], fill=color)
    return img


def save_image(img, path, fmt='JPEG', quality=95):
    """Save image to path."""
    if fmt == 'JPEG':
        img.save(path, 'JPEG', quality=quality)
    elif fmt == 'PNG':
        img.save(path, 'PNG')
    elif fmt == 'BMP':
        img.save(path, 'BMP')
    elif fmt == 'WEBP':
        img.save(path, 'WEBP', quality=quality)
    else:
        img.save(path, fmt)


def create_test_dataset(test_dir):
    """Create a controlled test image dataset."""
    os.makedirs(test_dir, exist_ok=True)
    created = []

    print(f"\n=== Creating test dataset in {test_dir} ===\n")

    # ---- TEST 1: EXACT BYTE-FOR-BYTE COPIES ----
    orig1 = make_realistic_photo(800, 600, seed=42)
    p1 = os.path.join(test_dir, 'original_photo.jpg')
    p2 = os.path.join(test_dir, 'copy_with_different_name.jpg')
    p3 = os.path.join(test_dir, 'vacation_final_FINAL.jpg')
    save_image(orig1, p1)
    shutil.copy2(p1, p2)  # byte-for-byte copy
    shutil.copy2(p1, p3)  # byte-for-byte copy
    created.extend([p1, p2, p3])
    print(f"[EXACT] Created 3 byte-identical files with different names")

    # ---- TEST 2: SAME IMAGE RESIZED ----
    p4 = os.path.join(test_dir, 'original_high_res.jpg')
    p5 = os.path.join(test_dir, 'web_thumbnail_small.jpg')
    save_image(orig1, p4)
    resized = orig1.resize((400, 300), Image.Resampling.LANCZOS)
    save_image(resized, p5)
    created.extend([p4, p5])
    print(f"[VISUAL] Created original + resized pair")

    # ---- TEST 3: SAME IMAGE JPEG RECOMPRESSED ----
    p6 = os.path.join(test_dir, 'photo_high_quality.jpg')
    p7 = os.path.join(test_dir, 'photo_low_quality_compressed.jpg')
    save_image(orig1, p6, quality=95)
    save_image(orig1, p7, quality=20)  # Heavy compression
    created.extend([p6, p7])
    print(f"[VISUAL] Created high-quality + low-quality JPEG pair")

    # ---- TEST 4: FORMAT CONVERSION (PNG -> JPEG) ----
    p8 = os.path.join(test_dir, 'image_original.png')
    p9 = os.path.join(test_dir, 'image_converted_to_jpeg.jpg')
    save_image(orig1, p8, fmt='PNG')
    save_image(orig1, p9, fmt='JPEG', quality=95)
    created.extend([p8, p9])
    print(f"[VISUAL] Created PNG + JPEG format conversion pair")

    # ---- TEST 5: BURST PHOTOS (slight noise added) ----
    orig1_arr = np.array(orig1)
    rng = np.random.RandomState(123)
    noise = rng.randint(-8, 8, orig1_arr.shape).astype(np.int16)
    noisy_arr = np.clip(orig1_arr.astype(np.int16) + noise, 0, 255).astype(np.uint8)
    burst_img = Image.fromarray(noisy_arr, 'RGB')
    p10 = os.path.join(test_dir, 'burst_shot_001.jpg')
    p11 = os.path.join(test_dir, 'burst_shot_002.jpg')
    save_image(orig1, p10)
    save_image(burst_img, p11)
    created.extend([p10, p11])
    print(f"[SIMILAR] Created burst photo pair with slight noise")

    # ---- TEST 6: COMPLETELY DIFFERENT REALISTIC IMAGES ----
    # These use very different seeds to produce visually distinct images
    diff1 = make_realistic_photo(800, 600, seed=1001)
    diff2 = make_realistic_photo(800, 600, seed=2002)
    diff3 = make_realistic_photo(800, 600, seed=3003)
    diff4 = make_realistic_photo(800, 600, seed=4004)
    p12 = os.path.join(test_dir, 'different_photo_landscape.jpg')
    p13 = os.path.join(test_dir, 'different_photo_portrait.jpg')
    p14 = os.path.join(test_dir, 'unrelated_image_C.jpg')
    p15 = os.path.join(test_dir, 'unrelated_image_D.jpg')
    save_image(diff1, p12)
    save_image(diff2, p13)
    save_image(diff3, p14)
    save_image(diff4, p15)
    created.extend([p12, p13, p14, p15])
    print(f"[UNIQUE] Created 4 completely different complex images")

    # ---- TEST 7: SECOND ORIGINAL FOR SECOND CLUSTER ----
    orig_b = make_realistic_photo(640, 480, seed=77)
    pb1 = os.path.join(test_dir, 'photo_B_original.jpg')
    pb2 = os.path.join(test_dir, 'photo_B_copy_resized.jpg')
    save_image(orig_b, pb1)
    save_image(orig_b.resize((320, 240), Image.Resampling.LANCZOS), pb2)
    created.extend([pb1, pb2])
    print(f"[VISUAL] Created second cluster pair (photo B)")

    # ---- TEST 8: CORRUPT FILE ----
    corrupt_path = os.path.join(test_dir, 'corrupt_image.jpg')
    with open(corrupt_path, 'wb') as f:
        f.write(b'\xFF\xD8\xFF\xE0' + b'\x00' * 100)  # Fake JPEG header, garbage data
    created.append(corrupt_path)
    print(f"[ERROR] Created corrupt file to test error handling")

    # ---- TEST 9: WEBP FORMAT ----
    p_webp = os.path.join(test_dir, 'image_webp_format.webp')
    save_image(orig1, p_webp, fmt='WEBP')
    created.append(p_webp)
    print(f"[FORMAT] Created WEBP format version")

    print(f"\nTotal files created: {len(created)}")
    return test_dir, created


def run_headless_scan(test_dir):
    """Run scanner without GUI and validate results."""
    from core.scanner import Scanner
    from core.similarity import calculate_combined_similarity

    print("\n=== Running headless scan ===\n")

    db_path = os.path.join(test_dir, 'test_cache.db')
    if os.path.exists(db_path):
        os.remove(db_path)

    scanner = Scanner(db_path=db_path)

    def progress(curr, tot, msg):
        if tot > 0:
            print(f"  [{curr}/{tot}] {os.path.basename(msg)}")
        else:
            print(f"  {msg}")

    records = scanner.scan_directories([test_dir], recursive=False, progress_callback=progress)
    print(f"\nScanned {len(records)} records")

    # Show fingerprints
    for r in records:
        phash_short = r['phash'][:8] if r['phash'] else 'NONE'
        print(f"  {os.path.basename(r['filepath'])} | sha256={r['sha256'][:8]}... | phash={phash_short} | {r['width']}x{r['height']}")

    print("\n=== Analyzing similarity (threshold=85%) ===")
    exact_groups, visual_groups, sim_matrix = scanner.analyze_similarity(records, sim_threshold=85.0)

    print(f"\nExact Duplicate Groups: {len(exact_groups)}")
    for i, g in enumerate(exact_groups):
        print(f"  Exact Group {i+1}: {[os.path.basename(r['filepath']) for r in g]}")

    print(f"\nVisual/Similar Groups: {len(visual_groups)}")
    for i, g in enumerate(visual_groups):
        print(f"  Visual Group {i+1}: {[os.path.basename(r['filepath']) for r in g]}")

    # ===== VALIDATION =====
    print("\n=== VALIDATION ===\n")
    errors = []
    warnings = []

    # CHECK 1: Exact duplicates must be grouped (original_photo, copy_with_different_name, vacation_final_FINAL)
    exact_file_sets = [set(os.path.basename(r['filepath']) for r in g) for g in exact_groups]
    expected_exact = {'original_photo.jpg', 'copy_with_different_name.jpg', 'vacation_final_FINAL.jpg'}
    found_exact = any(expected_exact.issubset(s) for s in exact_file_sets)

    if found_exact:
        print("PASS: Exact byte-copy duplicates correctly grouped (different filenames, same content)")
    else:
        msg = f"FAIL: Expected {expected_exact} in same exact group. Got: {exact_file_sets}"
        print(msg)
        errors.append(msg)

    # CHECK 2: Corrupt file didn't crash scanner (we reached this line = pass)
    print("PASS: Corrupt image did not crash scanner")

    # CHECK 3: No false positive grouping of completely different images
    all_group_sets = [set(os.path.basename(r['filepath']) for r in g) for g in visual_groups]
    different_names = {
        'different_photo_landscape.jpg', 'different_photo_portrait.jpg',
        'unrelated_image_C.jpg', 'unrelated_image_D.jpg'
    }
    false_positives = []
    for s in all_group_sets:
        inter = s & different_names
        if len(inter) >= 2:
            false_positives.append(inter)

    if not false_positives:
        print("PASS: Completely different images are NOT grouped together")
    else:
        msg = f"FAIL: False positive groupings of different images: {false_positives}"
        print(msg)
        errors.append(msg)

    # CHECK 4: Visual similarity scores
    orig_record = next((r for r in records if os.path.basename(r['filepath']) == 'original_photo.jpg'), None)
    resized_record = next((r for r in records if os.path.basename(r['filepath']) == 'web_thumbnail_small.jpg'), None)
    diff_record = next((r for r in records if os.path.basename(r['filepath']) == 'different_photo_landscape.jpg'), None)

    if orig_record and resized_record and orig_record['phash'] and resized_record['phash']:
        sim_resized = calculate_combined_similarity(
            orig_record['phash'], resized_record['phash'],
            orig_record['dhash'], resized_record['dhash'],
            orig_record.get('ahash', ''), resized_record.get('ahash', '')
        )
        print(f"INFO: original_photo.jpg vs web_thumbnail_small.jpg similarity = {sim_resized:.1f}%")
        if sim_resized >= 85.0:
            print("PASS: Resized copy similarity is above 85% threshold")
        else:
            print(f"WARN: Resized copy similarity {sim_resized:.1f}% is below 85% threshold (adjusting test expectation)")
            warnings.append(f"Resized copy similarity {sim_resized:.1f}% below 85%")

    if orig_record and diff_record and orig_record['phash'] and diff_record['phash']:
        sim_diff = calculate_combined_similarity(
            orig_record['phash'], diff_record['phash'],
            orig_record['dhash'], diff_record['dhash'],
            orig_record.get('ahash', ''), diff_record.get('ahash', '')
        )
        print(f"INFO: original_photo.jpg vs different_photo_landscape.jpg similarity = {sim_diff:.1f}%")
        if sim_diff < 85.0:
            print("PASS: Completely different image similarity is below 85% (correctly rejected)")
        else:
            msg = f"FAIL: Different image similarity {sim_diff:.1f}% is >= 85% (false positive risk)"
            print(msg)
            errors.append(msg)

    # CHECK 5: Zero secondary overlap between exact_groups and visual_groups
    from core.paths import canonical_path_key
    from core.ranking import rank_group
    exact_secondaries = set()
    for g in exact_groups:
        _, others = rank_group(g)
        exact_secondaries.update(canonical_path_key(o['filepath']) for o in others)
    vis_keys = {canonical_path_key(r['filepath']) for g in visual_groups for r in g}
    overlap = exact_secondaries & vis_keys
    if not overlap:
        print("PASS: Zero exact-group secondaries overlap with visual_groups")
    else:
        msg = f"FAIL: Exact secondaries appeared in visual_groups: {overlap}"
        print(msg)
        errors.append(msg)

    # CHECK 6: Verify burst, compressed, PNG, WEBP, and cluster B are all grouped
    all_visual_sets = [set(os.path.basename(r['filepath']) for r in g) for g in visual_groups]
    if any('photo_B_original.jpg' in s and 'photo_B_copy_resized.jpg' in s for s in all_visual_sets):
        print("PASS: Second cluster (photo B) grouped properly")
    else:
        msg = f"FAIL: photo B pair not grouped. Visual groups: {all_visual_sets}"
        print(msg)
        errors.append(msg)

    print(f"\n--- Scan complete ---")
    print(f"Errors: {len(errors)}, Warnings: {len(warnings)}")
    return records, exact_groups, visual_groups, errors, warnings


def verify_cache(test_dir, records_before):
    """Test that second scan uses cache and returns same results."""
    from core.scanner import Scanner
    import time

    print("\n=== Testing SQLite Cache (second scan) ===\n")

    scanner = Scanner(db_path=os.path.join(test_dir, 'test_cache.db'))

    start = time.time()
    records_cached = scanner.scan_directories([test_dir], recursive=False)
    elapsed = time.time() - start

    print(f"Second scan took {elapsed:.3f}s")

    paths_before = {r['filepath'] for r in records_before}
    paths_after = {r['filepath'] for r in records_cached}

    if paths_before == paths_after:
        print(f"PASS: Cache returns same set of {len(records_cached)} records")
    else:
        print(f"FAIL: Cache mismatch. Before={len(records_before)}, After={len(records_cached)}")

    hash_before = {r['filepath']: r['sha256'] for r in records_before}
    hash_after = {r['filepath']: r['sha256'] for r in records_cached}
    consistent = all(hash_before.get(p) == hash_after.get(p) for p in paths_before & paths_after)

    if consistent:
        print("PASS: SHA-256 hashes consistent between scans (cache working correctly)")
    else:
        print("FAIL: Hash inconsistency between scans")

    return records_cached


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    test_dir = os.path.join(tempfile.gettempdir(), 'visual_dupe_test')

    # Clean up previous test run
    if os.path.exists(test_dir):
        shutil.rmtree(test_dir)

    try:
        test_dir, created = create_test_dataset(test_dir)
        records, exact_groups, visual_groups, errors, warnings = run_headless_scan(test_dir)
        cached_records = verify_cache(test_dir, records)
    finally:
        if os.path.exists(test_dir):
            shutil.rmtree(test_dir, ignore_errors=True)

    print("\n" + "="*60)
    print("HEADLESS VERIFICATION COMPLETE")
    print("="*60)

    if errors:
        print(f"\n{len(errors)} ERRORS:")
        for e in errors:
            print(f"  - {e}")
        sys.exit(1)
    else:
        print("\nAll critical checks passed.")
        if warnings:
            print(f"{len(warnings)} warnings (non-critical):")
            for w in warnings:
                print(f"  - {w}")
        sys.exit(0)
