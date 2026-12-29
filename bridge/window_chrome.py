"""Win32 helpers for the frameless application window.

Everything in this module is Windows-only and every entry point fails
silently on other platforms or when no native window handle is available.
"""

import ctypes
import sys
from ctypes import wintypes

if sys.platform == "win32":
    _user32 = ctypes.windll.user32
    _dwmapi = ctypes.windll.dwmapi
else:  # pragma: no cover - non-Windows fallback
    _user32 = None
    _dwmapi = None

_GWLP_WNDPROC = -4
_WM_GETMINMAXINFO = 0x0024
_WM_NCLBUTTONDOWN = 0x00A1
_DWMWA_WINDOW_CORNER_PREFERENCE = 33
_DWMWCP_ROUND = 2
_MONITOR_DEFAULTTONEAREST = 2

# Non-client hit-test codes used with WM_NCLBUTTONDOWN.
HT_CODES = {
    "left": 10,
    "right": 11,
    "top": 12,
    "bottom": 15,
    "topleft": 13,
    "topright": 14,
    "bottomleft": 16,
    "bottomright": 17,
    "caption": 2,
}

RESIZE_EDGES = frozenset(HT_CODES) - {"caption"}

_WNDPROC = None
if sys.platform == "win32":
    _WNDPROC = ctypes.WINFUNCTYPE(
        wintypes.LPARAM, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
    )
    # 64-bit safe prototypes: window/procedure handles are pointer-sized.
    _user32.SetWindowLongPtrW.argtypes = [
        wintypes.HWND,
        ctypes.c_int,
        _WNDPROC,
    ]
    _user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    _user32.CallWindowProcW.argtypes = [
        ctypes.c_void_p,
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
    ]
    _user32.CallWindowProcW.restype = wintypes.LPARAM
    _user32.DefWindowProcW.argtypes = [
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
    ]
    _user32.DefWindowProcW.restype = wintypes.LPARAM
    _user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
    _user32.MonitorFromWindow.restype = ctypes.c_void_p
    _user32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    _user32.GetMonitorInfoW.restype = wintypes.BOOL
    _user32.SendMessageW.argtypes = [
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
    ]
    _user32.SendMessageW.restype = ctypes.c_ssize_t
    _user32.GetCursorPos.argtypes = [ctypes.c_void_p]
    _user32.IsZoomed.argtypes = [wintypes.HWND]
    _user32.IsIconic.argtypes = [wintypes.HWND]
    _dwmapi.DwmSetWindowAttribute.argtypes = [
        wintypes.HWND,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
    ]
    _dwmapi.DwmSetWindowAttribute.restype = ctypes.c_long


class _MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
    ]


class _MINMAXINFO(ctypes.Structure):
    _fields_ = [
        ("ptReserved", wintypes.POINT),
        ("ptMaxSize", wintypes.POINT),
        ("ptMaxPosition", wintypes.POINT),
        ("ptMinTrackSize", wintypes.POINT),
        ("ptMaxTrackSize", wintypes.POINT),
    ]


# hwnd -> (callback, previous WndProc). The callback must stay referenced
# for the lifetime of the window or the subclassed proc becomes invalid.
_subclassed = {}


def hwnd_of(window):
    """Return the native Win32 window handle for a pywebview Window, or None."""
    if _user32 is None or window is None:
        return None
    native = getattr(window, "native", None)
    handle = getattr(native, "Handle", None)
    if handle is None:
        return None
    for converter in ("ToInt64", "ToInt32"):
        method = getattr(handle, converter, None)
        if method is not None:
            try:
                return int(method())
            except Exception:
                pass
    try:
        return int(handle)
    except Exception:
        return None


def _monitor_rects(hwnd):
    """Return (work_area, monitor_area) RECTs for the monitor owning hwnd."""
    monitor = _user32.MonitorFromWindow(wintypes.HWND(hwnd), _MONITOR_DEFAULTTONEAREST)
    info = _MONITORINFO()
    info.cbSize = ctypes.sizeof(_MONITORINFO)
    if _user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
        return info.rcWork, info.rcMonitor
    return None, None


def _wndproc(hwnd, msg, wparam, lparam):
    if msg == _WM_GETMINMAXINFO:
        # Clamp the maximized size/position to the monitor work area so a
        # maximized frameless window does not cover the taskbar.
        try:
            work, monitor = _monitor_rects(hwnd)
            if work is not None and monitor is not None:
                info = ctypes.cast(lparam, ctypes.POINTER(_MINMAXINFO)).contents
                info.ptMaxSize.x = work.right - work.left
                info.ptMaxSize.y = work.bottom - work.top
                info.ptMaxPosition.x = work.left - monitor.left
                info.ptMaxPosition.y = work.top - monitor.top
        except Exception:
            pass
    entry = _subclassed.get(hwnd)
    if entry is None:
        return _user32.DefWindowProcW(wintypes.HWND(hwnd), msg, wparam, lparam)
    prev = entry[1]
    return _user32.CallWindowProcW(prev, wintypes.HWND(hwnd), msg, wparam, lparam)


def install(hwnd):
    """Subclass the window procedure (idempotent) for work-area clamping."""
    if _user32 is None or not hwnd or hwnd in _subclassed:
        return False
    try:
        proc = _WNDPROC(_wndproc)
        prev = _user32.SetWindowLongPtrW(wintypes.HWND(hwnd), _GWLP_WNDPROC, proc)
        if not prev:
            return False
        _subclassed[hwnd] = (proc, prev)
        return True
    except Exception:
        return False


def round_corners(hwnd):
    """Ask DWM for rounded window corners (Windows 11; ignored elsewhere)."""
    if _dwmapi is None or not hwnd:
        return False
    try:
        preference = ctypes.c_int(_DWMWCP_ROUND)
        result = _dwmapi.DwmSetWindowAttribute(
            wintypes.HWND(hwnd),
            _DWMWA_WINDOW_CORNER_PREFERENCE,
            ctypes.byref(preference),
            ctypes.sizeof(preference),
        )
        return result == 0
    except Exception:
        return False


def is_maximized(hwnd):
    if _user32 is None or not hwnd:
        return False
    try:
        return bool(_user32.IsZoomed(wintypes.HWND(hwnd)))
    except Exception:
        return False


def is_minimized(hwnd):
    if _user32 is None or not hwnd:
        return False
    try:
        return bool(_user32.IsIconic(wintypes.HWND(hwnd)))
    except Exception:
        return False


def start_system_move(hwnd, ht_code):
    """Enter the native move/size modal loop (keeps Aero Snap working)."""
    if _user32 is None or not hwnd or ht_code not in HT_CODES.values():
        return False
    try:
        _user32.ReleaseCapture()
        point = wintypes.POINT()
        _user32.GetCursorPos(ctypes.byref(point))
        lparam = ((point.y & 0xFFFF) << 16) | (point.x & 0xFFFF)
        _user32.SendMessageW(
            wintypes.HWND(hwnd), _WM_NCLBUTTONDOWN, ht_code, lparam
        )
        return True
    except Exception:
        return False
