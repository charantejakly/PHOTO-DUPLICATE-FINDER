import random
import threading
import time

from core.similarity import calculate_combined_similarity, compute_similar_pairs_fast


def _rand_hex64(rng: random.Random) -> str:
    return f"{rng.getrandbits(64):016x}"


def test_fast_similarity_matches_bruteforce_exactly():
    rng = random.Random(42)
    records = []
    # Mix of clustered near-dupes, random hashes, and missing ahash
    base_p = _rand_hex64(rng)
    base_d = _rand_hex64(rng)
    base_a = _rand_hex64(rng)
    for i in range(80):
        if i % 10 == 0:
            # Flip 0..6 bits from base so we hit around threshold boundaries
            p_int = int(base_p, 16) ^ ((1 << (i // 10)) - 1)
            d_int = int(base_d, 16) ^ ((1 << (i // 10)) - 1)
            a_int = int(base_a, 16) ^ ((1 << (i // 10)) - 1)
            records.append({
                "filepath": f"img_{i}.jpg",
                "phash": f"{p_int:016x}",
                "dhash": f"{d_int:016x}",
                "ahash": "" if i % 20 == 0 else f"{a_int:016x}",
            })
        else:
            records.append({
                "filepath": f"img_{i}.jpg",
                "phash": _rand_hex64(rng),
                "dhash": _rand_hex64(rng),
                "ahash": "" if i % 5 == 0 else _rand_hex64(rng),
            })

    threshold = 85.0
    fast = compute_similar_pairs_fast(records, threshold=threshold)
    fast_map = {tuple(sorted((a, b))): s for a, b, s in fast}

    ref_map = {}
    for i in range(len(records)):
        for j in range(i + 1, len(records)):
            r1, r2 = records[i], records[j]
            s = calculate_combined_similarity(
                r1["phash"], r2["phash"],
                r1["dhash"], r2["dhash"],
                r1["ahash"], r2["ahash"],
            )
            if s >= threshold:
                ref_map[tuple(sorted((r1["filepath"], r2["filepath"])))] = s

    assert set(fast_map.keys()) == set(ref_map.keys())
    for k in ref_map:
        assert abs(fast_map[k] - ref_map[k]) < 1e-9


def test_fast_similarity_1000_images_speed():
    rng = random.Random(123)
    records = [
        {
            "filepath": f"lib_{i}.jpg",
            "phash": _rand_hex64(rng),
            "dhash": _rand_hex64(rng),
            "ahash": _rand_hex64(rng),
        }
        for i in range(1000)
    ]
    t0 = time.perf_counter()
    pairs = compute_similar_pairs_fast(records, threshold=85.0)
    elapsed = time.perf_counter() - t0
    print(f"\n1000 images (499,500 pairs) analyzed in {elapsed:.3f}s, matches={len(pairs)}")
    assert elapsed < 2.0


def test_fast_similarity_respects_cancel_event():
    rng = random.Random(7)
    records = [
        {"filepath": f"c_{i}.jpg", "phash": _rand_hex64(rng), "dhash": _rand_hex64(rng), "ahash": _rand_hex64(rng)}
        for i in range(200)
    ]
    ev = threading.Event()
    ev.set()
    assert compute_similar_pairs_fast(records, threshold=85.0, cancel_event=ev) == []
