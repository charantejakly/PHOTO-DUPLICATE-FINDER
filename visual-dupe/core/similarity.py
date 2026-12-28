import imagehash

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
    except Exception:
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
