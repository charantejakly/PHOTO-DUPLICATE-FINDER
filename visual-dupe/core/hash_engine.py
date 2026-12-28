from PIL import Image, ExifTags
import imagehash
import logging

logger = logging.getLogger(__name__)


def get_file_hash(filepath: str, block_size: int = 65536) -> str:
    """Calculates SHA-256 hash for exact duplicate detection."""
    import hashlib
    sha256 = hashlib.sha256()
    try:
        with open(filepath, 'rb') as f:
            for block in iter(lambda: f.read(block_size), b''):
                sha256.update(block)
        return sha256.hexdigest()
    except Exception as e:
        logger.error(f"Failed to calculate SHA-256 for {filepath}: {e}")
        return ""


def get_perceptual_hashes(image: Image.Image) -> tuple:
    """
    Calculates pHash, dHash, and aHash for visual similarity.
    Returns (phash_str, dhash_str, ahash_str).
    All hashes are 8x8 (64-bit) by default.
    """
    try:
        if image is None:
            return "", "", ""

        # Ensure RGB for consistent hashing
        if image.mode != "RGB":
            image = image.convert("RGB")

        phash = imagehash.phash(image, hash_size=8)    # frequency-domain structural
        dhash = imagehash.dhash(image, hash_size=8)    # gradient/difference
        ahash = imagehash.average_hash(image, hash_size=8)  # average color

        return str(phash), str(dhash), str(ahash)
    except Exception as e:
        logger.error(f"Failed to calculate perceptual hashes: {e}")
        return "", "", ""
