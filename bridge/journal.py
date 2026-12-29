"""Atomic operation journal for crash-safe folder/database operations."""

import json
import os
import tempfile
import time


JOURNAL_NAME = "operation_journal.json"


def journal_path(app_data_dir):
    return os.path.join(app_data_dir, JOURNAL_NAME)


def write(path, operation, folder_id=None, folder_name=None, extra=None):
    data = {
        "operation": operation,
        "folder_id": folder_id,
        "folder_name": folder_name,
        "started_at": time.time(),
        "extra": extra or {},
    }
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    fd, temp_path = tempfile.mkstemp(prefix="operation_journal.", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as journal_file:
            json.dump(data, journal_file)
        os.replace(temp_path, path)
    except Exception:
        try:
            os.remove(temp_path)
        except OSError:
            pass
        raise
    return data


def read(path):
    try:
        with open(path, "r", encoding="utf-8") as journal_file:
            data = json.load(journal_file)
        if isinstance(data, dict) and data.get("operation"):
            return data
    except (OSError, json.JSONDecodeError):
        pass
    return None


def clear(path):
    try:
        os.remove(path)
    except OSError:
        pass
