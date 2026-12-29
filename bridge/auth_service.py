"""Authentication and master-password services."""

import time

import main as backend

from . import journal
from .mapping import STATUS_TO_LABEL
from .responses import err, ok
from .validators import require_string, ValidationError


class AuthService:
    def __init__(self, context):
        self.ctx = context

    def get_boot_state(self):
        with self.ctx.db() as connection:
            failed_attempts, lockout_until = backend.get_security_state(connection)
            stored = backend.get_stored_password_record(connection)
        remaining = max(0, int(lockout_until - time.time())) if lockout_until > time.time() else 0
        return ok({
            "needs_setup": self.ctx.needs_setup,
            "db_signature_ok": self.ctx.db_signature_ok,
            "integrity_failed": self.ctx.integrity_failed,
            "locked_out_until": int(lockout_until) if lockout_until > time.time() else None,
            "lockout_remaining_seconds": remaining,
            "authenticated": bool(self.ctx.session.get("authenticated")),
            "app_version": self.ctx.app_version,
            "status_labels": STATUS_TO_LABEL,
            "interrupted_operation": self._interrupted_operation(),
        })

    def _interrupted_operation(self):
        record = journal.read(self.ctx.journal_path)
        if not record:
            return None
        return {
            "operation": record.get("operation"),
            "folder_id": record.get("folder_id"),
            "folder_name": record.get("folder_name"),
            "started_at": record.get("started_at"),
        }

    def setup_master_password(self, password, confirm):
        try:
            password = require_string(password, "password", max_length=1024)
            confirm = require_string(confirm, "confirm", max_length=1024)
        except ValidationError as exc:
            return err("INVALID_INPUT", str(exc))
        if not password:
            return err("INVALID_INPUT", "Password cannot be empty.")
        if len(password) < 4:
            return err("INVALID_INPUT", "Password must be at least 4 characters.")
        if password != confirm:
            return err("INVALID_INPUT", "Passwords do not match.")
        with self.ctx.write_lock:
            with self.ctx.db() as connection:
                password_hash, salt, algorithm, iterations = backend.hash_password(password)
                if not backend.save_password_hash(connection, password_hash, salt, algorithm, iterations):
                    return err("OPERATION_FAILED", "Could not save password.")
                backend.save_database_signature(connection)
                backend.write_log("PASSWORD CREATED (first-run setup)")
            self.ctx.needs_setup = False
        return ok({"needs_setup": False})

    def _verify_login_password(self, connection, password):
        failed_attempts, lockout_until = backend.get_security_state(connection)
        current_time = time.time()
        if current_time < lockout_until:
            return False, int(lockout_until - current_time), "locked"
        if lockout_until > 0:
            backend.update_security_state(connection, 0, 0)
            failed_attempts = 0
        stored = backend.get_stored_password_record(connection)
        if stored is None:
            return False, 0, "no_password"
        valid = backend.verify_password_record(
            password,
            stored["password_hash"],
            stored["password_salt"],
            stored["password_algorithm"],
            stored["password_iterations"],
        )
        if valid:
            if backend.password_record_needs_migration(
                stored["password_salt"], stored["password_algorithm"], stored["password_iterations"]
            ):
                new_hash, new_salt, new_algorithm, new_iterations = backend.hash_password(password)
                backend.save_password_hash(connection, new_hash, new_salt, new_algorithm, new_iterations)
            backend.update_security_state(connection, 0, 0)
            backend.write_log("LOGIN SUCCESS")
            return True, 0, "ok"
        failed_attempts += 1
        remaining = backend.MAX_LOGIN_ATTEMPTS - failed_attempts
        if remaining > 0:
            backend.update_security_state(connection, failed_attempts, 0)
            return False, 0, "invalid"
        new_lockout = time.time() + backend.LOCKOUT_SECONDS
        backend.update_security_state(connection, failed_attempts, new_lockout)
        backend.write_log("LOGIN LOCKOUT")
        return False, backend.LOCKOUT_SECONDS, "locked"

    def login(self, password):
        try:
            password = require_string(password, "password", max_length=1024, allow_empty=True)
        except ValidationError as exc:
            return err("INVALID_INPUT", str(exc))
        with self.ctx.write_lock:
            with self.ctx.db() as connection:
                valid, lockout_seconds, reason = self._verify_login_password(connection, password)
            if valid:
                self.ctx.authenticate(password)
                return ok({"authenticated": True})
            if reason == "locked":
                return err("LOCKED_OUT", f"Too many failed attempts. Try again in {lockout_seconds} seconds.")
            if reason == "no_password":
                return err("INVALID_INPUT", "No master password is set.")
            attempts = backend.MAX_LOGIN_ATTEMPTS
            with self.ctx.db() as connection:
                failed, _ = backend.get_security_state(connection)
                attempts = max(0, backend.MAX_LOGIN_ATTEMPTS - failed)
            return err("WRONG_PASSWORD", f"Incorrect password. Attempts remaining: {attempts}")

    def lock_vault(self, password):
        if not self.ctx.session.get("authenticated"):
            return err("NOT_AUTHENTICATED", "Authentication is required.")
        try:
            password = require_string(password, "password", max_length=1024, allow_empty=True)
        except ValidationError as exc:
            return err("INVALID_INPUT", str(exc))
        with self.ctx.write_lock:
            with self.ctx.db() as connection:
                stored = backend.get_stored_password_record(connection)
                valid = stored is not None and backend.verify_password_record(
                    password,
                    stored["password_hash"],
                    stored["password_salt"],
                    stored["password_algorithm"],
                    stored["password_iterations"],
                )
                if not valid:
                    return err("WRONG_PASSWORD", "Incorrect master password.")
                backend.write_log("VAULT LOCKED")
            self.ctx.clear_session()
            self.ctx.emit("vault:locked", {})
        return ok({"locked": True})

    def change_master_password(self, current_password, new_password, confirm_password):
        if not self.ctx.session.get("authenticated"):
            return err("NOT_AUTHENTICATED", "Authentication is required.")
        try:
            current_password = require_string(current_password, "current password", max_length=1024, allow_empty=True)
            new_password = require_string(new_password, "new password", max_length=1024)
            confirm_password = require_string(confirm_password, "confirm password", max_length=1024)
        except ValidationError as exc:
            return err("INVALID_INPUT", str(exc))
        if len(new_password) < 4:
            return err("INVALID_INPUT", "New password must be at least 4 characters.")
        if new_password != confirm_password:
            return err("INVALID_INPUT", "New passwords do not match.")
        with self.ctx.write_lock:
            with self.ctx.db() as connection:
                stored = backend.get_stored_password_record(connection)
                valid = stored is not None and backend.verify_password_record(
                    current_password,
                    stored["password_hash"],
                    stored["password_salt"],
                    stored["password_algorithm"],
                    stored["password_iterations"],
                )
                if not valid:
                    return err("WRONG_PASSWORD", "Incorrect current password.")
                password_hash, salt, algorithm, iterations = backend.hash_password(new_password)
                if not backend.save_password_hash(connection, password_hash, salt, algorithm, iterations):
                    return err("OPERATION_FAILED", "Password could not be changed.")
                backend.write_log("PASSWORD CHANGED")
            self.ctx.session["master_password"] = new_password
        return ok({"changed": True})

    def _verify_recovery_password(self, connection, password):
        failed_attempts, lockout_until = backend.get_security_state(connection)
        if lockout_until > time.time():
            return False, int(lockout_until - time.time()), "locked"
        stored = backend.get_stored_password_record(connection)
        if stored is None:
            return False, 0, "no_password"
        valid = backend.verify_password_record(
            password,
            stored["password_hash"],
            stored["password_salt"],
            stored["password_algorithm"],
            stored["password_iterations"],
        )
        if valid:
            backend.update_security_state(connection, 0, 0)
            return True, 0, "ok"
        failed_attempts += 1
        remaining = backend.MAX_LOGIN_ATTEMPTS - failed_attempts
        if remaining > 0:
            backend.update_security_state(connection, failed_attempts, 0)
            return False, 0, "invalid"
        backend.update_security_state(connection, failed_attempts, time.time() + backend.LOCKOUT_SECONDS)
        return False, backend.LOCKOUT_SECONDS, "locked"

    def rebuild_database_signature(self, password, confirmation):
        if confirmation is not True:
            return err("INVALID_INPUT", "Signature rebuild must be explicitly confirmed.")
        try:
            password = require_string(password, "password", max_length=1024, allow_empty=True)
        except ValidationError as exc:
            return err("INVALID_INPUT", str(exc))
        with self.ctx.write_lock:
            with self.ctx.db() as connection:
                valid, lockout_seconds, reason = self._verify_recovery_password(connection, password)
                if not valid:
                    if reason == "locked":
                        return err("LOCKED_OUT", f"Too many failed attempts. Try again in {lockout_seconds} seconds.")
                    return err("WRONG_PASSWORD", "Incorrect master password.")
                backend.save_database_signature(connection)
                backend.write_log("DATABASE RECOVERY MODE USED")
            self.ctx.db_signature_ok = True
            self.ctx.integrity_failed = False
        return ok({"rebuilt": True})
