"""Process-wide stdout/stderr sink for windowed PyWebView runs."""

import os
import sys
import threading


class BridgeLogSink:
    """Discard or forward process output without retaining sensitive arguments."""

    def __init__(self, log_path=None, max_bytes=262144):
        self.log_path = log_path
        self.max_bytes = max_bytes
        self._lock = threading.Lock()
        self._installed = False

    def write(self, text):
        if not text:
            return 0
        if self.log_path:
            try:
                os.makedirs(os.path.dirname(self.log_path), exist_ok=True)
                with self._lock:
                    if os.path.exists(self.log_path) and os.path.getsize(self.log_path) > self.max_bytes:
                        with open(self.log_path, "rb") as old:
                            old.seek(-self.max_bytes // 2, os.SEEK_END)
                            tail = old.read()
                        with open(self.log_path, "wb") as new:
                            new.write(tail)
                    with open(self.log_path, "a", encoding="utf-8", errors="replace") as log_file:
                        log_file.write(text if text.endswith("\n") else text + "\n")
            except OSError:
                pass
        return len(text)

    def flush(self):
        return None

    def isatty(self):
        return False

    def install(self):
        if self._installed:
            return self
        self._installed = True
        sys.stdout = self
        sys.stderr = self
        return self
