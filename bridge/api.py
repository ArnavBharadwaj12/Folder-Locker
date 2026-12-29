"""Public PyWebView API facade."""

from .auth_service import AuthService
from .backup_service import BackupService
from .file_service import FileService
from .folder_service import FolderService
from .guards import guarded, requires_auth
from .jobs import JobRunner
from .journal import clear as clear_journal, read as read_journal
from .log_service import LogService
from .responses import err, ok
from .settings_service import SettingsService
from .vault_json_service import VaultJsonService
from . import window_chrome


class Api:
    """Intentionally small public surface exposed to JavaScript."""

    def __init__(self, context):
        self._ctx = context
        self._auth = AuthService(context)
        self._folders = FolderService(context)
        self._files = FileService(context)
        self._vault_json = VaultJsonService(context)
        self._backup = BackupService(context)
        self._logs = LogService(context)
        self._settings = SettingsService(context)
        self._jobs = JobRunner(context)
        context.jobs = self._jobs

    # Authentication and session
    @guarded
    def get_boot_state(self):
        return self._auth.get_boot_state()

    @guarded
    def setup_master_password(self, password, confirm):
        return self._auth.setup_master_password(password, confirm)

    @guarded
    def login(self, password):
        return self._auth.login(password)

    @guarded
    @requires_auth
    def lock_vault(self, password):
        return self._auth.lock_vault(password)

    @guarded
    @requires_auth
    def change_master_password(self, current_password, new_password, confirm_password):
        return self._auth.change_master_password(current_password, new_password, confirm_password)

    # Read-only dashboard and folders
    @guarded
    @requires_auth
    def list_folders(self):
        return self._folders.list_folders()

    @guarded
    @requires_auth
    def get_dashboard_stats(self):
        return self._folders.get_dashboard_stats()

    @guarded
    @requires_auth
    def get_app_info(self):
        return self._folders.get_app_info()

    # Folder management
    @guarded
    @requires_auth
    def pick_folder(self):
        return self._folders.pick_folder()

    @guarded
    @requires_auth
    def add_folder(self, path, nickname=None, mode="REGISTERED", master_password=None, folder_password=None):
        return self._folders.add_folder(path, nickname, mode, master_password, folder_password)

    @guarded
    @requires_auth
    def hide_folder(self, folder_id):
        return self._folders.hide_folder(folder_id)

    @guarded
    @requires_auth
    def unhide_folder(self, password, folder_id):
        return self._folders.unhide_folder(password, folder_id)

    @guarded
    @requires_auth
    def restore_all_hidden(self, password):
        return self._folders.restore_all_hidden(password)

    @guarded
    @requires_auth
    def remove_folder(self, folder_id):
        return self._folders.remove_folder(folder_id)

    @guarded
    @requires_auth
    def open_folder(self, folder_id):
        return self._folders.open_folder(folder_id)

    @guarded
    @requires_auth
    def lock_folder(self, folder_id, master_password=None, folder_password=None):
        return self._folders.lock_folder(folder_id, master_password, folder_password)

    @guarded
    @requires_auth
    def unlock_folder(self, folder_id, master_password=None, folder_password=None):
        return self._folders.unlock_folder(folder_id, master_password, folder_password)

    # Encrypted-file registry and single-file encryption
    @guarded
    @requires_auth
    def pick_file(self):
        return self._files.pick_file()

    @guarded
    @requires_auth
    def list_encrypted_files(self):
        return self._files.list_encrypted_files()

    @guarded
    @requires_auth
    def encrypt_file(self, path):
        return self._files.encrypt_file(path)

    @guarded
    @requires_auth
    def decrypt_file(self, item_id):
        return self._files.decrypt_file(item_id)

    @guarded
    @requires_auth
    def remove_registry_entry(self, item_id):
        return self._files.remove_registry_entry(item_id)

    # Vault JSON and database backup
    @guarded
    @requires_auth
    def export_vault_json(self):
        return self._vault_json.export_vault_json()

    @guarded
    @requires_auth
    def import_vault_json(self):
        return self._vault_json.import_vault_json()

    @guarded
    @requires_auth
    def create_database_backup(self):
        return self._backup.create_database_backup()

    @guarded
    @requires_auth
    def list_database_backups(self):
        return self._backup.list_database_backups()

    @guarded
    def pick_database_backup(self):
        return self._backup.pick_database_backup()

    @guarded
    @requires_auth
    def restore_database(self, password, backup_path=None, confirmed=False):
        return self._backup.restore_database(password, backup_path, confirmed)

    @guarded
    def restore_database_recovery(self, password, backup_path, confirmed=False):
        if not self._ctx.integrity_failed:
            return err("DB_INTEGRITY_FAILED", "Database recovery is only available after an integrity failure.")
        return self._backup.restore_database(password, backup_path, confirmed, recovery=True)

    @guarded
    def rebuild_database_signature(self, password, confirmation):
        if not self._ctx.integrity_failed:
            return err("DB_INTEGRITY_FAILED", "Signature rebuild is only available after an integrity failure.")
        return self._auth.rebuild_database_signature(password, confirmation)

    @guarded
    @requires_auth
    def resume_interrupted_operation(self, master_password=None, folder_password=None):
        record = read_journal(self._ctx.journal_path)
        if not record:
            return err("NOT_FOUND", "No interrupted operation was found.")
        operation = record.get("operation")
        folder_id = record.get("folder_id")
        if operation == "lock_folder":
            return self._folders.lock_folder(folder_id, master_password, folder_password)
        if operation == "unlock_folder":
            return self._folders.unlock_folder(folder_id, master_password, folder_password)
        return err("INVALID_INPUT", "This interrupted operation must be restarted manually.")

    @guarded
    @requires_auth
    def dismiss_interrupted_operation(self):
        clear_journal(self._ctx.journal_path)
        return ok({"dismissed": True})

    # Activity log, settings, jobs
    @guarded
    @requires_auth
    def get_activity_log(self, offset=0, limit=200):
        return self._logs.get_activity_log(offset, limit)

    @guarded
    @requires_auth
    def export_activity_log(self):
        return self._logs.export_activity_log()

    @guarded
    @requires_auth
    def get_settings(self):
        return self._settings.get_settings()

    @guarded
    @requires_auth
    def save_settings(self, partial):
        return self._settings.save_settings(partial)

    @guarded
    def get_job(self, job_id):
        job = self._jobs.get(job_id)
        return ok({"job": job}) if job else err("NOT_FOUND", "Job not found.")

    # Window/session utilities allowed without auth where noted
    def _hwnd(self):
        return window_chrome.hwnd_of(getattr(self._ctx, "window", None))

    @guarded
    def get_window_controls(self):
        hwnd = self._hwnd()
        return ok({
            "native_frame": False,
            "frameless": True,
            "maximized": window_chrome.is_maximized(hwnd) if hwnd else False,
            "minimized": window_chrome.is_minimized(hwnd) if hwnd else False,
        })

    @guarded
    def get_window_state(self):
        hwnd = self._hwnd()
        return ok({
            "maximized": window_chrome.is_maximized(hwnd) if hwnd else False,
            "minimized": window_chrome.is_minimized(hwnd) if hwnd else False,
        })

    @guarded
    def minimize_window(self):
        window = getattr(self._ctx, "window", None)
        if window is not None:
            try:
                window.minimize()
            except Exception:
                pass
        return ok({"minimized": True})

    @guarded
    def toggle_maximize_window(self):
        window = getattr(self._ctx, "window", None)
        hwnd = self._hwnd()
        if window is not None:
            try:
                if hwnd and window_chrome.is_maximized(hwnd):
                    window.restore()
                else:
                    window.maximize()
            except Exception:
                pass
        return self.get_window_state()

    @guarded
    def start_window_drag(self):
        hwnd = self._hwnd()
        if hwnd is None:
            return err("UNAVAILABLE", "Window handle is not available.")
        window_chrome.start_system_move(hwnd, window_chrome.HT_CODES["caption"])
        return ok({"dragging": True})

    @guarded
    def start_window_resize(self, edge):
        if not isinstance(edge, str) or edge not in window_chrome.RESIZE_EDGES:
            return err("INVALID_INPUT", "Unknown window edge.")
        hwnd = self._hwnd()
        if hwnd is None:
            return err("UNAVAILABLE", "Window handle is not available.")
        window_chrome.start_system_move(hwnd, window_chrome.HT_CODES[edge])
        return ok({"resizing": edge})

    @guarded
    def close_window(self):
        window = getattr(self._ctx, "window", None)
        if window is not None:
            try:
                window.destroy()
            except Exception:
                pass
        return ok({"closed": True})
