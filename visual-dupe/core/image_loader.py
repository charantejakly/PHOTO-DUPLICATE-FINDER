import logging
import os

from PIL import Image, ImageOps

try:
    import pillow_heif
    pillow_heif.register_heif_opener()
    HEIF_SUPPORTED = True
except ImportError:
    HEIF_SUPPORTED = False

logger = logging.getLogger(__name__)

# EXIF tag IDs
_EXIF_ORIENTATION_TAG = 274
_EXIF_DATETIME_ORIGINAL_TAG = 36867
_TRANSPOSE_ORIENTATIONS = {5, 6, 7, 8}


def _to_rgb_composited(img: Image.Image) -> Image.Image:
    """Converts any Pillow image mode to RGB, compositing transparency onto white."""
    if img.mode == "RGB":
        return img
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        background = Image.new("RGB", rgba.size, (255, 255, 255))
        background.paste(rgba, mask=rgba.getchannel("A"))
        return background
    return img.convert("RGB")


def load_image_safe(filepath: str, max_size=(800, 800)) -> Image.Image | None:
    """Loads an image safely, applies all 8 EXIF orientations, handles alpha, and resizes."""
    try:
        with Image.open(filepath) as raw:
            transposed = ImageOps.exif_transpose(raw)
            img = _to_rgb_composited(transposed)
            if max_size:
                img.thumbnail(max_size, Image.Resampling.LANCZOS)
            # Ensure we hold an independent in-memory copy after the file closes
            return img.copy()
    except Exception as e:
        logger.error(f"Failed to load image {filepath}: {e}")
        return None


def extract_metadata(filepath: str) -> dict:
    """Extracts display-oriented resolution, format, and optional EXIF date without decoding pixels."""
    try:
        with Image.open(filepath) as img:
            width, height = img.width, img.height
            exif_date = ""
            try:
                exif = img.getexif()
                if exif is not None:
                    orientation = exif.get(_EXIF_ORIENTATION_TAG)
                    if orientation in _TRANSPOSE_ORIENTATIONS:
                        width, height = height, width
                    exif_date = str(exif.get(_EXIF_DATETIME_ORIGINAL_TAG, "") or "").strip()
            except Exception:
                pass
            return {
                "width": width,
                "height": height,
                "format": img.format or "UNKNOWN",
                "exif_date": exif_date,
            }
    except Exception as e:
        logger.debug(f"Failed to extract metadata for {filepath}: {e}")
        return {"width": 0, "height": 0, "format": "UNKNOWN", "exif_date": ""}


def get_file_stats(filepath: str) -> dict:
    """Gets basic file statistics, including an error flag and cloud-only indicator."""
    try:
        st = os.stat(filepath)
        from core.paths import is_cloud_only_stat
        return {
            "size": st.st_size,
            "modified": st.st_mtime,
            "cloud_only": is_cloud_only_stat(st),
            "error": False,
        }
    except Exception as e:
        logger.error(f"Failed to get file stats for {filepath}: {e}")
        return {"size": 0, "modified": 0.0, "cloud_only": False, "error": True}
