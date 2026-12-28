import json
import os

SETTINGS_FILE = "config.json"

DEFAULT_SETTINGS = {
    "theme": "dark",
    "exact_threshold": 100.0,
    "near_duplicate_threshold": 95.0,
    "similar_threshold": 85.0,
    "include_subfolders": True,
    "delete_to_recycle_bin": True,
    "confirm_deletion": True
}

class Settings:
    def __init__(self):
        self.settings = DEFAULT_SETTINGS.copy()
        self.load()
        
    def load(self):
        if os.path.exists(SETTINGS_FILE):
            try:
                with open(SETTINGS_FILE, 'r') as f:
                    loaded = json.load(f)
                    self.settings.update(loaded)
            except Exception:
                pass
                
    def save(self):
        try:
            with open(SETTINGS_FILE, 'w') as f:
                json.dump(self.settings, f, indent=4)
        except Exception:
            pass
            
    def get(self, key, default=None):
        return self.settings.get(key, default)
        
    def set(self, key, value):
        self.settings[key] = value
        self.save()

# Global settings instance
app_settings = Settings()
