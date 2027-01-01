import json
import logging
import os
import sys

logger = logging.getLogger(__name__)

APP_VERSION = "1.0.0"


def get_resource_path(relative_path: str) -> str:
    """Resolves bundled asset paths for both source runs and PyInstaller frozen builds."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base_dir = sys._MEIPASS
    else:
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_dir, relative_path)


def get_data_dir() -> str:
    """
    Returns the writable folder for config.json, cache.db, and visual_dupe.log.
    In frozen builds, prefers the EXE folder (portable mode) and falls back to
    %LOCALAPPDATA%\\VisualDupe if the EXE folder is read-only.
    """
    if getattr(sys, "frozen", False):
        exe_dir = os.path.dirname(sys.executable)
        probe_path = os.path.join(exe_dir, ".visual_dupe_write_test")
        try:
            with open(probe_path, "w", encoding="utf-8") as f:
                f.write("")
            os.remove(probe_path)
            return exe_dir
        except OSError:
            local_base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
            fallback = os.path.join(local_base, "VisualDupe")
            os.makedirs(fallback, exist_ok=True)
            return fallback
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


_APP_DIR = get_data_dir()
SETTINGS_FILE = os.path.join(_APP_DIR, "config.json")

DEFAULT_SETTINGS = {
    "similar_threshold": 85.0,
    "include_subfolders": True,
    "theme": "dark",
}


def validate_theme(value, default: str = "dark") -> str:
    if isinstance(value, str) and value.lower() in ("dark", "light"):
        return value.lower()
    return default


def validate_threshold(value, default: float = 85.0) -> float:
    """Validates and coerces a similarity threshold into [0.0, 100.0]."""
    try:
        num = float(value)
    except (TypeError, ValueError):
        return default
    if num < 0.0 or num > 100.0 or num != num:  # rejects NaN
        return default
    return num


class Settings:
    def __init__(self, settings_file: str = SETTINGS_FILE):
        self.settings_file = settings_file
        self.settings = DEFAULT_SETTINGS.copy()
        self.load()

    def load(self):
        if not os.path.exists(self.settings_file):
            return
        try:
            with open(self.settings_file, 'r', encoding='utf-8') as f:
                loaded = json.load(f)
            if not isinstance(loaded, dict):
                logger.warning(f"Settings file {self.settings_file} must contain a JSON object; using defaults.")
                return
            if "similar_threshold" in loaded:
                self.settings["similar_threshold"] = validate_threshold(
                    loaded["similar_threshold"], DEFAULT_SETTINGS["similar_threshold"]
                )
            if "include_subfolders" in loaded:
                if isinstance(loaded["include_subfolders"], bool):
                    self.settings["include_subfolders"] = loaded["include_subfolders"]
                else:
                    logger.warning("Invalid include_subfolders setting; using default.")
            if "theme" in loaded:
                self.settings["theme"] = validate_theme(loaded["theme"], DEFAULT_SETTINGS["theme"])
        except Exception as e:
            logger.warning(f"Failed to load settings from {self.settings_file}: {e}")

    def save(self):
        try:
            with open(self.settings_file, 'w', encoding='utf-8') as f:
                json.dump(self.settings, f, indent=4)
        except Exception as e:
            logger.error(f"Failed to save settings to {self.settings_file}: {e}")

    def get(self, key, default=None):
        return self.settings.get(key, default)

    def set(self, key, value):
        if key == "similar_threshold":
            value = validate_threshold(value, DEFAULT_SETTINGS["similar_threshold"])
        elif key == "include_subfolders":
            value = bool(value)
        elif key == "theme":
            value = validate_theme(value, DEFAULT_SETTINGS["theme"])
        self.settings[key] = value
        self.save()


# Global settings instance
app_settings = Settings()
