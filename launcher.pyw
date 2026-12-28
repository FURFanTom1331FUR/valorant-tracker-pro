"""Desktop launcher for Valorant Tracker Pro (runs without console via pythonw.exe)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from server import DEFAULT_PORT, TrackerApp, create_server


def check_existing_server(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=1.2) as r:
            data = json.loads(r.read().decode("utf-8"))
            return bool(data.get("ok")) and data.get("app") == "Valorant Tracker Pro"
    except Exception:
        return False


def find_edge() -> str:
    candidates = [
        os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), "Microsoft", "Edge", "Application", "msedge.exe"),
        os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Microsoft", "Edge", "Application", "msedge.exe"),
    ]
    for p in candidates:
        if os.path.isfile(p):
            return p
    return ""


def launch_window(url: str):
    edge = find_edge()
    if edge:
        profile_dir = os.path.join(BASE_DIR, "edge-profile")
        os.makedirs(profile_dir, exist_ok=True)
        args = [
            edge,
            f"--app={url}",
            "--window-size=1380,880",
            f"--user-data-dir={profile_dir}",
            "--no-first-run",
            "--no-default-browser-check",
        ]
        return subprocess.Popen(args)
    webbrowser.open(url)
    return None


def main() -> None:
    if check_existing_server(DEFAULT_PORT):
        launch_window(f"http://127.0.0.1:{DEFAULT_PORT}")
        return

    db_file = os.path.join(BASE_DIR, "data", "tracker.db")
    static_folder = os.path.join(BASE_DIR, "static")
    app = TrackerApp(db_file, static_folder)
    app.monitor.start()
    app.overlay.start_hotkey_listener()
    srv, port = create_server(app, port=DEFAULT_PORT)

    srv_thread = threading.Thread(target=srv.serve_forever, daemon=True)
    srv_thread.start()

    url = f"http://127.0.0.1:{port}"
    proc = launch_window(url)

    try:
        if proc is not None:
            proc.wait()
        else:
            while True:
                time.sleep(2)
    except KeyboardInterrupt:
        pass
    finally:
        app.overlay.shutdown()
        app.monitor.stop()
        srv.shutdown()
        srv.server_close()


if __name__ == "__main__":
    main()
