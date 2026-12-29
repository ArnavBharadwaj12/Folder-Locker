"""Vault JSON export/import service."""

import json
import os
import secrets
import tempfile
import time

import main as backend

from .mapping import folder_to_dict
from .responses import err, ok
from .validators import (
    MAX_LIST_ITEMS,
    MAX_STRING,
    ValidationError,
    require_enum,
    require_string,
    validate_file_path,
    validate_folder_path,
    validate_json_payload,
)


class VaultJsonService:
    def __init__(self, context):
        self.ctx = context

    def export_vault_json(self):
        window = self.ctx.window
        if window is None:
            return err("OPERATION_FAILED", "Native dialogs require the desktop window.")
        try:
            import webview
            export_path = window.create_file_dialog(
                webview.FileDialog.SAVE,
                save_filename="folder_locker_vault.json",
                file_types=("JSON (*.json)",),
            )
        except Exception:
            return err("OPERATION_FAILED", "Could not open the save dialog.")
        if not export_path:
            return ok({"cancelled": True})
        export_path = export_path[0] if isinstance(export_path, (list, tuple)) else str(export_path)
        with self.ctx.db() as connection:
            folders = backend.get_registered_folders(connection)
        registry_path = os.path.join(backend.APP_DATA_DIR, "encrypted_files.json")
        try:
            with open(registry_path, "r", encoding="utf-8") as registry_file:
                encrypted_files = json.load(registry_file)
        except (OSError, json.JSONDecodeError):
            encrypted_files = []
        payload = {
            "app": "Folder Locker",
            "version": self.ctx.app_version,
            "exported_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "folders": [folder_to_dict(folder) for folder in folders],
            "encrypted_files": encrypted_files if isinstance(encrypted_files, list) else [],
        }
        try:
            with open(export_path, "w", encoding="utf-8") as export_file:
                json.dump(payload, export_file, indent=2)
        except OSError:
            return err("OPERATION_FAILED", "Vault backup export failed.")
        return ok({"path": export_path, "folders": len(payload["folders"]), "encrypted_files": len(payload["encrypted_files"])})

    def import_vault_json(self):
        window = self.ctx.window
        if window is None:
            return err("OPERATION_FAILED", "Native dialogs require the desktop window.")
        try:
            import webview
            selected = window.create_file_dialog(webview.FileDialog.OPEN, file_types=("JSON (*.json)",))
        except Exception:
            return err("OPERATION_FAILED", "Could not open the open dialog.")
        if not selected:
            return ok({"cancelled": True})
        import_path = selected[0] if isinstance(selected, (list, tuple)) else str(selected)
        try:
            with open(import_path, "r", encoding="utf-8") as import_file:
                payload = validate_json_payload(import_file.read())
        except (OSError, ValidationError):
            return err("INVALID_INPUT", "Could not read backup file.")
        if not isinstance(payload, dict):
            return err("INVALID_INPUT", "Invalid backup JSON file format.")
        imported = 0
        skipped = []
        folders = payload.get("folders", [])
        encrypted_files = payload.get("encrypted_files", [])
        if not isinstance(folders, list) or len(folders) > MAX_LIST_ITEMS:
            return err("INVALID_INPUT", "Invalid folders list.")
        if not isinstance(encrypted_files, list) or len(encrypted_files) > MAX_LIST_ITEMS:
            return err("INVALID_INPUT", "Invalid encrypted files list.")
        with self.ctx.write_lock:
            with self.ctx.db() as connection:
                for index, entry in enumerate(folders):
                    if not isinstance(entry, dict):
                        skipped.append({"index": index, "reason": "invalid entry"})
                        continue
                    raw_path = entry.get("path") or entry.get("folder_path")
                    try:
                        folder_path = validate_folder_path(str(raw_path or ""), must_exist=True)
                    except ValidationError:
                        skipped.append({"index": index, "reason": "invalid path"})
                        continue
                    if backend.folder_path_exists(connection, folder_path):
                        skipped.append({"index": index, "reason": "duplicate"})
                        continue
                    folder_name = os.path.basename(os.path.normpath(folder_path))
                    try:
                        nickname = require_string(str(entry.get("nickname") or entry.get("name") or folder_name), "nickname", max_length=255)
                    except ValidationError:
                        skipped.append({"index": index, "reason": "invalid nickname"})
                        continue
                    status = entry.get("status")
                    status_label = entry.get("status_label")
                    backend_status = backend.STATUS_REGISTERED
                    if status == backend.STATUS_HIDDEN or status_label == "Hidden":
                        backend_status = backend.STATUS_HIDDEN
                    elif status == backend.STATUS_LOCKED or status_label == "Locked":
                        backend_status = backend.STATUS_REGISTERED
                    try:
                        cursor = connection.cursor()
                        cursor.execute(
                            """
                            INSERT INTO folders (nickname, folder_name, folder_path, status, date_added)
                            VALUES (?, ?, ?, ?, date('now', 'localtime'))
                            """,
                            (nickname, folder_name, folder_path, backend_status),
                        )
                        folder_id = cursor.lastrowid
                        connection.commit()
                        if backend_status == backend.STATUS_HIDDEN:
                            if backend.apply_hidden_attribute(folder_path, True):
                                backend.update_folder_status(connection, folder_id, backend.STATUS_HIDDEN)
                                backend.write_log(f"HIDE FOLDER | {nickname}")
                            else:
                                backend.update_folder_status(connection, folder_id, backend.STATUS_REGISTERED)
                        imported += 1
                    except backend.sqlite3.IntegrityError:
                        skipped.append({"index": index, "reason": "duplicate"})
                    except backend.sqlite3.Error:
                        skipped.append({"index": index, "reason": "database error"})
        registry_path = os.path.join(backend.APP_DATA_DIR, "encrypted_files.json")
        registry_items = []
        try:
            with open(registry_path, "r", encoding="utf-8") as registry_file:
                existing = json.load(registry_file)
            if isinstance(existing, list):
                registry_items = existing
        except (OSError, json.JSONDecodeError):
            registry_items = []
        existing_paths = {
            os.path.normcase(os.path.abspath(candidate))
            for item in registry_items
            for candidate in (item.get("path"), item.get("locked_path"))
            if isinstance(candidate, str) and candidate
        }
        for entry in encrypted_files:
            if not isinstance(entry, dict):
                skipped.append({"index": len(skipped), "reason": "invalid encrypted file"})
                continue
            path = entry.get("path")
            locked_path = entry.get("locked_path")
            chosen = None
            for candidate in (path, locked_path):
                if not isinstance(candidate, str) or not candidate:
                    continue
                try:
                    normalized = validate_file_path(candidate, must_exist=True)
                except ValidationError:
                    continue
                if os.path.normcase(normalized) not in existing_paths:
                    chosen = normalized
                    break
            if chosen is None:
                skipped.append({"index": len(skipped), "reason": "invalid encrypted file"})
                continue
            existing_paths.add(os.path.normcase(chosen))
            registry_items.append({
                "id": secrets.token_hex(8),
                "path": chosen,
                "locked_path": locked_path if isinstance(locked_path, str) else "",
                "name": os.path.basename(chosen),
                "encrypted": bool(entry.get("encrypted", True)),
                "date_added": time.strftime("%Y-%m-%d"),
            })
        try:
            directory = os.path.dirname(registry_path)
            os.makedirs(directory, exist_ok=True)
            fd, temp_path = tempfile.mkstemp(prefix="encrypted_files.", suffix=".tmp", dir=directory)
            with os.fdopen(fd, "w", encoding="utf-8") as registry_file:
                json.dump(registry_items, registry_file, indent=2)
            os.replace(temp_path, registry_path)
        except OSError:
            pass
        return ok({"imported": imported, "skipped": len(skipped), "skip_reasons": skipped[:50]})
