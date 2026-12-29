"""SQLite database backup, restore, and integrity-recovery services."""

import os
import time

import main as backend

from . import journal
from .responses import err, ok
from .validators import require_string, ValidationError


class BackupService:
    def __init__(self, context):
        self.ctx = context

    def create_database_backup(self):
        with self.ctx.write_lock:
            try:
                with self.ctx.db() as connection:
                    backend.save_database_signature(connection)
                    backup_path = backend.backup_database_files(connection, prefix="locker", write_activity=True)
            except Exception:
                return err("OPERATION_FAILED", "Database backup failed.")
        if not backup_path:
            return err("OPERATION_FAILED", "Database backup failed.")
        return ok({"path": backup_path, "name": os.path.basename(backup_path)})

    def list_database_backups(self):
        try:
            backups = backend.get_database_backups()
        except Exception:
            backups = []
        items = []
        for path in backups:
            items.append({
                "name": os.path.basename(path),
                "path": path,
                "modified": os.path.getmtime(path) if os.path.exists(path) else 0,
            })
        return ok({"backups": [item["name"] for item in items], "items": items})

    def pick_database_backup(self):
        window = self.ctx.window
        if window is None:
            return err("OPERATION_FAILED", "Native dialogs require the desktop window.")
        try:
            import webview
            selected = window.create_file_dialog(
                webview.FileDialog.OPEN,
                directory=backend.BACKUPS_DIR,
                file_types=("SQLite Database (*.db)",),
            )
        except Exception:
            return err("OPERATION_FAILED", "Could not open the backup picker.")
        if not selected:
            return ok({"cancelled": True})
        return ok({"path": selected[0] if isinstance(selected, (list, tuple)) else str(selected)})

    def _verify_password(self, password):
        try:
            password = require_string(password, "master password", max_length=1024, allow_empty=True)
        except ValidationError:
            return False, err("WRONG_PASSWORD", "Incorrect master password.")
        with self.ctx.db() as connection:
            failed_attempts, lockout_until = backend.get_security_state(connection)
            if lockout_until > time.time():
                remaining = int(lockout_until - time.time())
                return False, err("LOCKED_OUT", f"Too many failed attempts. Try again in {remaining} seconds.")
            stored = backend.get_stored_password_record(connection)
            if stored is None:
                return False, err("WRONG_PASSWORD", "Incorrect master password.")
            valid = backend.verify_password_record(
                password,
                stored["password_hash"],
                stored["password_salt"],
                stored["password_algorithm"],
                stored["password_iterations"],
            )
            if not valid:
                failed_attempts += 1
                remaining = backend.MAX_LOGIN_ATTEMPTS - failed_attempts
                if remaining > 0:
                    backend.update_security_state(connection, failed_attempts, 0)
                    return False, err("WRONG_PASSWORD", f"Incorrect master password. Attempts remaining: {max(0, remaining)}")
                backend.update_security_state(connection, failed_attempts, time.time() + backend.LOCKOUT_SECONDS)
                return False, err("LOCKED_OUT", f"Too many failed attempts. Try again in {backend.LOCKOUT_SECONDS} seconds.")
            backend.update_security_state(connection, 0, 0)
        return True, None

    def _validate_backup_path(self, backup_path):
        try:
            backup_path = require_string(backup_path, "backup path", max_length=1024)
        except ValidationError as exc:
            return None, err("INVALID_INPUT", str(exc))
        path = os.path.abspath(backup_path)
        if not os.path.isfile(path) or not path.lower().endswith(".db"):
            return None, err("INVALID_INPUT", "Select a valid database backup file.")
        backups_dir = os.path.normcase(os.path.abspath(backend.BACKUPS_DIR))
        candidate = os.path.normcase(os.path.abspath(path))
        try:
            inside = os.path.commonpath([candidate, backups_dir]) == backups_dir
        except ValueError:
            inside = False
        if not inside:
            return None, err("INVALID_INPUT", "Backup file is outside the backups folder.")
        if not backend.backup_database_is_readable(path):
            return None, err("INVALID_INPUT", "Selected backup is not a readable SQLite database.")
        signature_path = backend.get_matching_backup_signature_path(path)
        if os.path.exists(signature_path) and not backend.verify_backup_signature(path, signature_path):
            return None, err("DB_INTEGRITY_FAILED", "Backup signature verification failed.")
        return path, None

    def restore_database(self, password, backup_path=None, confirmed=False, recovery=False):
        if confirmed is not True:
            return err("INVALID_INPUT", "Database restore must be explicitly confirmed.")
        valid, failure = self._verify_password(password)
        if failure:
            return failure
        path, failure = self._validate_backup_path(backup_path)
        if failure:
            return failure
        safety_path = None
        try:
            with self.ctx.db() as connection:
                safety_path = backend.backup_database_files(connection, prefix="safety_locker", write_activity=False)
            if not safety_path:
                return err("OPERATION_FAILED", "Restore stopped because the safety backup failed.")
        except Exception:
            return err("OPERATION_FAILED", "Restore stopped because the safety backup failed.")

        journal.write(self.ctx.journal_path, "restore_database", extra={"backup": os.path.basename(path)})
        self.ctx.maintenance = True
        self.ctx.maintenance_reason = "database_restore"

        def job(progress=None):
            temporary_db = None
            replaced = False
            try:
                temporary_db = backend.prepare_restore_file(path, backend.DATABASE_FILE)
                backend.finish_restore_file(temporary_db, backend.DATABASE_FILE)
                replaced = True
                if not backend.save_database_signature():
                    raise RuntimeError("restored database signature could not be saved")
                if not backend.backup_database_is_readable(backend.DATABASE_FILE):
                    raise RuntimeError("restored database is not readable")
                with self.ctx.db() as connection:
                    backend.create_tables(connection)
                    signature_ok = bool(backend.verify_database_signature(connection))
                    stored = backend.get_stored_password_record(connection)
                if not signature_ok:
                    raise RuntimeError("restored database signature is invalid")
                backend.write_log("DATABASE RESTORED")
                self.ctx.db_signature_ok = True
                self.ctx.integrity_failed = False
                self.ctx.needs_setup = stored is None
                self.ctx.clear_session()
                self.ctx.emit("db:restored", {"safety_backup": os.path.basename(safety_path)})
                journal.clear(self.ctx.journal_path)
                return {
                    "success": True,
                    "safety_backup": os.path.basename(safety_path),
                    "requires_login": True,
                }
            except Exception:
                rollback_ok = False
                if replaced and safety_path:
                    try:
                        rollback_db = backend.prepare_restore_file(safety_path, backend.DATABASE_FILE)
                        backend.finish_restore_file(rollback_db, backend.DATABASE_FILE)
                        if not backend.save_database_signature():
                            raise RuntimeError("rollback signature could not be saved")
                        rollback_ok = backend.backup_database_is_readable(backend.DATABASE_FILE)
                        if rollback_ok:
                            with self.ctx.db() as connection:
                                backend.create_tables(connection)
                                self.ctx.db_signature_ok = bool(backend.verify_database_signature(connection))
                                self.ctx.integrity_failed = not self.ctx.db_signature_ok
                        self.ctx.clear_session()
                    except Exception:
                        rollback_ok = False
                if rollback_ok:
                    journal.clear(self.ctx.journal_path)
                    return {"success": False, "rolled_back": True, "message": "Database restore failed and was rolled back."}
                self.ctx.integrity_failed = True
                self.ctx.db_signature_ok = False
                return {"success": False, "rolled_back": False, "message": "Database restore failed and rollback could not be verified."}
            finally:
                if temporary_db:
                    try:
                        os.remove(temporary_db)
                    except OSError:
                        pass
                self.ctx.maintenance = False
                self.ctx.maintenance_reason = None

        runner = getattr(self.ctx, "jobs", None)
        if runner is None:
            self.ctx.maintenance = False
            self.ctx.maintenance_reason = None
            journal.clear(self.ctx.journal_path)
            return err("OPERATION_FAILED", "Job runner is not available.")
        if runner.has_running():
            self.ctx.maintenance = False
            self.ctx.maintenance_reason = None
            journal.clear(self.ctx.journal_path)
            return err("BUSY", "Another operation is already running.")
        submitted = runner.submit("restore_database", job)
        if submitted.get("busy"):
            self.ctx.maintenance = False
            self.ctx.maintenance_reason = None
            journal.clear(self.ctx.journal_path)
            return err("BUSY", "Another operation is already running.")
        return ok({"job_id": submitted["job_id"], "maintenance": True})
