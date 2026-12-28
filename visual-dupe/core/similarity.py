import logging
import imagehash
import numpy as np

logger = logging.getLogger(__name__)

# Precomputed 8-bit popcount lookup table for fast exact Hamming distance
_POPCOUNT_LUT = np.array([bin(i).count("1") for i in range(256)], dtype=np.uint8)


def _parse_hex64(hash_str: str) -> int | None:
    """Parses a 16-hex-character (64-bit) hash into an unsigned int, or None."""
    if not hash_str or len(hash_str) != 16:
        return None
    try:
        return int(hash_str, 16)
    except ValueError:
        return None


def compute_similar_pairs_fast(
    records: list[dict],
    threshold: float,
    cancel_event=None,
    progress_callback=None,
) -> list[tuple[str, str, float]]:
    """
    Exact, vectorized pairwise similarity computation for 64-bit hashes.
    Produces identical matches and scores to pairwise calculate_combined_similarity(),
    with automatic fallback for non-64-bit or malformed hashes.
    """
    n = len(records)
    if n < 2:
        return []

    fast_idx = []
    fallback_idx = []
    p_vals, d_vals, a_vals, has_a = [], [], [], []

    for idx, r in enumerate(records):
        pv = _parse_hex64(r.get("phash", ""))
        dv = _parse_hex64(r.get("dhash", ""))
        if pv is None or dv is None:
            fallback_idx.append(idx)
            continue
        av_raw = r.get("ahash", "")
        av = _parse_hex64(av_raw) if av_raw else None
        fast_idx.append(idx)
        p_vals.append(pv)
        d_vals.append(dv)
        a_vals.append(av if av is not None else 0)
        has_a.append(av is not None)

    results: list[tuple[str, str, float]] = []
    total_comparisons = max(1, (n * (n - 1)) // 2)
    comparisons_done = 0

    m = len(fast_idx)
    if m >= 2:
        p_arr = np.array(p_vals, dtype=np.uint64)
        d_arr = np.array(d_vals, dtype=np.uint64)
        a_arr = np.array(a_vals, dtype=np.uint64)
        has_a_arr = np.array(has_a, dtype=bool)
        fps = [records[idx]["filepath"] for idx in fast_idx]

        def _hamming_sim(arr: np.ndarray, val: np.uint64) -> np.ndarray:
            xor_bytes = np.bitwise_xor(arr, val).view(np.uint8).reshape(-1, 8)
            dist = _POPCOUNT_LUT[xor_bytes].sum(axis=1, dtype=np.float64)
            return (1.0 - (dist / 64.0)) * 100.0

        for i in range(m - 1):
            if cancel_event is not None and cancel_event.is_set():
                return results

            p_sim = _hamming_sim(p_arr[i + 1:], p_arr[i])
            d_sim = _hamming_sim(d_arr[i + 1:], d_arr[i])

            if has_a_arr[i]:
                both_a = has_a_arr[i + 1:]
                if both_a.all():
                    a_sim = _hamming_sim(a_arr[i + 1:], a_arr[i])
                    sim = (p_sim * 0.55) + (d_sim * 0.35) + (a_sim * 0.10)
                elif not both_a.any():
                    sim = (p_sim * 0.60) + (d_sim * 0.40)
                else:
                    a_sim = _hamming_sim(a_arr[i + 1:], a_arr[i])
                    sim = np.where(
                        both_a,
                        (p_sim * 0.55) + (d_sim * 0.35) + (a_sim * 0.10),
                        (p_sim * 0.60) + (d_sim * 0.40),
                    )
            else:
                sim = (p_sim * 0.60) + (d_sim * 0.40)

            hits = np.flatnonzero(sim >= threshold)
            fp_i = fps[i]
            for offset in hits:
                j = i + 1 + int(offset)
                results.append((fp_i, fps[j], float(sim[offset])))

            comparisons_done += (m - 1 - i)
            if progress_callback and ((i & 31) == 0 or i == m - 2):
                progress_callback(comparisons_done, total_comparisons, "Comparing images...")

    # Fallback for any non-64-bit or invalid hashes
    for idx_pos, idx1 in enumerate(fallback_idx):
        if cancel_event is not None and cancel_event.is_set():
            return results
        r1 = records[idx1]
        for idx2 in fast_idx + fallback_idx[idx_pos + 1:]:
            r2 = records[idx2]
            sim_val = calculate_combined_similarity(
                r1.get("phash", ""), r2.get("phash", ""),
                r1.get("dhash", ""), r2.get("dhash", ""),
                r1.get("ahash", ""), r2.get("ahash", ""),
            )
            if sim_val >= threshold:
                results.append((r1["filepath"], r2["filepath"], sim_val))
            comparisons_done += 1
        if progress_callback:
            progress_callback(comparisons_done, total_comparisons, "Comparing images...")

    return results


def calculate_similarity(hash1_str: str, hash2_str: str) -> float:
    """
    Calculates similarity percentage between two hash strings.
    Max Hamming distance is 64 (for 8x8 hash).
    Returns 0.0 if either hash is empty or invalid.
    """
    try:
        if not hash1_str or not hash2_str:
            return 0.0

        h1 = imagehash.hex_to_hash(hash1_str)
        h2 = imagehash.hex_to_hash(hash2_str)

        # Hamming distance
        distance = h1 - h2

        # Max distance for 8x8 hash is 64
        max_distance = len(h1.hash) * len(h1.hash[0])
        if max_distance == 0:
            return 0.0

        similarity = 1.0 - (distance / max_distance)
        return max(0.0, min(100.0, similarity * 100.0))
    except Exception as e:
        logger.debug(f"Invalid hash comparison ({hash1_str!r}, {hash2_str!r}): {e}")
        return 0.0


def calculate_combined_similarity(phash1: str, phash2: str, dhash1: str, dhash2: str,
                                   ahash1: str = "", ahash2: str = "") -> float:
    """
    Calculates a combined similarity score using pHash, dHash, and optionally aHash.

    pHash: perceptual hash — robust against resizing, slight compression, format changes.
    dHash: difference hash — gradient-based, catches structural layout changes.
    aHash: average hash — color/brightness average. Used as a tie-breaker.

    Weight: pHash (0.55) + dHash (0.35) + aHash (0.10)
    """
    p_sim = calculate_similarity(phash1, phash2)
    d_sim = calculate_similarity(dhash1, dhash2)

    if ahash1 and ahash2:
        a_sim = calculate_similarity(ahash1, ahash2)
        return (p_sim * 0.55) + (d_sim * 0.35) + (a_sim * 0.10)
    else:
        # Without aHash, weight pHash heavier
        return (p_sim * 0.60) + (d_sim * 0.40)
