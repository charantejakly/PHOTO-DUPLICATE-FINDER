def calculate_quality_score(record: dict) -> float:
    """
    Calculates a quality score for an image to determine which one is "best" to keep.
    Factors:
    - Resolution (width * height)
    - File size (often less compression means better quality, but up to a point)
    - Format preference
    """
    score = 0.0
    
    width = record.get('width', 0)
    height = record.get('height', 0)
    file_size = record.get('file_size', 0)
    fmt = record.get('format', '').upper()
    
    # 1. Resolution score (max ~50 points for 4K)
    pixels = width * height
    target_pixels = 3840 * 2160 # 4K
    res_score = min(50.0, (pixels / target_pixels) * 50.0) if target_pixels else 0
    score += res_score
    
    # 2. Format preference (max ~20 points)
    format_scores = {
        'TIFF': 20,
        'PNG': 18,
        'HEIC': 16,
        'JPEG': 15,
        'JPG': 15,
        'WEBP': 14,
        'BMP': 10
    }
    score += format_scores.get(fmt, 5)
    
    # 3. File size score (max ~30 points)
    # We prefer larger file size assuming less compression, up to a reasonable cap (e.g. 10MB)
    target_size = 10 * 1024 * 1024
    size_score = min(30.0, (file_size / target_size) * 30.0) if target_size else 0
    score += size_score
    
    return min(100.0, score)

def rank_group(group: list[dict]) -> tuple[dict, list[dict]]:
    """
    Takes a group of duplicate/similar images and returns (recommended_keep, others).
    """
    if not group:
        return None, []
        
    scored = [(record, calculate_quality_score(record)) for record in group]
    
    # Sort descending by score
    scored.sort(key=lambda x: x[1], reverse=True)
    
    best_record = scored[0][0]
    others = [item[0] for item in scored[1:]]
    
    return best_record, others
