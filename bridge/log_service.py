"""Activity log service."""

import os
import shutil

import main as backend

from .responses import err, ok
from .validators import require_int


class LogService:
    def __init__(self, context):
        self.ctx = context

    def get_activity_log(self, offset=0, limit=200):
        try:
            offset = max(0, require_int(offset, "offset", minimum=0))
            limit = min(500, max(1, require_int(limit, "limit", minimum=1)))
        except Exception:
            offset, limit = 0, 200
        if not os.path.exists(backend.LOG_FILE):
            return ok({"lines": [], "total": 0})
        try:
            with open(backend.LOG_FILE, "r", encoding="utf-8", errors="replace") as log_file:
                lines = log_file.readlines()
        except OSError:
            return err("OPERATION_FAILED", "Could not read activity log.")
        newest_first = list(reversed(lines))
        page = newest_first[offset:offset + limit]
        return ok({"lines": [line.rstrip("\n") for line in page], "total": len(lines), "offset": offset, "limit": limit})

    def export_activity_log(self):
        if not os.path.exists(backend.LOG_FILE):
            return err("NOT_FOUND", "No activity log found to export.")
        window = self.ctx.window
        if window is None:
            return err("OPERATION_FAILED", "Native dialogs require the desktop window.")
        try:
            import webview
            export_path = window.create_file_dialog(
                webview.FileDialog.SAVE,
                save_filename="activity_log.txt",
                file_types=("Text (*.txt)",),
            )
        except Exception:
            return err("OPERATION_FAILED", "Could not open the save dialog.")
        if not export_path:
            return ok({"cancelled": True})
        export_path = export_path[0] if isinstance(export_path, (list, tuple)) else str(export_path)
        try:
            shutil.copy2(backend.LOG_FILE, export_path)
            backend.write_log("ACTIVITY LOG EXPORTED")
        except OSError:
            return err("OPERATION_FAILED", "Activity log export failed.")
        return ok({"path": export_path})
