#!/usr/bin/env python3
"""LoZR for the desktop: serves the randomizer's web page on this computer and opens it in your browser.

Everything runs locally and offline: the randomizer runs inside the page (Pyodide), the same as in the Android app.

  * LoZR.exe (built by the release workflow with PyInstaller) carries the page with it.
  * From source: `python desktop/lozr.py`. The first run builds the page into desktop/web with
    android/prepare_assets.py, which downloads Pyodide and mini.css once (checked against their published hashes).
    `--rebuild` builds it again, for example after changing the randomizer.
"""

import argparse
import http.server
import os
import socket
import subprocess
import sys
import threading
import webbrowser

DESKTOP_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_DIR = os.path.dirname(DESKTOP_DIR)
SOURCE_WEB_DIR = os.path.join(DESKTOP_DIR, "web")
PORT = 8642  # fixed, so the browser keeps the page's settings between runs

MIME_TYPES = {
    ".wasm": "application/wasm",
    ".js": "text/javascript",
    ".mjs": "text/javascript",
    ".json": "application/json",
    ".css": "text/css",
    ".html": "text/html",
    ".tar": "application/x-tar",
    ".zip": "application/zip",
    ".whl": "application/zip",
    ".png": "image/png",
    ".svg": "image/svg+xml",
}


def web_dir(rebuild):
    if getattr(sys, "frozen", False):  # LoZR.exe: the page is packed inside it
        return os.path.join(sys._MEIPASS, "web")
    if rebuild or not os.path.exists(os.path.join(SOURCE_WEB_DIR, "index.html")):
        print("Building the LoZR page (the first time this downloads Pyodide, about 15 MB)...", flush=True)
        subprocess.check_call([sys.executable, os.path.join(REPO_DIR, "android", "prepare_assets.py"), "--out", SOURCE_WEB_DIR])
    return SOURCE_WEB_DIR


def make_handler(directory):
    class Handler(http.server.SimpleHTTPRequestHandler):
        extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, **MIME_TYPES}

        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=directory, **kwargs)

        def end_headers(self):
            self.send_header("Cache-Control", "no-cache")
            super().end_headers()

        def log_message(self, format, *args):
            pass  # keep the window quiet

    return Handler


def free_port(preferred):
    for port in [preferred] + list(range(preferred + 1, preferred + 20)):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    return 0


def main():
    parser = argparse.ArgumentParser(description="LoZR: the randomizer page in your browser")
    parser.add_argument("--port", type=int, default=PORT, help="port of the local web server (default %d)" % PORT)
    parser.add_argument("--no-browser", action="store_true", help="don't open the browser")
    parser.add_argument("--rebuild", action="store_true", help="build the page again (running from source)")
    args = parser.parse_args()

    directory = web_dir(args.rebuild)
    port = free_port(args.port)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), make_handler(directory))
    url = "http://127.0.0.1:%d/" % server.server_address[1]
    print("LoZR is running at %s" % url, flush=True)
    print("Close this window (or press Ctrl+C) to quit.", flush=True)
    if not args.no_browser:
        threading.Timer(0.5, webbrowser.open, [url]).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
