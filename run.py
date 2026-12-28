"""Portable launcher for Python 3.13 on Windows, macOS and Linux."""

import os
import shutil
import socket
import subprocess
import sys
import time
import webbrowser
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent


def open_window(url):
    candidates = ["msedge", "google-chrome", "chromium", "chromium-browser", "chrome"]
    if sys.platform == "darwin":
        candidates.insert(
            0, "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
        )
    if os.name == "nt":
        for key in ["PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"]:
            if folder := os.environ.get(key):
                candidates.extend(
                    str(Path(folder) / p)
                    for p in (
                        "Microsoft/Edge/Application/msedge.exe",
                        "Google/Chrome/Application/chrome.exe",
                    )
                )
    for candidate in candidates:
        if binary := shutil.which(candidate):
            try:
                subprocess.Popen([binary, "--app=" + url])
                return
            except OSError:
                pass
    webbrowser.open(url)


def main():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    server = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "streamlit",
            "run",
            "app.py",
            "--server.headless=true",
            "--server.address=127.0.0.1",
            f"--server.port={port}",
            "--browser.gatherUsageStats=false",
        ],
        cwd=ROOT,
    )
    try:
        for _ in range(150):
            if server.poll() is not None:
                raise SystemExit(server.returncode)
            try:
                with urlopen(url + "/_stcore/health", timeout=1) as response:
                    if response.read().strip() == b"ok":
                        break
            except OSError:
                pass
            time.sleep(0.2)
        else:
            raise SystemExit("Сервис не запустился")
        print(url, " • Ctrl+C для остановки", flush=True)
        open_window(url)
        server.wait()
    except KeyboardInterrupt:
        pass
    finally:
        if server.poll() is None:
            server.terminate()
            server.wait()


if __name__ == "__main__":
    main()
