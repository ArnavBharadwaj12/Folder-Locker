"""Python-side validation for all values coming from JavaScript."""

import os
import main as backend

MAX_STRING = 4096
MAX_NICKNAME = 255
MAX_JSON_BYTES = 5 * 1024 * 1024
MAX_LIST_ITEMS = 5000


class ValidationError(ValueError):
    pass


def require_string(value, field, max_length=MAX_STRING, allow_empty=False):
    if not isinstance(value, str):
        raise ValidationError(f"{field} must be a string")
    value = value.strip()
    if not allow_empty and not value:
        raise ValidationError(f"{field} cannot be empty")
    if len(value) > max_length:
        raise ValidationError(f"{field} is too long")
    return value


def require_int(value, field, minimum=1):
    if isinstance(value, bool):
        raise ValidationError(f"{field} must be an integer")
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValidationError(f"{field} must be an integer")
    if number < minimum:
        raise ValidationError(f"{field} must be at least {minimum}")
    return number


def require_enum(value, field, allowed):
    if value not in allowed:
        raise ValidationError(f"{field} is not supported")
    return value


def _is_within(path, parent):
    try:
        return os.path.commonpath([os.path.normcase(path), os.path.normcase(parent)]) == os.path.normcase(parent)
    except ValueError:
        return False


def validate_filesystem_path(value, field="path", must_exist=False, must_be_dir=None):
    raw = require_string(value, field)
    path = backend.normalize_folder_path(raw)
    if not path or not os.path.isabs(path):
        raise ValidationError(f"{field} must be an absolute path")

    norm = os.path.normpath(path)
    drive_root = os.path.splitdrive(norm)[0] + os.sep
    blocked = {
        os.path.normcase(os.path.normpath(drive_root)),
        os.path.normcase(os.path.normpath(os.environ.get("SystemRoot", "C:\\Windows"))),
        os.path.normcase(os.path.normpath(os.environ.get("ProgramFiles", "C:\\Program Files"))),
        os.path.normcase(os.path.normpath(os.environ.get("ProgramFiles(x86)", "C:\\Program Files (x86)"))),
        os.path.normcase(os.path.normpath(backend.APP_DATA_DIR)),
    }
    if os.path.normcase(norm) in blocked or _is_within(norm, backend.APP_DATA_DIR) or _is_within(backend.APP_DATA_DIR, norm):
        raise ValidationError(f"{field} is inside a protected location")
    if os.path.normcase(norm) == drive_root:
        raise ValidationError(f"{field} cannot be a drive root")

    if must_exist:
        if not os.path.exists(norm):
            raise ValidationError(f"{field} does not exist")
        if must_be_dir is True and not os.path.isdir(norm):
            raise ValidationError(f"{field} is not a folder")
        if must_be_dir is False and not os.path.isfile(norm):
            raise ValidationError(f"{field} is not a file")
    return norm


def validate_folder_path(value, must_exist=False):
    return validate_filesystem_path(value, "folder path", must_exist=must_exist, must_be_dir=True)


def validate_file_path(value, must_exist=False):
    return validate_filesystem_path(value, "file path", must_exist=must_exist, must_be_dir=False)


def validate_json_payload(value):
    if isinstance(value, (bytes, bytearray)):
        if len(value) > MAX_JSON_BYTES:
            raise ValidationError("JSON payload is too large")
        import json
        try:
            return json.loads(value.decode("utf-8"))
        except Exception as exc:
            raise ValidationError("Invalid JSON payload") from exc
    if isinstance(value, str):
        if len(value.encode("utf-8")) > MAX_JSON_BYTES:
            raise ValidationError("JSON payload is too large")
        import json
        try:
            return json.loads(value)
        except Exception as exc:
            raise ValidationError("Invalid JSON payload") from exc
    raise ValidationError("JSON payload must be text or bytes")
