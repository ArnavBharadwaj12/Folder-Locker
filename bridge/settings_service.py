"""Application settings service backed by config.json."""

import json
import os

import main as backend

from .responses import err, ok

DEFAULT_SETTINGS = {
    "open_maximized_on_startup": False,
    "remember_window_size": True,
    "confirm_before_lock_folder": True,
    "confirm_before_unlock_folder": True,
    "confirm_before_remove_folder": True,
    "theme": "Light",
    "window_geometry": "1440x860",
}
BOOLEAN_KEYS = {
    "open_maximized_on_startup",
    "remember_window_size",
    "confirm_before_lock_folder",
    "confirm_before_unlock_folder",
    "confirm_before_remove_folder",
}


class SettingsService:
    def __init__(self, context):
        self.ctx = context

    def _load_config(self):
        backend.ensure_project_files()
        try:
            with open(backend.CONFIG_FILE, "r", encoding="utf-8") as config_file:
                data = json.load(config_file)
            return data if isinstance(data, dict) else {}
        except (OSError, json.JSONDecodeError):
            return {}

    def _save_config(self, data):
        try:
            with open(backend.CONFIG_FILE, "w", encoding="utf-8") as config_file:
                json.dump(data, config_file, indent=4)
        except OSError:
            pass

    def get_settings(self):
        config = self._load_config()
        settings = config.get("settings") if isinstance(config.get("settings"), dict) else {}
        merged = dict(DEFAULT_SETTINGS)
        merged.update({key: value for key, value in settings.items() if key in DEFAULT_SETTINGS})
        return ok({"settings": merged, "config": config})

    def save_settings(self, partial):
        if not isinstance(partial, dict):
            return err("INVALID_INPUT", "Settings must be an object.")
        config = self._load_config()
        settings = config.get("settings") if isinstance(config.get("settings"), dict) else {}
        for key, value in partial.items():
            if key not in DEFAULT_SETTINGS:
                continue
            if key in BOOLEAN_KEYS:
                settings[key] = bool(value)
            elif key == "theme":
                if value not in ("Dark", "Light"):
                    return err("INVALID_INPUT", "Theme must be Dark or Light.")
                settings[key] = value
            elif key == "window_geometry":
                if not isinstance(value, str) or len(value) > 64:
                    return err("INVALID_INPUT", "Invalid window geometry.")
                settings[key] = value
        config["settings"] = settings
        config["version"] = self.ctx.app_version
        config.setdefault("app_name", "Folder Locker")
        self._save_config(config)
        return ok({"settings": settings})
