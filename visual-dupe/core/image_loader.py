from PIL import Image, ExifTags
import logging
import os
import shutil

logger = logging.getLogger(__name__)

def load_image_safe(filepath: str, max_size=(800, 800)) -> Image.Image:
    """Loads an image safely, applies EXIF orientation, and resizes for fast processing."""
    try:
        with Image.open(filepath) as raw:
            img = raw.copy()
        # Apply EXIF orientation
        try:
            orientation = None
            for key in ExifTags.TAGS.keys():
                if ExifTags.TAGS[key] == 'Orientation':
                    orientation = key
                    break
            
            if orientation is not None:
                exif = img.getexif()
                if exif is not None and orientation in exif:
                    if exif[orientation] == 3:
                        img = img.rotate(180, expand=True)
                    elif exif[orientation] == 6:
                        img = img.rotate(270, expand=True)
                    elif exif[orientation] == 8:
                        img = img.rotate(90, expand=True)
        except Exception as e:
            logger.debug(f"Could not apply EXIF for {filepath}: {e}")
            
        # Ensure RGB
        if img.mode != 'RGB':
            img = img.convert('RGB')
        
        if max_size:
            img.thumbnail(max_size, Image.Resampling.LANCZOS)
            
        return img
    except Exception as e:
        logger.error(f"Failed to load image {filepath}: {e}")
        return None

def extract_metadata(filepath: str) -> dict:
    """Extracts resolution and format metadata without loading the entire image."""
    try:
        with Image.open(filepath) as img:
            return {
                "width": img.width,
                "height": img.height,
                "format": img.format or "UNKNOWN",
            }
    except Exception as e:
        logger.debug(f"Failed to extract metadata for {filepath}: {e}")
        return {"width": 0, "height": 0, "format": "UNKNOWN"}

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

