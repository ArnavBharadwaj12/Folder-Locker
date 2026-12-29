"""Folder status mapping shared by all bridge services."""

import main as backend

STATUS_TO_LABEL = {
    backend.STATUS_REGISTERED: "Unlocked",
    backend.STATUS_HIDDEN: "Hidden",
    backend.STATUS_LOCKED: "Locked",
}
LABEL_TO_STATUS = {label: status for status, label in STATUS_TO_LABEL.items()}
STATUS_VALUES = set(STATUS_TO_LABEL)


def status_label(status):
    return STATUS_TO_LABEL.get(status, status)


def folder_to_dict(folder):
    folder_id, nickname, folder_name, folder_path, status, date_added = folder
    display_name = nickname or folder_name
    return {
        "id": int(folder_id),
        "nickname": str(nickname or ""),
        "name": str(display_name),
        "folder_name": str(folder_name),
        "path": str(folder_path),
        "status": str(status),
        "status_label": status_label(status),
        "date_added": str(date_added or ""),
    }
