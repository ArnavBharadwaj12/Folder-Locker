"""JSON-safe response envelopes and bridge error codes."""

ERROR_CODES = {
    "NOT_AUTHENTICATED",
    "INVALID_INPUT",
    "WRONG_PASSWORD",
    "LOCKED_OUT",
    "NOT_FOUND",
    "ALREADY_EXISTS",
    "BUSY",
    "NOT_IMPLEMENTED",
    "DB_INTEGRITY_FAILED",
    "OPERATION_FAILED",
    "INTERNAL_ERROR",
}


def ok(data=None):
    return {"ok": True, "data": data if data is not None else {}}


def err(code, message):
    if code not in ERROR_CODES:
        code = "INTERNAL_ERROR"
    return {"ok": False, "error": {"code": code, "message": str(message)}}
