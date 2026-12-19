#!/usr/bin/env python3
"""Builds the WebView assets for the Android app into app/src/main/assets/web.

The result is the LADXR web UI (../www) made to work fully offline:
  * the randomizer's Python sources are packed into js/ladxr.tar (launch_web_ui.py serves a .tar.gz; a .gz asset
    would be unpacked by the Android build tools)
  * the Pyodide runtime (and the Pillow package) is bundled instead of loaded from a CDN
  * mini.css is bundled instead of loaded from a CDN
  * js/android-bridge.js is injected into every page so downloads go to the native app

Downloads are cached in .cache/ and verified against published hashes.
Run automatically by Gradle (preBuild), or manually: python3 android/prepare_assets.py
"""

import argparse
import base64
import hashlib
import io
import json
import os
import shutil
import sys
import tarfile
import urllib.request

ANDROID_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_DIR = os.path.dirname(ANDROID_DIR)
WWW_DIR = os.path.join(REPO_DIR, "www")
OVERLAY_DIR = os.path.join(ANDROID_DIR, "web-overlay")
CACHE_DIR = os.path.join(ANDROID_DIR, ".cache")
DEFAULT_OUT = os.path.join(ANDROID_DIR, "app", "src", "main", "assets", "web")

PYODIDE_VERSION = "0.23.0"
PYODIDE_CDN = f"https://cdn.jsdelivr.net/pyodide/v{PYODIDE_VERSION}/full/"
PYODIDE_CORE_FILES = ["pyodide.js", "pyodide.asm.js", "pyodide.asm.wasm", "python_stdlib.zip", "repodata.json"]
PYODIDE_PACKAGES = ["pillow"]
MINICSS_VERSION = "3.0.1"
MINICSS_CDN_URL = f"https://cdnjs.cloudflare.com/ajax/libs/mini.css/{MINICSS_VERSION}/mini-default.min.css"

# Paths of the repository that are not part of the randomizer itself.
TAR_EXCLUDE_DIRS = {".git", ".github", "android", "desktop", "oracles", "docs", "www", "emulator-core", "__pycache__", ".idea", ".vscode"}
TAR_EXCLUDE_EXT = {".pyc", ".pyo", ".gbc", ".gb"}


def log(msg):
    print(f"[prepare_assets] {msg}", flush=True)


def download(url):
    log(f"downloading {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "ladxr-android-build"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return resp.read()


def cached_download(url, name, check):
    """Download url into the cache (once). check(data) raises if the data is not what we expect."""
    os.makedirs(CACHE_DIR, exist_ok=True)
    path = os.path.join(CACHE_DIR, name)
    if os.path.exists(path):
        with open(path, "rb") as f:
            data = f.read()
        try:
            check(data)
            return data
        except ValueError:
            log(f"cached {name} is invalid, downloading again")
    data = download(url)
    check(data)
    with open(path + ".tmp", "wb") as f:
        f.write(data)
    os.replace(path + ".tmp", path)
    return data


def npm_tarball(package, version):
    meta = json.loads(download(f"https://registry.npmjs.org/{package}/{version}"))
    dist = meta["dist"]
    algo, expected = dist["integrity"].split("-", 1)

    def check(data):
        actual = base64.b64encode(hashlib.new(algo, data).digest()).decode()
        if actual != expected:
            raise ValueError(f"integrity mismatch for {package}@{version}")

    data = cached_download(dist["tarball"], f"{package}-{version}.tgz", check)
    return tarfile.open(fileobj=io.BytesIO(data), mode="r:gz")


def extract_member(tar, name):
    f = tar.extractfile(f"package/{name}")
    if f is None:
        raise RuntimeError(f"{name} missing from npm package")
    return f.read()


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    mode = "w" if isinstance(data, str) else "wb"
    with open(path, mode, **({"encoding": "utf-8"} if mode == "w" else {})) as f:
        f.write(data)


def patch(path, old, new):
    """Replace text in a generated file, failing loudly if upstream changed it."""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    if old not in text:
        raise RuntimeError(f"{os.path.relpath(path, REPO_DIR)}: expected text not found: {old!r}")
    write(path, text.replace(old, new))


def bundle_pyodide(out, skip_packages):
    pyodide_dir = os.path.join(out, "pyodide")
    tar = npm_tarball("pyodide", PYODIDE_VERSION)
    for name in PYODIDE_CORE_FILES:
        write(os.path.join(pyodide_dir, name), extract_member(tar, name))

    if skip_packages:
        log("WARNING: not bundling Pyodide packages (Pillow); the app will not be able to randomize")
        return
    repodata = json.loads(extract_member(tar, "repodata.json"))
    packages = repodata["packages"]
    todo = list(PYODIDE_PACKAGES)
    done = set()
    while todo:
        name = todo.pop().lower()
        if name in done:
            continue
        done.add(name)
        info = packages[name]
        todo.extend(info.get("depends", []))
        file_name = info["file_name"]

        def check(data, info=info):
            if hashlib.sha256(data).hexdigest() != info["sha256"]:
                raise ValueError(f"sha256 mismatch for {info['file_name']}")

        write(os.path.join(pyodide_dir, file_name), cached_download(PYODIDE_CDN + file_name, file_name, check))


def build_ladxr_tarball(dest):
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with tarfile.open(dest, "w") as tar:
        for root, dirs, files in os.walk(REPO_DIR):
            dirs[:] = sorted(d for d in dirs if d not in TAR_EXCLUDE_DIRS)
            for name in sorted(files):
                if os.path.splitext(name)[1].lower() in TAR_EXCLUDE_EXT:
                    continue
                full = os.path.join(root, name)
                tar.add(full, arcname=os.path.relpath(full, REPO_DIR))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", default=DEFAULT_OUT, help="output directory")
    parser.add_argument("--skip-pyodide-packages", action="store_true",
                        help="don't bundle Pillow (testing only: generation will fail)")
    args = parser.parse_args()
    out = os.path.abspath(args.out)

    if os.path.exists(out):
        shutil.rmtree(out)
    shutil.copytree(WWW_DIR, out)
    shutil.copytree(OVERLAY_DIR, out, dirs_exist_ok=True)

    # The option list of the UI, always from the current settings.py (www/js/options.js can be out of date)
    log("generating js/options.js from settings.py")
    sys.path.insert(0, REPO_DIR)
    from settings import Settings
    with open(os.path.join(out, "js", "options.js"), "w") as f:
        f.write("var options =\n" + json.dumps(Settings().toJson(), indent=1) + "\n")

    # Graphics previews, referenced by the UI as LADXR/gfx/<name>.png
    gfx_out = os.path.join(out, "LADXR", "gfx")
    os.makedirs(gfx_out)
    for name in os.listdir(os.path.join(REPO_DIR, "gfx")):
        if name.endswith(".png"):
            shutil.copy(os.path.join(REPO_DIR, "gfx", name), gfx_out)

    # A plain .tar: Android's build tools decompress .gz assets and drop the extension.
    log("packing randomizer sources")
    build_ladxr_tarball(os.path.join(out, "js", "ladxr.tar"))

    bundle_pyodide(out, args.skip_pyodide_packages)

    minicss = extract_member(npm_tarball("mini.css", MINICSS_VERSION), "dist/mini-default.min.css")
    write(os.path.join(out, "css", "mini-default.min.css"), minicss)

    # Point the pages at the bundled copies and inject the Android bridge.
    pyodide_cdn_js = f"https://cdn.jsdelivr.net/pyodide/v{PYODIDE_VERSION}/full/pyodide.js"
    for worker in ("worker.js", "trackerWorker.js"):
        patch(os.path.join(out, "js", worker), f'importScripts("{pyodide_cdn_js}");', 'importScripts("../pyodide/pyodide.js");')
        patch(os.path.join(out, "js", worker), "await loadPyodide()", 'await loadPyodide({indexURL: "/pyodide/"})')
        patch(os.path.join(out, "js", worker), 'fetch("ladxr.tar.gz")).arrayBuffer(), "gztar"', 'fetch("ladxr.tar")).arrayBuffer(), "tar"')
    patch(os.path.join(out, "gfx2bin.html"), 'fetch("js/ladxr.tar.gz")).arrayBuffer(), "gztar"', 'fetch("js/ladxr.tar")).arrayBuffer(), "tar"')
    for name in sorted(os.listdir(out)):
        if not name.endswith(".html"):
            continue
        path = os.path.join(out, name)
        with open(path, encoding="utf-8") as f:
            text = f.read()
        text = text.replace(MINICSS_CDN_URL, "css/mini-default.min.css")
        text = text.replace(pyodide_cdn_js, "pyodide/pyodide.js")
        if "<head>" not in text:
            raise RuntimeError(f"{name}: no <head> to inject the Android bridge into")
        text = text.replace("<head>", '<head>\n<script src="js/android-bridge.js"></script>', 1)
        write(path, text)
        if "cdn.jsdelivr.net" in text or "cdnjs.cloudflare.com" in text:
            log(f"WARNING: {name} still references a CDN")

    total = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(out) for f in fs)
    log(f"assets ready in {os.path.relpath(out, REPO_DIR)} ({total / 1e6:.1f} MB)")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # make Gradle show a readable error
        print(f"[prepare_assets] ERROR: {e}", file=sys.stderr)
        sys.exit(1)
