"""Safe read-only Valorant process monitor for session tracking."""
from __future__ import annotations

import csv
import ctypes
import io
import logging
import os
import subprocess
import sys
import threading
import time
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple

from db import TrackerDB


log = logging.getLogger("valorant.monitor")

VALORANT_EXE = "VALORANT-Win64-Shipping.exe"
VALORANT_NAMES = {
    "valorant-win64-shipping.exe",
    "valorant.exe",
}

TH32CS_SNAPPROCESS = 0x00000002
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def _creationflags() -> int:
    return getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)


def _toolhelp_processes() -> Optional[List[Tuple[str, int]]]:
    """Full process names via Toolhelp32. None means the API could not be used."""
    if sys.platform != "win32":
        return None
    try:
        from ctypes import wintypes

        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [
                ("dwSize", wintypes.DWORD),
                ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", wintypes.DWORD),
                ("szExeFile", wintypes.WCHAR * 260),
            ]

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
        kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

        snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        invalid = ctypes.c_void_p(-1).value
        if not snap or snap == invalid:
            log.warning("CreateToolhelp32Snapshot failed: %s", ctypes.get_last_error())
            return None
        found: List[Tuple[str, int]] = []
        try:
            entry = PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
            ok = kernel32.Process32FirstW(snap, ctypes.byref(entry))
            while ok:
                found.append((entry.szExeFile or "", int(entry.th32ProcessID)))
                ok = kernel32.Process32NextW(snap, ctypes.byref(entry))
        finally:
            kernel32.CloseHandle(snap)
        return found
    except Exception as exc:
        log.warning("Toolhelp process enumeration failed: %s", exc)
        return None


def _tasklist_csv_processes() -> List[Tuple[str, int]]:
    """Fallback. CSV keeps the full image name; the default table truncates it to 25 chars."""
    if sys.platform != "win32":
        return []
    try:
        res = subprocess.run(
            ["tasklist", "/FO", "CSV", "/NH"],
            capture_output=True,
            text=True,
            timeout=8,
            creationflags=_creationflags(),
            encoding="utf-8",
            errors="replace",
        )
    except Exception as exc:
        log.warning("tasklist failed: %s", exc)
        return []
    out: List[Tuple[str, int]] = []
    for row in csv.reader(io.StringIO(res.stdout or "")):
        if len(row) < 2:
            continue
        try:
            pid = int(str(row[1]).strip())
        except ValueError:
            continue
        out.append((str(row[0]).strip(), pid))
    return out


def list_processes() -> List[Tuple[str, int]]:
    procs = _toolhelp_processes()
    if procs is None:
        procs = _tasklist_csv_processes()
    return procs


def find_valorant_processes() -> List[Tuple[str, int]]:
    hits: List[Tuple[str, int]] = []
    for name, pid in list_processes():
        if (name or "").strip().lower() in VALORANT_NAMES:
            hits.append((name, pid))
    hits.sort(key=lambda item: 0 if item[0].lower() == "valorant-win64-shipping.exe" else 1)
    return hits


def is_valorant_running_windows() -> bool:
    if sys.platform != "win32":
        return False
    try:
        return bool(find_valorant_processes())
    except Exception as exc:
        log.warning("Valorant detection failed: %s", exc)
        return False


def process_start_unix(pid: int) -> Optional[int]:
    """Process creation time as unix seconds. Read-only query."""
    if sys.platform != "win32" or int(pid) <= 0:
        return None
    try:
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel32.GetProcessTimes.argtypes = [
            wintypes.HANDLE,
            ctypes.POINTER(wintypes.FILETIME),
            ctypes.POINTER(wintypes.FILETIME),
            ctypes.POINTER(wintypes.FILETIME),
            ctypes.POINTER(wintypes.FILETIME),
        ]
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
        if not handle:
            log.info("OpenProcess(%s) failed: %s", pid, ctypes.get_last_error())
            return None
        try:
            created = wintypes.FILETIME()
            exited = wintypes.FILETIME()
            kernel = wintypes.FILETIME()
            user = wintypes.FILETIME()
            ok = kernel32.GetProcessTimes(
                handle,
                ctypes.byref(created),
                ctypes.byref(exited),
                ctypes.byref(kernel),
                ctypes.byref(user),
            )
            if not ok:
                return None
            ticks = (int(created.dwHighDateTime) << 32) | int(created.dwLowDateTime)
            unix = ticks / 10_000_000 - 11_644_473_600
            if unix <= 0:
                return None
            return int(unix)
        finally:
            kernel32.CloseHandle(handle)
    except Exception as exc:
        log.warning("process start time failed: %s", exc)
        return None


def valorant_start_unix() -> Optional[int]:
    starts: List[int] = []
    try:
        hits = find_valorant_processes()
    except Exception as exc:
        log.warning("Valorant start lookup failed: %s", exc)
        return None
    for _name, pid in hits:
        started = process_start_unix(pid)
        if started:
            starts.append(started)
    return min(starts) if starts else None


class ProcessMonitor:
    def __init__(
        self,
        db: TrackerDB,
        poll_interval: float = 10.0,
        detector: Optional[Callable[[], bool]] = None,
    ):
        self.db = db
        self.poll_interval = poll_interval
        self._detector = detector or is_valorant_running_windows
        self._use_process_start = detector is None
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self._running = False
        self._active_session_id: Optional[int] = None
        self._session_started_at: Optional[int] = None
        self.last_error = ""

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, name="ValProcessMonitor", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        with self._lock:
            if self._active_session_id is not None:
                self.db.end_active_sessions()
                self._active_session_id = None
                self._session_started_at = None
                self._running = False

    def _session_start_ts(self, ts: int, simulated: bool) -> int:
        if simulated or not self._use_process_start or sys.platform != "win32":
            return ts
        real_start = valorant_start_unix()
        if real_start and real_start <= ts and (ts - real_start) < 24 * 3600:
            return int(real_start)
        return ts

    def poll_once(self, now_ts: Optional[int] = None) -> bool:
        simulated = now_ts is not None
        ts = int(now_ts if now_ts is not None else time.time())
        detected = False
        try:
            detected = bool(self._detector())
        except Exception as exc:
            self.last_error = str(exc)
            log.warning("detector failed: %s", exc)
            detected = False

        with self._lock:
            if detected:
                if self._active_session_id is None:
                    started = self._session_start_ts(ts, simulated)
                    self._active_session_id = self.db.start_session(now_ts=started)
                    self._session_started_at = started
                else:
                    self.db.heartbeat_session(self._active_session_id, now_ts=ts)
                self._running = True
            else:
                if self._active_session_id is not None:
                    self.db.end_active_sessions(now_ts=ts)
                    self._active_session_id = None
                    self._session_started_at = None
                self._running = False
        return detected

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                self.poll_once()
            except Exception as exc:
                self.last_error = str(exc)
                log.exception("session monitor poll failed")
            self._stop_event.wait(self.poll_interval)

    def get_live_status(self, include_demo: bool = False) -> Dict[str, Any]:
        now_ts = int(time.time())
        with self._lock:
            running = self._running
            cur_sec = (
                max(0, now_ts - self._session_started_at)
                if (running and self._session_started_at is not None)
                else 0
            )

        sessions = self.db.get_sessions(include_demo=include_demo)
        now_dt = datetime.fromtimestamp(now_ts)
        start_of_today = int(
            datetime(now_dt.year, now_dt.month, now_dt.day).timestamp()
        )
        start_of_week = now_ts - 7 * 86400

        today_sec = 0
        week_sec = 0
        total_sec = 0
        daily_map: Dict[str, int] = {}

        for s in sessions:
            dur = int(s.get("duration_sec") or 0)
            st = int(s.get("started_at") or 0)
            if running and int(s.get("is_active") or 0) == 1:
                dur = max(dur, cur_sec)
            total_sec += dur
            if st >= start_of_today:
                today_sec += dur
            if st >= start_of_week:
                week_sec += dur
            day_key = datetime.fromtimestamp(st).strftime("%d.%m") if st > 0 else "—"
            daily_map[day_key] = daily_map.get(day_key, 0) + dur

        daily = [{"day": k, "seconds": v, "hours": round(v / 3600.0, 2)} for k, v in list(daily_map.items())[:14]]
        daily.reverse()

        return {
            "running": running,
            "current_session_sec": cur_sec,
            "today_sec": today_sec,
            "week_sec": week_sec,
            "total_sec": total_sec,
            "sessions": sessions[:30],
            "daily": daily,
            "monitor_error": self.last_error,
        }
