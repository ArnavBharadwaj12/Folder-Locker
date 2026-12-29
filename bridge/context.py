"""Shared application context for the web bridge."""

import os
import sqlite3
import threading
from contextlib import contextmanager

import main as backend


class AppContext:
    """Owns backend paths, database access, session state, and job emission."""

    def __init__(self, window=None):
        self.window = window
        self.write_lock = threading.RLock()
        self._db_lock = threading.RLock()
        self.session = {
            "authenticated": False,
            "master_password": None,
        }
        self.needs_setup = False
        self.db_signature_ok = True
        self.integrity_failed = False
        self.app_version = "9.1.0"
        self.bridge_log_path = os.path.join(backend.APP_DATA_DIR, "bridge.log")
        self.journal_path = os.path.join(backend.APP_DATA_DIR, "operation_journal.json")
        self.maintenance = False
        self.maintenance_reason = None
        self._prepare_backend()

    def _prepare_backend(self):
        backend.ensure_project_files()
        database_existed = os.path.exists(backend.DATABASE_FILE)
        signature_existed = os.path.exists(backend.DATABASE_SIGNATURE_FILE)

        with self.db() as connection:
            backend.create_tables(connection)
            if database_existed and signature_existed:
                self.db_signature_ok = bool(backend.verify_database_signature(connection))
                self.integrity_failed = not self.db_signature_ok
            backend.ensure_database_signature_file(connection)
            stored = backend.get_stored_password_record(connection)
            self.needs_setup = stored is None

    @contextmanager
    def db(self):
        """Yield a fresh SQLite connection for the current thread."""
        connection = backend.connect_to_database()
        try:
            yield connection
        finally:
            try:
                connection.close()
            except sqlite3.Error:
                pass

    def emit(self, name, payload=None):
        """Emit a UI event when a native window is attached."""
        if self.window is None:
            return
        try:
            import json
            script = "window.FL && window.FL.emit(" + json.dumps(name) + "," + json.dumps(payload or {}) + ")"
            self.window.evaluate_js(script)
        except Exception:
            pass

    def authenticate(self, password):
        self.session["authenticated"] = True
        self.session["master_password"] = password

    def clear_session(self):
        self.session["authenticated"] = False
        self.session["master_password"] = None
