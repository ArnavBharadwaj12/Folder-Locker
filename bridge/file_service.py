"""Encrypted-file registry and single-file encryption services."""

import json
import os
import secrets
import tempfile
import time

import main as backend

from .responses import err, ok
from .validators import require_string, validate_file_path, ValidationError


class EncryptedFileRegistry:
    def __init__(self):
        self.file_path = os.path.join(backend.APP_DATA_DIR, "encrypted_files.json")
        self.items = self._load()

    def _load(self):
        try:
            with open(self.file_path, "r", encoding="utf-8") as registry_file:
                data = json.load(registry_file)
            if isinstance(data, list):
                return [item for item in data if isinstance(item, dict) and item.get("id")]
        except (OSError, json.JSONDecodeError):
            pass
        return []

    def _save(self):
        directory = os.path.dirname(self.file_path)
        os.makedirs(directory, exist_ok=True)
        fd, temp_path = tempfile.mkstemp(prefix="encrypted_files.", suffix=".tmp", dir=directory)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as registry_file:
                json.dump(self.items, registry_file, indent=2)
            os.replace(temp_path, self.file_path)
        except Exception:
            try:
                os.remove(temp_path)
            except OSError:
                pass
            raise

    def find_by_path(self, path):
        if not path:
            return None
        normalized = os.path.normcase(os.path.abspath(path))
        for item in self.items:
            candidates = {item.get("path", ""), item.get("locked_path", "")}
            if any(os.path.normcase(os.path.abspath(candidate)) == normalized for candidate in candidates if candidate):
                return item
        return None

    def add_file(self, path, locked_path=None, encrypted=True):
        existing = self.find_by_path(path) or (self.find_by_path(locked_path) if locked_path else None)
        if existing:
            existing["path"] = path
            existing["name"] = os.path.basename(path)
            existing["encrypted"] = encrypted
            existing["locked_path"] = locked_path or existing.get("locked_path", "")
            self._save()
            return existing
        item = {
            "id": secrets.token_hex(8),
            "path": path,
            "locked_path": locked_path or "",
            "name": os.path.basename(path),
            "encrypted": encrypted,
            "date_added": time.strftime("%Y-%m-%d"),
        }
        self.items.append(item)
        self._save()
        return item

    def update_file(self, item_id, **changes):
        for item in self.items:
            if item.get("id") == item_id:
                item.update(changes)
                self._save()
                return item
        return None

    def remove_file(self, item_id):
        self.items = [item for item in self.items if item.get("id") != item_id]
        self._save()

    def encrypted_count(self):
        return sum(1 for item in self.items if item.get("encrypted"))


class FileService:
    def __init__(self, context):
        self.ctx = context
        self.registry = EncryptedFileRegistry()

    def pick_file(self):
        window = self.ctx.window
        if window is None:
            return err("OPERATION_FAILED", "Native dialogs require the desktop window.")
        try:
            import webview
            selected = window.create_file_dialog(webview.FileDialog.OPEN)
        except Exception:
            return err("OPERATION_FAILED", "Could not open the file picker.")
        if not selected:
            return ok({"cancelled": True})
        return ok({"path": selected[0] if isinstance(selected, (list, tuple)) else str(selected)})

    def list_encrypted_files(self):
        return ok({"files": list(self.registry.items)})

    def _password(self):
        password = self.ctx.session.get("master_password")
        return password if password else None

    def encrypt_file(self, path):
        try:
            path = validate_file_path(path, must_exist=True)
        except ValidationError as exc:
            return err("INVALID_INPUT", str(exc))
        if path.endswith(".locked"):
            return err("INVALID_INPUT", "This file is already encrypted.")
        locked_path = path + ".locked"
        if os.path.exists(locked_path):
            return err("ALREADY_EXISTS", "A locked version of this file already exists.")
        password = self._password()
        if not password:
            return err("NOT_AUTHENTICATED", "Authentication is required.")

        def job():
            if not backend.encrypt_file(path, password):
                raise RuntimeError("File encryption failed.")
            item = self.registry.add_file(path, locked_path, encrypted=True)
            return {"file": item}
        return self._submit("encrypt_file", job)

    def decrypt_file(self, item_id):
        item_id = require_string(item_id, "file id", max_length=128)
        item = next((entry for entry in self.registry.items if entry.get("id") == item_id), None)
        if item is None:
            return err("NOT_FOUND", "Encrypted file entry not found.")
        locked_path = item.get("locked_path") or (item.get("path", "") + ".locked")
        original_path = item.get("path", "")
        if not os.path.exists(locked_path):
            return err("NOT_FOUND", "The encrypted file no longer exists.")
        if os.path.exists(original_path):
            return err("ALREADY_EXISTS", "Cannot decrypt because the original file already exists.")
        password = self._password()
        if not password:
            return err("NOT_AUTHENTICATED", "Authentication is required.")

        def job():
            if not backend.decrypt_file(locked_path, password):
                raise RuntimeError("File decryption failed.")
            updated = self.registry.update_file(item_id, encrypted=False)
            return {"file": updated}
        return self._submit("decrypt_file", job)

    def remove_registry_entry(self, item_id):
        item_id = require_string(item_id, "file id", max_length=128)
        before = len(self.registry.items)
        self.registry.remove_file(item_id)
        if len(self.registry.items) == before:
            return err("NOT_FOUND", "Encrypted file entry not found.")
        return ok({"removed": True})

    def _submit(self, name, func):
        runner = getattr(self.ctx, "jobs", None)
        if runner is None:
            try:
                return ok({"result": func()})
            except Exception:
                return err("OPERATION_FAILED", "File operation failed.")
        submitted = runner.submit(name, func)
        if submitted.get("busy"):
            return err("BUSY", "Another operation is already running.")
        return ok({"job_id": submitted["job_id"], "job": runner.get(submitted["job_id"])})
