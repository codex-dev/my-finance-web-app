from __future__ import annotations

import os
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import uvicorn
import webview


def resource_path(relative: str) -> str:
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return str(root / relative)


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def wait_for_service(url: str, timeout: float = 45.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1.0) as response:
                if response.status == 200:
                    return True
        except (OSError, urllib.error.URLError):
            time.sleep(0.25)
    return False


def main() -> None:
    os.environ["FINANCE_DESKTOP"] = "1"
    port = free_port()
    url = f"http://127.0.0.1:{port}"
    def start_backend():
        config = uvicorn.Config(
            "backend.app:app", host="127.0.0.1", port=port,
            log_level="error", access_log=False, timeout_keep_alive=30,
        )
        server = uvicorn.Server(config)
        thread = threading.Thread(target=server.run, name="MyFinanceAPI", daemon=True)
        thread.start()
        return server, thread

    server, thread = start_backend()
    if not wait_for_service(url + "/api/health"):
        raise RuntimeError("My Finance could not start its local service. Try launching it again.")
    # pywebview create_window() does not support an ``icon`` keyword.
    # The executable icon is set by PyInstaller via build-windows.bat.
    window = webview.create_window(
        "My Finance", url, width=1280, height=850, min_size=(900, 620),
        background_color="#f6f8fb", text_select=True,
    )
    stop_monitor = threading.Event()

    def keep_backend_alive():
        nonlocal server, thread
        while not stop_monitor.wait(3):
            if not thread.is_alive():
                server, thread = start_backend()
                if not wait_for_service(url + "/api/health", timeout=15):
                    # Leave the failure visible to the frontend health monitor;
                    # retry again on the next watchdog cycle.
                    continue

    monitor = threading.Thread(target=keep_backend_alive, name="MyFinanceWatchdog", daemon=True)
    monitor.start()
    try:
        webview.start(debug=False)
    finally:
        stop_monitor.set()
        server.should_exit = True
        thread.join(timeout=5)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # The packaged app runs without a console, so report startup failures visibly.
        try:
            import tkinter as tk
            from tkinter import messagebox
            root = tk.Tk()
            root.withdraw()
            messagebox.showerror("My Finance Could Not Start", f"My Finance could not start its local service or desktop window.\n\n{exc}")
            root.destroy()
        except Exception:
            pass
        raise
