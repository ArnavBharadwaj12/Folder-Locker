"""PyWebView entry point for Folder Locker."""

import json
import os
import re
import sys
from pathlib import Path

import main as backend
from bridge.context import AppContext
from bridge.api import Api
from bridge.stdout_guard import BridgeLogSink


APP_VERSION = "9.0.0"
# Dev-only debug mode: set FOLDER_LOCKER_DEBUG=1 to enable developer tools
DEBUG_MODE = os.environ.get("FOLDER_LOCKER_DEBUG", "0") == "1"
APP_NAME = "Folder Locker"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UI_DIR = os.path.join(BASE_DIR, "ui")
INDEX_FILE = os.path.join(UI_DIR, "index.html")
ICON_FILE = os.path.join(BASE_DIR, "Assets", "Folder Locker - icon.ico")

_GEOMETRY_RE = re.compile(r"^(\d{3,5})x(\d{3,5})$")


def _load_window_preferences():
    """Read saved window settings from config.json (read-only)."""
    prefs = {"width": 1600, "height": 900, "maximized": False, "theme": "Light"}
    try:
        with open(backend.CONFIG_FILE, "r", encoding="utf-8") as config_file:
            config = json.load(config_file)
        settings = config.get("settings") if isinstance(config, dict) else None
        if not isinstance(settings, dict):
            return prefs
        if settings.get("open_maximized_on_startup"):
            prefs["maximized"] = True
        if settings.get("remember_window_size", True):
            match = _GEOMETRY_RE.match(str(settings.get("window_geometry", "")))
            if match:
                prefs["width"] = int(match.group(1))
                prefs["height"] = int(match.group(2))
        prefs["theme"] = settings.get("theme", "Light")
    except Exception:
        pass
    return prefs


def _clamp_to_screen(width, height):
    """Keep the restored size inside the primary screen work area."""
    try:
        import ctypes

        screen_width = ctypes.windll.user32.GetSystemMetrics(0)  # SM_CXSCREEN
        screen_height = ctypes.windll.user32.GetSystemMetrics(1)  # SM_CYSCREEN
        if screen_width > 0:
            width = min(width, screen_width - 40)
        if screen_height > 0:
            height = min(height, screen_height - 80)
    except Exception:
        pass
    return max(width, 320), max(height, 240)


def _emit_window_state(window):
    """Push the native maximize/minimize state to the page."""
    try:
        from bridge import window_chrome

        hwnd = window_chrome.hwnd_of(window)
        state = {
            "maximized": window_chrome.is_maximized(hwnd) if hwnd else False,
            "minimized": window_chrome.is_minimized(hwnd) if hwnd else False,
        }
        window.evaluate_js(
            "window.FL && window.FL.emit('window-state', " + json.dumps(state) + ")"
        )
    except Exception:
        pass


def _on_shown(window):
    """Apply DWM chrome (rounded corners, max-size clamp) once visible."""
    try:
        from bridge import window_chrome

        hwnd = window_chrome.hwnd_of(window)
        if hwnd:
            window_chrome.install(hwnd)
            window_chrome.round_corners(hwnd)
    except Exception:
        pass

    # Delay maximize to allow window to fully initialize (like v8.0.0)
    try:
        prefs = _load_window_preferences()
        if prefs.get("maximized"):
            import threading
            threading.Timer(0.05, window.maximize).start()
    except Exception:
        pass

    _emit_window_state(window)


def _on_loaded(window):
    """Apply saved theme when page is fully loaded."""
    try:
        prefs = _load_window_preferences()
        theme = prefs.get("theme", "Light")
        # Normalize to lowercase for CSS selector
        theme_attr = theme.lower() if theme else "light"
        window.evaluate_js(f"document.documentElement.setAttribute('data-theme', '{theme_attr}');")
    except Exception:
        pass


def _on_restored(window):
    """Restore saved window geometry when unmaximizing."""
    try:
        prefs = _load_window_preferences()
        if prefs.get("remember_window_size", True):
            width, height = _clamp_to_screen(prefs["width"], prefs["height"])
            window.resize(width, height)
    except Exception:
        pass
    _emit_window_state(window)


def main():
    sink = BridgeLogSink(os.path.join(backend.APP_DATA_DIR, "bridge.log")).install()
    context = AppContext()
    api = Api(context)

    import webview

    prefs = _load_window_preferences()
    width, height = _clamp_to_screen(prefs["width"], prefs["height"])

    # When maximized is true, don't pass explicit width/height to avoid interference
    # with the maximize behavior. The window will maximize and use the saved geometry
    # when restored later.
    if prefs["maximized"]:
        width, height = 1600, 900  # Default size before maximize takes effect

    # Set window background color based on theme
    bg_color = "#0B0F14" if prefs.get("theme") == "Dark" else "#E5E5E5"

    window = webview.create_window(
        title=f"{APP_NAME} v{APP_VERSION}",
        url=Path(INDEX_FILE).as_uri(),
        js_api=api,
        width=width,
        height=height,
        min_size=(1000, 680),
        frameless=True,
        easy_drag=False,
        shadow=False,
        background_color=bg_color,
    )
    context.window = window
    try:
        window.set_icon(ICON_FILE)
    except Exception:
        pass

    # Keep the page's caption buttons in sync with native window state.
    try:
        window.events.shown += _on_shown
        window.events.loaded += _on_loaded
        window.events.maximized += _on_shown
        window.events.restored += _on_restored
        window.events.minimized += _on_shown
    except Exception:
        pass

    def on_closed():
        context.clear_session()
        try:
            backend.save_database_signature()
        except Exception:
            pass

    try:
        window.events.closed += on_closed
    except Exception:
        pass

    webview.start()


if __name__ == "__main__":
    main()
