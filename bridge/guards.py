"""Decorators for safe public bridge methods."""

import functools
import traceback

from .responses import err, ok


def guarded(method):
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        ctx = getattr(self, "_ctx", None)
        if ctx is not None and getattr(ctx, "maintenance", False) and method.__name__ != "get_job":
            return err("BUSY", "A database restore is in progress.")
        try:
            return method(self, *args, **kwargs)
        except Exception:
            try:
                ctx = getattr(self, "_ctx", None)
                if ctx is not None:
                    with open(ctx.bridge_log_path, "a", encoding="utf-8") as log_file:
                        log_file.write("BRIDGE ERROR | " + method.__name__ + "\n")
                        log_file.write(traceback.format_exc())
            except Exception:
                pass
            return err("INTERNAL_ERROR", "An unexpected error occurred.")
    return wrapper


def requires_auth(method):
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        ctx = getattr(self, "_ctx", None)
        if ctx is not None and getattr(ctx, "maintenance", False) and method.__name__ != "get_job":
            return err("BUSY", "A database restore is in progress.")
        if ctx is None or not ctx.session.get("authenticated"):
            return err("NOT_AUTHENTICATED", "Authentication is required.")
        return method(self, *args, **kwargs)
    return wrapper


def success(data=None):
    return ok(data)
