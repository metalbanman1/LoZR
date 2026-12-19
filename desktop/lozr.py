#!/usr/bin/env python3
"""LoZR for the desktop: serves the randomizer's web page on this computer and opens it in your browser.

Everything runs locally and offline: the randomizer runs inside the page (Pyodide), the same as in the Android app.

  * LoZR.exe (built by the release workflow with PyInstaller) carries the page with it.
  * From source: `python desktop/lozr.py`. The first run builds the page into desktop/web with
    android/prepare_assets.py, which downloads Pyodide and mini.css once (checked against their published hashes).
    `--rebuild` builds it again, for example after changing the randomizer.

The tracker page (tracker.html) reads the running game from RetroArch through this server: /api/memory asks
RetroArch over its network commands (Settings > Network > Network Commands, UDP port 55355). /api/seed keeps each
seed's tracker data (in ~/.lozr/tracker), so a page that never got the ROM, such as an OBS browser source, finds it.
"""

import argparse
import http.server
import json
import os
import socket
import subprocess
import sys
import threading
import time
import webbrowser

DESKTOP_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_DIR = os.path.dirname(DESKTOP_DIR)
SOURCE_WEB_DIR = os.path.join(DESKTOP_DIR, "web")
PORT = 8642  # fixed, so the browser keeps the page's settings between runs
RETROARCH_PORT = 55355  # RetroArch's network commands
SEEDS_DIR = os.path.join(os.path.expanduser("~"), ".lozr", "tracker")
KEEP_SEEDS = 8
MAX_SEED_SIZE = 8 * 1024 * 1024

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


class RetroArch:
    """RetroArch's network commands, over UDP: the running game and its memory (one range per command, which every
    RetroArch version with READ_CORE_MEMORY takes)."""
    def __init__(self, port):
        self.address = ("127.0.0.1", port)
        self.lock = threading.Lock()
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.settimeout(0.25)

    def _ask(self, command):
        # (stale replies of an earlier, timed out command are dropped first)
        self.sock.setblocking(False)
        try:
            while True:
                self.sock.recv(65536)
        except (BlockingIOError, OSError):
            pass
        self.sock.settimeout(0.25)
        self.sock.sendto(command.encode("ascii") + b"\n", self.address)
        return self.sock.recv(65536).decode("ascii", "replace")

    def status(self):
        """"PLAYING" or "PAUSED", and the game's file name; None when RetroArch does not answer or runs no game."""
        with self.lock:
            try:
                reply = self._ask("GET_STATUS").split()
            except OSError:
                return None
        if len(reply) < 3 or reply[1] not in ("PLAYING", "PAUSED"):
            return None
        fields = " ".join(reply[2:]).split(",")  # system, file name, crc32=... (newer versions)
        crc = next((f[6:] for f in fields[2:] if f.startswith("crc32=")), None)
        return {"state": reply[1], "game": fields[1] if len(fields) > 1 else "", "crc32": crc}

    def read(self, address, length):
        """The bytes at a system address (WRAM $C000-$DFFF, cartridge RAM $A000-$BFFF...), or None."""
        with self.lock:
            try:
                reply = self._ask("READ_CORE_MEMORY %x %d" % (address, length)).split("\n")[0].split()
            except OSError:
                return None
        if len(reply) < 3 or reply[1] == "ERROR" or reply[2] == "-1":
            return None
        try:
            data = bytes(int(b, 16) for b in reply[2:2 + length])
        except ValueError:
            return None
        return data if len(data) == length else None


def seed_path(header):
    """The file of a seed's tracker data, by its ROM header (hex), or None for anything else"""
    if not header or len(header) > 64 or any(c not in "0123456789abcdef" for c in header):
        return None
    return os.path.join(SEEDS_DIR, header + ".json")


def store_seed(body):
    header = json.loads(body).get("header")
    path = seed_path(header)
    if path is None:
        raise ValueError("no header")
    os.makedirs(SEEDS_DIR, exist_ok=True)
    with open(path + ".new", "wb") as f:
        f.write(body)
    os.replace(path + ".new", path)
    files = sorted((os.path.join(SEEDS_DIR, name) for name in os.listdir(SEEDS_DIR) if name.endswith(".json")),
                   key=os.path.getmtime, reverse=True)
    for old in files[KEEP_SEEDS:]:
        os.remove(old)


def make_handler(directory, retroarch):
    class Handler(http.server.SimpleHTTPRequestHandler):
        extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, **MIME_TYPES}

        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=directory, **kwargs)

        def end_headers(self):
            self.send_header("Cache-Control", "no-cache")
            super().end_headers()

        def log_message(self, format, *args):
            pass  # keep the window quiet

        def _json(self, value):
            body = json.dumps(value).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            # /api/seed?header=<hex>: a seed's tracker data, as the tracker page stored it
            if self.path.startswith("/api/seed?header="):
                path = seed_path(self.path.split("=", 1)[1])
                if path is None or not os.path.exists(path):
                    self.send_error(404)
                    return
                with open(path, "rb") as f:
                    body = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            super().do_GET()

        def do_POST(self):
            if self.path == "/api/seed":
                try:
                    length = int(self.headers.get("Content-Length", 0))
                    if not 0 < length <= MAX_SEED_SIZE:
                        raise ValueError("size")
                    store_seed(self.rfile.read(length))
                except (ValueError, TypeError, AttributeError, OSError):
                    self.send_error(400)
                    return
                self._json({"stored": True})
                return
            # /api/memory {"reads": [[address, length], ...]} -> {"status": ..., "data": [hex or null, ...]}
            if self.path != "/api/memory":
                self.send_error(404)
                return
            try:
                length = int(self.headers.get("Content-Length", 0))
                reads = json.loads(self.rfile.read(length) or b"{}").get("reads", [])
                reads = [(int(a), int(n)) for a, n in reads][:64]
            except (ValueError, TypeError, AttributeError):
                self.send_error(400)
                return
            status = retroarch.status()
            data = []
            for address, count in reads:
                chunk = retroarch.read(address, count) if status and 0 < count <= 4096 else None
                data.append(chunk.hex() if chunk is not None else None)
            self._json({"status": status, "data": data, "time": time.time()})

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
    parser.add_argument("--retroarch-port", type=int, default=RETROARCH_PORT,
                        help="UDP port of RetroArch's network commands, for the tracker (default %d)" % RETROARCH_PORT)
    args = parser.parse_args()

    directory = web_dir(args.rebuild)
    port = free_port(args.port)
    retroarch = RetroArch(args.retroarch_port)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), make_handler(directory, retroarch))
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
