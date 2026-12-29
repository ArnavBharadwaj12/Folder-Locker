"""Folder listing and management services."""

import os

import main as backend

from . import journal
from .mapping import folder_to_dict
from .responses import err, ok
from .validators import require_int, require_string, validate_folder_path, ValidationError


class FolderService:
    def __init__(self, context):
        self.ctx = context

    def list_folders(self):
        with self.ctx.db() as connection:
            folders = backend.get_registered_folders(connection)
        return ok({"folders": [folder_to_dict(folder) for folder in folders]})

    def get_dashboard_stats(self):
        with self.ctx.db() as connection:
            folders = backend.get_registered_folders(connection)
        encrypted_count = 0
        registry_path = os.path.join(backend.APP_DATA_DIR, "encrypted_files.json")
        try:
            import json
            with open(registry_path, "r", encoding="utf-8") as registry_file:
                items = json.load(registry_file)
            encrypted_count = sum(1 for item in items if isinstance(item, dict) and item.get("encrypted"))
        except (OSError, ValueError):
            pass
        return ok({
            "total": len(folders),
            "locked": sum(1 for folder in folders if len(folder) > 4 and folder[4] == backend.STATUS_LOCKED),
            "hidden": sum(1 for folder in folders if len(folder) > 4 and folder[4] == backend.STATUS_HIDDEN),
            "registered": sum(1 for folder in folders if len(folder) > 4 and folder[4] == backend.STATUS_REGISTERED),
            "encrypted_files": encrypted_count,
        })

    def get_app_info(self):
        return ok({
            "name": "Folder Locker",
            "version": self.ctx.app_version,
            "author": "Arnav",
            "description": "Secure Folder Protection Utility",
            "copyright": "© 2026",
            "features": [
                "Folder registration and management",
                "Hide/Unhide folders",
                "Lock/Unlock with encryption",
                "Activity logging",
                "Database backup and restore",
            ],
        })

    def pick_folder(self):
        window = self.ctx.window
        if window is None:
            return err("OPERATION_FAILED", "Native dialogs require the desktop window.")
        try:
            import webview
            selected = window.create_file_dialog(webview.FileDialog.FOLDER)
        except Exception:
            return err("OPERATION_FAILED", "Could not open the folder picker.")
        if not selected:
            return ok({"cancelled": True})
        return ok({"path": selected[0] if isinstance(selected, (list, tuple)) else str(selected)})

    def add_folder(self, path, nickname=None, mode="REGISTERED", master_password=None, folder_password=None):
        try:
            path = validate_folder_path(path, must_exist=True)
            mode = str(mode or "REGISTERED").upper()
            if mode not in ("REGISTERED", "HIDDEN", "LOCKED"):
                raise ValidationError("mode is not supported")
            nickname = require_string(nickname, "nickname", max_length=255, allow_empty=True) if nickname is not None else ""
        except ValidationError as exc:
            return err("INVALID_INPUT", str(exc))

        if mode == "LOCKED":
            password_error = self._verify_action_password(master_password)
            if password_error is not None:
                return password_error
            try:
                folder_password = require_string(folder_password, "folder PIN", max_length=1024)
            except ValidationError as exc:
                return err("INVALID_INPUT", str(exc))
            if not folder_password.strip():
                return err("INVALID_INPUT", "Folder PIN cannot be empty.")
            folder_password = folder_password.strip()

        folder_name = os.path.basename(os.path.normpath(path))
        nickname = nickname.strip() or folder_name
        initial_status = backend.STATUS_HIDDEN if mode == "HIDDEN" else backend.STATUS_REGISTERED
        with self.ctx.write_lock:
            with self.ctx.db() as connection:
                try:
                    cursor = connection.cursor()
                    cursor.execute(
                        """
                        INSERT INTO folders (nickname, folder_name, folder_path, status, date_added)
                        VALUES (?, ?, ?, ?, date('now', 'localtime'))
                        """,
                        (nickname, folder_name, path, initial_status),
                    )
                    folder_id = cursor.lastrowid
                    connection.commit()
                except backend.sqlite3.IntegrityError:
                    return err("ALREADY_EXISTS", "This folder is already registered.")
                except backend.sqlite3.Error:
                    return err("OPERATION_FAILED", "Error adding folder.")
                if mode == "HIDDEN":
                    if backend.apply_hidden_attribute(path, True):
                        backend.update_folder_status(connection, folder_id, backend.STATUS_HIDDEN)
                        backend.write_log(f"HIDE FOLDER | {nickname}")
                    else:
                        backend.update_folder_status(connection, folder_id, backend.STATUS_REGISTERED)
                        return err("OPERATION_FAILED", "Folder was registered, but Windows could not hide it.")
                folder = backend.get_folder_by_id(connection, folder_id)

        result = {"folder": folder_to_dict(folder), "mode": mode}
        if mode == "LOCKED":
            backend.write_log(f"REGISTER FOLDER FOR LOCK | {nickname}")
            lock_result = self.lock_folder(folder_id, master_password, folder_password)
            if lock_result.get("ok") and lock_result.get("data", {}).get("job_id"):
                result["job_id"] = lock_result["data"]["job_id"]
                result["lock_started"] = True
            else:
                result["registered"] = True
                result["lock_error"] = lock_result.get("error", {}).get("message", "Folder lock could not be started.")
        return ok(result)

    def _get_folder(self, folder_id):
        folder_id = require_int(folder_id, "folder id")
        with self.ctx.db() as connection:
            folder = backend.get_folder_by_id(connection, folder_id)
        if folder is None:
            return None, err("NOT_FOUND", "Folder ID does not exist.")
        return folder, None

    def _verify_action_password(self, password):
        """Verify a master password for a folder action.

        Returns None on success or an error envelope on failure. The check is
        lockout-aware (a locked-out security state rejects every action) but,
        like the legacy folder handlers, it does not consume login attempts.
        """
        try:
            password = require_string(password, "password", max_length=1024, allow_empty=True)
        except ValidationError:
            return err("WRONG_PASSWORD", "Incorrect password.")
        with self.ctx.db() as connection:
            failed_attempts, lockout_until = backend.get_security_state(connection)
            import time
            if lockout_until > time.time():
                remaining = int(lockout_until - time.time())
                return err("LOCKED_OUT", f"Too many failed attempts. Try again in {remaining} seconds.")
            stored = backend.get_stored_password_record(connection)
            if stored is None:
                return err("WRONG_PASSWORD", "Incorrect password.")
            valid = backend.verify_password_record(
                password,
                stored["password_hash"],
                stored["password_salt"],
                stored["password_algorithm"],
                stored["password_iterations"],
            )
        if not valid:
            return err("WRONG_PASSWORD", "Incorrect password.")
        return None

    def _folder_lock_preflight(self, folder_id, master_password, folder_password, required_status, operation):
        folder, failure = self._get_folder(folder_id)
        if failure:
            return None, failure
        _fid, nickname, folder_name, path, status, _date = folder
        if status == backend.STATUS_LOCKED and operation == "lock":
            return None, err("OPERATION_FAILED", "Folder is already locked.")
        if status == backend.STATUS_HIDDEN and operation == "lock":
            return None, err("OPERATION_FAILED", "Hidden folders cannot be locked directly. Unhide the folder first.")
        if status != required_status:
            return None, err("OPERATION_FAILED", "Folder is not locked." if operation == "unlock" else "Folder cannot be locked from its current state.")
        password_error = self._verify_action_password(master_password)
        if password_error is not None:
            return None, password_error
        try:
            folder_password = require_string(folder_password, "folder PIN", max_length=1024)
        except ValidationError as exc:
            return None, err("INVALID_INPUT", str(exc))
        if not folder_password.strip():
            return None, err("INVALID_INPUT", "Folder PIN cannot be empty.")
        folder_password = folder_password.strip()
        if not os.path.exists(path):
            return None, err("NOT_FOUND", "Folder no longer exists on disk.")
        try:
            path = validate_folder_path(path, must_exist=True)
        except ValidationError as exc:
            return None, err("INVALID_INPUT", str(exc))
        return (folder, path, nickname, folder_name, folder_password), None

    def lock_folder(self, folder_id, master_password=None, folder_password=None):
        prepared, failure = self._folder_lock_preflight(
            folder_id, master_password, folder_password, backend.STATUS_REGISTERED, "lock"
        )
        if failure:
            return failure
        folder, path, nickname, folder_name, folder_password = prepared
        try:
            files = list(backend.iter_files(path))
        except OSError:
            return err("OPERATION_FAILED", "Could not enumerate folder files.")
        total = len(files)

        def job(progress=None):
            journal.write(self.ctx.journal_path, "lock_folder", folder[0], folder_name)
            try:
                with self.ctx.db() as connection:
                    if not backend.save_folder_integrity_hashes(connection, folder[0], path):
                        journal.clear(self.ctx.journal_path)
                        backend.write_log(f"LOCK FOLDER FAILED | {nickname}")
                        return {"success": False, "message": "Could not save integrity hashes."}
                failures = []
                done = 0
                if progress:
                    progress(started=True, total=total, done=0, current="")
                for file_path in files:
                    try:
                        encrypted = backend.encrypt_file(file_path, folder_password)
                    except Exception:
                        encrypted = False
                    done += 1
                    relative = os.path.relpath(file_path, path)
                    if not encrypted:
                        failures.append({"path": relative, "error": "Encryption failed."})
                    if progress:
                        progress(done=done, total=total, current=relative)
                if failures:
                    journal.clear(self.ctx.journal_path)
                    backend.write_log(f"LOCK FOLDER FAILED | {nickname}")
                    return {"success": False, "failures": failures, "message": "Folder lock failed. Database status was not changed."}
                backend.apply_hidden_attribute(path, True)
                with self.ctx.db() as connection:
                    if not backend.update_folder_status(connection, folder[0], backend.STATUS_LOCKED):
                        journal.clear(self.ctx.journal_path)
                        backend.write_log(f"LOCK FOLDER FAILED | {nickname}")
                        return {"success": False, "message": "Database error while locking folder."}
                    backend.write_log(f"LOCK FOLDER | {nickname}")
                    updated = backend.get_folder_by_id(connection, folder[0])
                journal.clear(self.ctx.journal_path)
                return {"success": True, "folder": folder_to_dict(updated)}
            except Exception:
                # Leave the journal in place so a restart can offer a safe re-run.
                raise

        runner = getattr(self.ctx, "jobs", None)
        if runner is None:
            return err("OPERATION_FAILED", "Job runner is not available.")
        if runner.has_running():
            return err("BUSY", "Another operation is already running.")
        submitted = runner.submit("lock_folder", job, progress=True)
        if submitted.get("busy"):
            return err("BUSY", "Another operation is already running.")
        return ok({"job_id": submitted["job_id"], "total": total})

    def unlock_folder(self, folder_id, master_password=None, folder_password=None):
        prepared, failure = self._folder_lock_preflight(
            folder_id, master_password, folder_password, backend.STATUS_LOCKED, "unlock"
        )
        if failure:
            return failure
        folder, path, nickname, folder_name, folder_password = prepared
        try:
            files = list(backend.iter_files(path, skip_locked=False, locked_only=True))
        except OSError:
            return err("OPERATION_FAILED", "Could not enumerate folder files.")
        total = len(files)

        def job(progress=None):
            journal.write(self.ctx.journal_path, "unlock_folder", folder[0], folder_name)
            try:
                if not backend.apply_hidden_attribute(path, False):
                    journal.clear(self.ctx.journal_path)
                    backend.write_log(f"UNLOCK FOLDER FAILED | {nickname}")
                    return {"success": False, "message": "Folder could not be unhidden."}
                failures = []
                done = 0
                if progress:
                    progress(started=True, total=total, done=0, current="")
                for file_path in files:
                    try:
                        decrypted = backend.decrypt_file(file_path, folder_password)
                    except Exception:
                        decrypted = False
                    done += 1
                    relative = os.path.relpath(file_path, path)
                    if not decrypted:
                        failures.append({"path": relative, "error": "Decryption failed."})
                    if progress:
                        progress(done=done, total=total, current=relative)
                if failures:
                    backend.apply_hidden_attribute(path, True)
                    journal.clear(self.ctx.journal_path)
                    backend.write_log(f"UNLOCK FOLDER FAILED | {nickname}")
                    return {"success": False, "failures": failures, "message": "Folder unlock failed. Check the folder PIN."}
                warnings = self._integrity_warnings(folder[0], path)
                with self.ctx.db() as connection:
                    if not backend.update_folder_status(connection, folder[0], backend.STATUS_REGISTERED):
                        backend.apply_hidden_attribute(path, True)
                        journal.clear(self.ctx.journal_path)
                        backend.write_log(f"UNLOCK FOLDER FAILED | {nickname}")
                        return {"success": False, "message": "Database error while unlocking folder."}
                    backend.write_log(f"UNLOCK FOLDER | {nickname}")
                    updated = backend.get_folder_by_id(connection, folder[0])
                journal.clear(self.ctx.journal_path)
                return {
                    "success": True,
                    "folder": folder_to_dict(updated),
                    "integrity_ok": not warnings,
                    "warnings": warnings,
                }
            except Exception:
                raise

        runner = getattr(self.ctx, "jobs", None)
        if runner is None:
            return err("OPERATION_FAILED", "Job runner is not available.")
        if runner.has_running():
            return err("BUSY", "Another operation is already running.")
        submitted = runner.submit("unlock_folder", job, progress=True)
        if submitted.get("busy"):
            return err("BUSY", "Another operation is already running.")
        return ok({"job_id": submitted["job_id"], "total": total})

    def _integrity_warnings(self, folder_id, folder_path):
        warnings = []
        with self.ctx.db() as connection:
            saved_hashes = backend.get_saved_file_hashes(connection, folder_id)
        seen = set()
        try:
            files = list(backend.iter_files(folder_path))
        except OSError:
            files = []
        for file_path in files:
            record_path = backend.get_hash_record_path(folder_path, file_path)
            saved = saved_hashes.get(record_path)
            if saved is None:
                warnings.append({"type": "untracked", "path": record_path})
                continue
            seen.add(record_path)
            current = backend.calculate_file_sha256(file_path)
            if current != saved:
                warnings.append({"type": "mismatch", "path": record_path})
        for saved_path in saved_hashes:
            if saved_path not in seen:
                warnings.append({"type": "missing", "path": saved_path})
        return warnings

    def hide_folder(self, folder_id):
        folder, failure = self._get_folder(folder_id)
        if failure:
            return failure
        _fid, nickname, _name, path, status, _date = folder
        if status == backend.STATUS_LOCKED:
            return err("OPERATION_FAILED", "Folder is locked and cannot be hidden.")
        if status == backend.STATUS_HIDDEN:
            return err("OPERATION_FAILED", "Folder is already hidden.")
        if not os.path.exists(path):
            return err("NOT_FOUND", "Folder no longer exists on disk.")
        with self.ctx.write_lock:
            if not backend.apply_hidden_attribute(path, True):
                return err("OPERATION_FAILED", "Could not hide folder.")
            with self.ctx.db() as connection:
                if not backend.update_folder_status(connection, folder[0], backend.STATUS_HIDDEN):
                    return err("OPERATION_FAILED", "Database error while hiding folder.")
                backend.write_log(f"HIDE FOLDER | {nickname}")
                folder = backend.get_folder_by_id(connection, folder[0])
        return ok({"folder": folder_to_dict(folder)})

    def unhide_folder(self, password, folder_id):
        folder, failure = self._get_folder(folder_id)
        if failure:
            return failure
        _fid, nickname, _name, path, status, _date = folder
        if status != backend.STATUS_HIDDEN:
            return err("OPERATION_FAILED", "Folder is not hidden.")
        password_error = self._verify_action_password(password)
        if password_error is not None:
            return password_error
        if not os.path.exists(path):
            return err("NOT_FOUND", "Folder no longer exists on disk.")
        with self.ctx.write_lock:
            if not backend.apply_hidden_attribute(path, False):
                return err("OPERATION_FAILED", "Could not unhide folder.")
            with self.ctx.db() as connection:
                if not backend.update_folder_status(connection, folder[0], backend.STATUS_REGISTERED):
                    return err("OPERATION_FAILED", "Database error while unhiding folder.")
                backend.write_log(f"UNHIDE FOLDER | {nickname}")
                folder = backend.get_folder_by_id(connection, folder[0])
        return ok({"folder": folder_to_dict(folder)})

    def restore_all_hidden(self, password):
        password_error = self._verify_action_password(password)
        if password_error is not None:
            return password_error
        restored = failed = 0
        skipped_locked = []
        with self.ctx.write_lock:
            with self.ctx.db() as connection:
                hidden = backend.get_hidden_folders(connection)
                locked = backend.get_locked_folders(connection)
                skipped_locked = [folder[2] or folder[1] for folder in locked]
                for folder in hidden:
                    folder_id, nickname, _name, path, _status, _date = folder
                    if not os.path.exists(path):
                        failed += 1
                        continue
                    if backend.apply_hidden_attribute(path, False) and backend.update_folder_status(connection, folder_id, backend.STATUS_REGISTERED):
                        backend.write_log(f"UNHIDE FOLDER | {nickname}")
                        restored += 1
                    else:
                        failed += 1
        return ok({"restored": restored, "failed": failed, "skipped_locked": len(skipped_locked), "skipped_locked_folders": skipped_locked})

    def remove_folder(self, folder_id):
        folder, failure = self._get_folder(folder_id)
        if failure:
            return failure
        with self.ctx.write_lock:
            with self.ctx.db() as connection:
                connection.execute("DELETE FROM folders WHERE id = ?", (folder[0],))
                connection.commit()
        return ok({"removed": True, "id": int(folder[0])})

    def open_folder(self, folder_id):
        folder, failure = self._get_folder(folder_id)
        if failure:
            return failure
        _fid, _nick, _name, path, status, _date = folder
        if status == backend.STATUS_HIDDEN:
            return err("OPERATION_FAILED", "Folder is hidden. Unhide it first.")
        if status == backend.STATUS_LOCKED:
            return err("OPERATION_FAILED", "Folder is locked. Unlock it first.")
        if not os.path.isdir(path):
            return err("NOT_FOUND", "Folder no longer exists on disk.")
        try:
            os.startfile(path)
        except OSError:
            return err("OPERATION_FAILED", "Could not open folder.")
        return ok({"opened": True})
