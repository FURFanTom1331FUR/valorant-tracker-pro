"""Safe read-only native Windows desktop overlay for Valorant Tracker Pro.

Uses an external frameless topmost Edge --app window styled via Win32 ctypes
(WS_EX_TOPMOST | WS_EX_LAYERED | WS_EX_TOOLWINDOW, optional WS_EX_TRANSPARENT
click-through). Zero DLL injection, zero game memory access, zero DirectX hooks:
100% safe with Riot Vanguard in Windowed Fullscreen mode.
"""
from __future__ import annotations

import logging
import os
import subprocess
import sys
import threading
import time
from typing import Any, Callable, Dict, Optional

log = logging.getLogger("valorant.overlay")

OVERLAY_WINDOW_TITLE = "ValorantTrackerOverlay"
# RGB(1, 2, 3) = #010203 -> Win32 COLORREF is 0x00BBGGRR
CHROMA_COLORKEY = 0x00030201

# Win32 constants
GWL_STYLE = -16
GWL_EXSTYLE = -20
WS_POPUP = 0x80000000
WS_VISIBLE = 0x10000000
WS_CAPTION = 0x00C00000
WS_THICKFRAME = 0x00040000
WS_BORDER = 0x00800000
WS_DLGFRAME = 0x00400000
WS_MINIMIZEBOX = 0x00020000
WS_MAXIMIZEBOX = 0x00010000
WS_SYSMENU = 0x00080000

WS_EX_TOPMOST = 0x00000008
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000
WS_EX_LAYERED = 0x00080000
WS_EX_NOACTIVATE = 0x08000000

LWA_COLORKEY = 0x00000001
LWA_ALPHA = 0x00000002

HWND_TOPMOST = -1
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020
SWP_SHOWWINDOW = 0x0040

SW_HIDE = 0
SW_SHOWNOACTIVATE = 4
SW_SHOW = 5

VK_TAB = 0x09
VK_SHIFT = 0x10
VK_MENU = 0x12  # Alt
VK_ESCAPE = 0x1B
VK_F8 = 0x77
VK_O = 0x4F

SUPPORTED_HOTKEYS = ("Shift+Tab", "Alt+O", "F8")
SUPPORTED_MODES = ("loading", "agents", "postmatch", "hud")


def find_edge_exe() -> str:
    candidates = [
        os.path.join(
            os.environ.get("ProgramFiles(x86)", r"C:Program Files (x86)"),
            "Microsoft", "Edge", "Application", "msedge.exe",
        ),
        os.path.join(
            os.environ.get("ProgramFiles", r"C:Program Files"),
            "Microsoft", "Edge", "Application", "msedge.exe",
        ),
    ]
    for path in candidates:
        if os.path.isfile(path):
            return path
    return ""


class _Win32Helper:
    """Thin ctypes wrapper for Win32 window styling and global hotkey polling."""

    def __init__(self) -> None:
        self.available = sys.platform == "win32"
        self.user32 = None
        if self.available:
            import ctypes
            self.ctypes = ctypes
            self.user32 = ctypes.WinDLL("user32", use_last_error=True)
            self._setup_signatures()

    def _setup_signatures(self) -> None:
        from ctypes import wintypes
        u = self.user32
        u.GetSystemMetrics.argtypes = [wintypes.INT]
        u.GetSystemMetrics.restype = wintypes.INT
        u.SetLayeredWindowAttributes.argtypes = [
            wintypes.HWND, wintypes.COLORREF, wintypes.BYTE, wintypes.DWORD,
        ]
        u.SetLayeredWindowAttributes.restype = wintypes.BOOL
        u.SetWindowPos.argtypes = [
            wintypes.HWND, wintypes.HWND,
            wintypes.INT, wintypes.INT, wintypes.INT, wintypes.INT, wintypes.UINT,
        ]
        u.SetWindowPos.restype = wintypes.BOOL
        u.ShowWindow.argtypes = [wintypes.HWND, wintypes.INT]
        u.ShowWindow.restype = wintypes.BOOL
        u.IsWindow.argtypes = [wintypes.HWND]
        u.IsWindow.restype = wintypes.BOOL
        u.GetAsyncKeyState.argtypes = [wintypes.INT]
        u.GetAsyncKeyState.restype = wintypes.SHORT
        u.GetWindowTextLengthW.argtypes = [wintypes.HWND]
        u.GetWindowTextLengthW.restype = wintypes.INT
        u.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, wintypes.INT]
        u.GetWindowTextW.restype = wintypes.INT
        if hasattr(u, "GetWindowLongPtrW"):
            u.GetWindowLongPtrW.argtypes = [wintypes.HWND, wintypes.INT]
            u.GetWindowLongPtrW.restype = self.ctypes.c_ssize_t
            u.SetWindowLongPtrW.argtypes = [wintypes.HWND, wintypes.INT, self.ctypes.c_ssize_t]
            u.SetWindowLongPtrW.restype = self.ctypes.c_ssize_t
        else:
            u.GetWindowLongW.argtypes = [wintypes.HWND, wintypes.INT]
            u.GetWindowLongW.restype = wintypes.LONG
            u.SetWindowLongW.argtypes = [wintypes.HWND, wintypes.INT, wintypes.LONG]
            u.SetWindowLongW.restype = wintypes.LONG

    def get_long(self, hwnd: int, idx: int) -> int:
        if hasattr(self.user32, "GetWindowLongPtrW"):
            return int(self.user32.GetWindowLongPtrW(hwnd, idx))
        return int(self.user32.GetWindowLongW(hwnd, idx))

    def set_long(self, hwnd: int, idx: int, val: int) -> int:
        if hasattr(self.user32, "SetWindowLongPtrW"):
            return int(self.user32.SetWindowLongPtrW(hwnd, idx, val))
        return int(self.user32.SetWindowLongW(hwnd, idx, val))

    def screen_size(self) -> tuple[int, int]:
        if not self.available:
            return (1920, 1080)
        return (int(self.user32.GetSystemMetrics(0)), int(self.user32.GetSystemMetrics(1)))

    def is_window(self, hwnd: Optional[int]) -> bool:
        if not self.available or not hwnd:
            return False
        return bool(self.user32.IsWindow(hwnd))

    def find_window_by_title(self, title_substr: str) -> Optional[int]:
        if not self.available:
            return None
        from ctypes import wintypes
        found = []

        WNDENUMPROC = self.ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def cb(hwnd, _lp):
            length = self.user32.GetWindowTextLengthW(hwnd)
            if length > 0:
                buf = self.ctypes.create_unicode_buffer(length + 1)
                self.user32.GetWindowTextW(hwnd, buf, length + 1)
                if title_substr in buf.value:
                    found.append(int(hwnd))
                    return False
            return True

        self.user32.EnumWindows(WNDENUMPROC(cb), 0)
        return found[0] if found else None

    def style_overlay_window(
        self,
        hwnd: int,
        opacity_pct: int = 92,
        click_through: bool = False,
        visible: bool = True,
    ) -> None:
        if not self.available or not hwnd:
            return
        w, h = self.screen_size()
        style = self.get_long(hwnd, GWL_STYLE)
        style &= ~(
            WS_CAPTION | WS_THICKFRAME | WS_BORDER | WS_DLGFRAME
            | WS_MINIMIZEBOX | WS_MAXIMIZEBOX | WS_SYSMENU
        )
        style |= WS_POPUP | WS_VISIBLE
        self.set_long(hwnd, GWL_STYLE, style)

        ex = self.get_long(hwnd, GWL_EXSTYLE)
        ex &= ~WS_EX_APPWINDOW
        ex |= WS_EX_TOPMOST | WS_EX_LAYERED | WS_EX_TOOLWINDOW
        if click_through:
            ex |= WS_EX_TRANSPARENT | WS_EX_NOACTIVATE
        else:
            ex &= ~(WS_EX_TRANSPARENT | WS_EX_NOACTIVATE)
        self.set_long(hwnd, GWL_EXSTYLE, ex)

        alpha = max(80, min(255, int(round(opacity_pct * 2.55))))
        self.user32.SetLayeredWindowAttributes(
            hwnd, CHROMA_COLORKEY, alpha, LWA_COLORKEY | LWA_ALPHA,
        )
        flags = SWP_FRAMECHANGED | SWP_NOACTIVATE | (SWP_SHOWWINDOW if visible else 0)
        self.user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, w, h, flags)
        self.user32.ShowWindow(hwnd, SW_SHOWNOACTIVATE if visible else SW_HIDE)

    def set_visible(self, hwnd: int, visible: bool, click_through: bool = False) -> None:
        if not self.available or not hwnd:
            return
        if visible:
            w, h = self.screen_size()
            self.user32.SetWindowPos(
                hwnd, HWND_TOPMOST, 0, 0, w, h, SWP_NOACTIVATE | SWP_SHOWWINDOW,
            )
            self.user32.ShowWindow(hwnd, SW_SHOWNOACTIVATE if click_through else SW_SHOW)
        else:
            self.user32.ShowWindow(hwnd, SW_HIDE)

    def key_down(self, vk: int) -> bool:
        if not self.available:
            return False
        return bool(self.user32.GetAsyncKeyState(vk) & 0x8000)

    def focus_window_by_title(self, title_substr: str) -> bool:
        if not self.available:
            return False
        hwnd = self.find_window_by_title(title_substr)
        if not hwnd:
            return False
        self.user32.ShowWindow(hwnd, SW_SHOW)
        try:
            self.user32.SetForegroundWindow(hwnd)
        except Exception:
            pass
        return True


class OverlayManager:
    """Manages the external frameless overlay window and global hotkeys."""

    def __init__(
        self,
        base_dir: str,
        port: int = 18421,
        get_settings: Optional[Callable[[], Dict[str, Any]]] = None,
    ) -> None:
        self.base_dir = base_dir
        self.port = port
        self._get_settings = get_settings
        self._win = _Win32Helper()
        self._lock = threading.Lock()
        self._proc: Optional[subprocess.Popen] = None
        self._hwnd: Optional[int] = None
        self._running = False
        self._visible = False
        self._mode = "loading"
        self._opacity = 92
        self._hotkey = "Shift+Tab"
        self._click_through = False
        self._last_error = ""
        self._hotkey_stop = threading.Event()
        self._hotkey_thread: Optional[threading.Thread] = None
        self._auto_watch_stop = threading.Event()

    def _sync_settings(self) -> None:
        if not self._get_settings:
            return
        try:
            s = self._get_settings() or {}
            mode = str(s.get("overlay_mode") or self._mode)
            if mode in SUPPORTED_MODES:
                self._mode = mode
            hk = str(s.get("overlay_hotkey") or self._hotkey)
            if hk in SUPPORTED_HOTKEYS:
                self._hotkey = hk
            try:
                op = int(s.get("overlay_opacity") or self._opacity)
                self._opacity = max(55, min(100, op))
            except (TypeError, ValueError):
                pass
            self._click_through = (self._mode == "hud") or str(s.get("overlay_click_through") or "0") == "1"
        except Exception:
            pass

    def status(self) -> Dict[str, Any]:
        self._sync_settings()
        with self._lock:
            alive = self._is_alive_locked()
            if not alive and self._running:
                self._running = False
                self._visible = False
                self._hwnd = None
            return {
                "ok": True,
                "supported": self._win.available,
                "running": self._running,
                "visible": self._visible,
                "mode": self._mode,
                "hotkey": self._hotkey,
                "backup_hotkey": "Alt+O",
                "opacity": self._opacity,
                "click_through": self._click_through,
                "hwnd": self._hwnd or 0,
                "error": self._last_error,
            }

    def _is_alive_locked(self) -> bool:
        if not self._win.available:
            return self._running
        if self._hwnd and self._win.is_window(self._hwnd):
            return True
        hwnd = self._win.find_window_by_title(OVERLAY_WINDOW_TITLE)
        if hwnd:
            self._hwnd = hwnd
            return True
        if self._proc is not None and self._proc.poll() is None:
            return True
        return False

    def start(self, show: bool = True) -> Dict[str, Any]:
        self._sync_settings()
        with self._lock:
            self._last_error = ""
            if self._is_alive_locked() and self._running:
                if show:
                    self._visible = True
                    if self._hwnd:
                        self._win.style_overlay_window(
                            self._hwnd, self._opacity, self._click_through, True,
                        )
                return self._status_snapshot_locked()

            if not self._win.available:
                self._running = True
                self._visible = bool(show)
                return self._status_snapshot_locked()

            edge = find_edge_exe()
            if not edge:
                self._last_error = "Microsoft Edge не найден для запуска окна оверлея."
                return self._status_snapshot_locked()

            profile_dir = os.path.join(self.base_dir, "overlay-profile")
            os.makedirs(profile_dir, exist_ok=True)
            w, h = self._win.screen_size()
            url = f"http://127.0.0.1:{self.port}/overlay?mode={self._mode}"
            args = [
                edge,
                f"--app={url}",
                f"--window-size={w},{h}",
                "--window-position=0,0",
                f"--user-data-dir={profile_dir}",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-features=msEdgeSidebarV2",
            ]
            try:
                self._proc = subprocess.Popen(args)
                self._running = True
                self._visible = bool(show)
            except Exception as exc:
                self._last_error = str(exc)
                self._running = False
                self._visible = False
                return self._status_snapshot_locked()

        # Wait briefly in background/inline for Edge window handle, then apply frameless topmost style
        threading.Thread(
            target=self._attach_and_style,
            args=(show,),
            name="OverlayStyler",
            daemon=True,
        ).start()
        self.start_hotkey_listener()
        return self.status()

    def _attach_and_style(self, show: bool) -> None:
        deadline = time.time() + 12.0
        hwnd = None
        while time.time() < deadline:
            hwnd = self._win.find_window_by_title(OVERLAY_WINDOW_TITLE)
            if hwnd:
                break
            time.sleep(0.2)
        if not hwnd:
            with self._lock:
                self._last_error = "Окно оверлея не появилось вовремя."
            return
        with self._lock:
            self._hwnd = hwnd
            self._visible = bool(show)
            self._win.style_overlay_window(
                hwnd, self._opacity, self._click_through, visible=bool(show),
            )
        # Re-apply once after Chromium finishes initial layout
        time.sleep(0.8)
        with self._lock:
            if self._hwnd and self._win.is_window(self._hwnd):
                self._win.style_overlay_window(
                    self._hwnd, self._opacity, self._click_through, visible=self._visible,
                )

    def stop(self) -> Dict[str, Any]:
        with self._lock:
            self._running = False
            self._visible = False
            if self._hwnd and self._win.is_window(self._hwnd):
                try:
                    self._win.set_visible(self._hwnd, False)
                    # WM_CLOSE = 0x0010
                    self._win.user32.PostMessageW(self._hwnd, 0x0010, 0, 0)
                except Exception:
                    pass
            self._hwnd = None
            if self._proc is not None and self._proc.poll() is None:
                try:
                    self._proc.terminate()
                except Exception:
                    pass
            self._proc = None
            return self._status_snapshot_locked()

    def show(self) -> Dict[str, Any]:
        self._sync_settings()
        with self._lock:
            if not self._is_alive_locked():
                need_start = True
            else:
                need_start = False
                self._visible = True
                if self._hwnd:
                    self._win.style_overlay_window(
                        self._hwnd, self._opacity, self._click_through, True,
                    )
        if need_start:
            return self.start(show=True)
        return self.status()

    def hide(self) -> Dict[str, Any]:
        with self._lock:
            self._visible = False
            if self._hwnd and self._win.is_window(self._hwnd):
                self._win.set_visible(self._hwnd, False)
            return self._status_snapshot_locked()

    def toggle(self) -> Dict[str, Any]:
        with self._lock:
            vis = self._visible
            alive = self._is_alive_locked()
        if not alive:
            return self.start(show=True)
        return self.hide() if vis else self.show()

    def apply_style(self, mode: Optional[str] = None, opacity: Optional[int] = None, hotkey: Optional[str] = None) -> Dict[str, Any]:
        with self._lock:
            if mode in SUPPORTED_MODES:
                self._mode = mode
                self._click_through = (mode == "hud")
            if opacity is not None:
                self._opacity = max(55, min(100, int(opacity)))
            if hotkey in SUPPORTED_HOTKEYS:
                self._hotkey = hotkey
            if self._hwnd and self._win.is_window(self._hwnd):
                self._win.style_overlay_window(
                    self._hwnd, self._opacity, self._click_through, self._visible,
                )
            return self._status_snapshot_locked()

    def focus_main_window(self) -> bool:
        return self._win.focus_window_by_title("Valorant Tracker Pro")

    def start_hotkey_listener(self) -> None:
        if not self._win.available:
            return
        if self._hotkey_thread and self._hotkey_thread.is_alive():
            return
        self._hotkey_stop.clear()
        self._hotkey_thread = threading.Thread(
            target=self._hotkey_loop, name="OverlayHotkeys", daemon=True,
        )
        self._hotkey_thread.start()

    def shutdown(self) -> None:
        self._hotkey_stop.set()
        self.stop()

    def _hotkey_pressed(self, hk: str) -> bool:
        if hk == "Shift+Tab":
            return self._win.key_down(VK_SHIFT) and self._win.key_down(VK_TAB)
        if hk == "Alt+O":
            return self._win.key_down(VK_MENU) and self._win.key_down(VK_O)
        if hk == "F8":
            return self._win.key_down(VK_F8)
        return False

    def _hotkey_loop(self) -> None:
        prev_main = False
        prev_backup = False
        prev_esc = False
        while not self._hotkey_stop.is_set():
            try:
                hk = self._hotkey
                cur_main = self._hotkey_pressed(hk)
                cur_backup = self._hotkey_pressed("Alt+O") if hk != "Alt+O" else False
                if (cur_main and not prev_main) or (cur_backup and not prev_backup):
                    self.toggle()
                prev_main = cur_main
                prev_backup = cur_backup

                cur_esc = self._win.key_down(VK_ESCAPE)
                if cur_esc and not prev_esc and self._visible and not self._click_through:
                    self.hide()
                prev_esc = cur_esc
            except Exception:
                pass
            self._hotkey_stop.wait(0.035)

    def _status_snapshot_locked(self) -> Dict[str, Any]:
        return {
            "ok": True,
            "supported": self._win.available,
            "running": self._running,
            "visible": self._visible,
            "mode": self._mode,
            "hotkey": self._hotkey,
            "backup_hotkey": "Alt+O",
            "opacity": self._opacity,
            "click_through": self._click_through,
            "hwnd": self._hwnd or 0,
            "error": self._last_error,
        }
