"""Get links from Chrome and hand each file off to aria2c."""
from collections import deque
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import msvcrt
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import secrets
import threading
import time

ROOT = Path(__file__).resolve().parent
ARIA = ROOT.parent / "aria2c.exe"
GIB = 1024 ** 3
DIRECT = re.compile(
    r"""https://(?:[a-z0-9-]+\.)?fuckingfast\.co/dl/[a-zA-Z0-9_~.+=%/?&-]+""", re.I
)


# Keep the port, /mhw route and #mhw- prefix so the original extension still works.
ADDRESS = ("127.0.0.1", 37821)


class LocalServer(ThreadingHTTPServer):
    allow_reuse_address = False
    allow_reuse_port = False

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class Bridge(BaseHTTPRequestHandler):
    """Only accept the link for the part we're waiting for."""
    def log_message(self, *args):
        pass

    def do_POST(self):
        origin = self.headers.get("Origin", "")
        if (self.path != "/mhw" or self.headers.get("Host") != "%s:%d" % ADDRESS
                or not re.fullmatch("chrome-extension://[a-p]{32}", origin)
                or self.headers.get_content_type() != "application/json"):
            self.send_error(403)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 8192:
                raise ValueError()
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError()
        except (ValueError, OSError):
            self.send_error(400)
            return
        app = self.server.app
        with app.lock:
            result = {"status": "idle"}
            if app.page and data.get("session") == app.session:
                result = {"status": "busy"}
                if app.waiting:
                    result = {"status": "next", "page": app.page, "id": app.number}
                    if data.get("page") == app.page and data.get("id") == app.number:
                        app.connected.set()
                        phase = data.get("phase")
                        if isinstance(phase, str) and phase != app.phase:
                            app.phase = phase
                            note = {
                                "challenge": "Finish the check in Chrome, then refresh the tab.",
                                "request": "Getting the download link.",
                                "timeout": "No reply from the server after 20 seconds.",
                                "network": "Couldn't reach the server. Check your connection.",
                                "no-button": "Still waiting for the download button. Check Chrome.",
                                "no-link": "The server didn't send a download link.",
                                "redirect": "Couldn't read the redirect URL.",
                            }.get(phase)
                            if re.fullmatch("http-[0-9]{3}", phase):
                                note = "The server returned HTTP " + phase[-3:] + "."
                            if note:
                                print("[CHROME] " + note, flush=True)
                        link = data.get("link")
                        if isinstance(link, str) and DIRECT.fullmatch(link):
                            app.link = link
                            app.waiting = False
                            result = {"status": "accepted", "test": app.test}
                            app.ready.set()
        body = json.dumps(result).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class Browser:
    def __init__(self):
        self.session = secrets.token_hex(16)
        self.lock = threading.Lock()
        self.ready = threading.Event()
        self.connected = threading.Event()
        self.page = self.link = None
        self.number = 0
        self.waiting = False
        self.test = False
        self.phase = None

    def open_page(self):
        os.startfile(self.page + "#mhw-" + self.session)

    def resolve(self, page):
        with self.lock:
            self.page = page
            self.phase = None
            self.number += 1
            self.link = None
            self.ready.clear()
            self.connected.clear()
            self.waiting = True
        print("[WAITING] Check Chrome and finish any verification prompts.")
        if self.number == 1:
            self.open_page()
        start = time.monotonic()
        announced = False
        while not self.ready.wait(0.5):
            if self.connected.is_set() and not announced:
                announced = True
                print("[CONNECTED] Getting the link. No need to click Download.")
            seconds = time.monotonic() - start
            if seconds >= (75 if announced else 25):
                if not announced:
                    print("[NOT CONNECTED] Check that the extension is on and the tab is still open.")
                    print("Just installed it? Refresh the file tab once.")
                else:
                    print("[WAITING] Still no direct link from the page.")
                print("Enter = keep waiting | B = reopen tab | Q = quit")
                while not self.ready.wait(.25):
                    if not msvcrt.kbhit():
                        continue
                    key = msvcrt.getwch().lower()
                    if key == "q":
                        raise KeyboardInterrupt
                    if key == "b":
                        self.open_page()
                        announced = False
                        self.connected.clear()
                    elif key != "\r":
                        continue
                    break
                start = time.monotonic()
        return self.link


@contextmanager
def browser():
    app = Browser()
    notified = False
    while True:
        try:
            server = LocalServer(ADDRESS, Bridge)
            break
        except OSError as err:
            if err.errno not in (10048, 10013, 98) and getattr(err, "winerror", None) not in (10048, 10013):
                raise
            if not notified:
                print("[QUEUED] Port 37821 is busy. If another queue is running, leave this window open.")
                print("We'll start when the port is free. Press Ctrl+C to stop waiting.")
                notified = True
            time.sleep(4)
    with server:
        server.app = app
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield app
        finally:
            server.shutdown()


def valid_file(path, name):
    with path.open("rb") as stream:
        header = stream.read(512)
    start = header.removeprefix(b"\xef\xbb\xbf").lstrip().lower()
    if not header or start.startswith((b"<!doctype", b"<html", b"<head", b"<script", b"<body")):
        return False
    kind = name.lower()
    if kind.endswith(".bin"):
        # BIN files don't share a magic number. Only screen out empty files and HTML.
        return True
    if kind.endswith(".rar"):
        return header.startswith((b"Rar!\x1a\x07\x00", b"Rar!\x1a\x07\x01\x00"))
    volume = re.search(r"\.(?:7z|zip)\.(\d+)$", kind)
    if volume and int(volume[1]) > 1:
        # Only the first chunk of a split ZIP or 7z file has the archive header.
        return True
    if re.search(r"\.7z(?:\.\d+)?$", kind):
        return header.startswith(b"7z\xbc\xaf\x27\x1c")
    return header.startswith((b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08"))


def download(url, page, target, quiet=False):
    # Keep the .partial suffix until the download passes a quick format check.
    temp = Path(str(target) + ".partial")
    control = temp.with_suffix(".partial.aria2")
    # This host can send the whole tail of a file for a short range request. Use one connection per file.
    args = [str(ARIA), "--no-conf=true", "--continue=true", "--auto-file-renaming=false",
            "--allow-overwrite=false", "--file-allocation=none", "--max-tries=4",
            "--retry-wait=5", "--connect-timeout=20", "--timeout=40", "--auto-save-interval=5",
            "--max-connection-per-server=1", "--split=1",
            "--summary-interval=15", "--console-log-level=warn", "--download-result=hide",
            "--follow-torrent=false", "--follow-metalink=false",
            "--referer=" + page, "--dir=" + str(target.parent), "--out=" + temp.name, url]
    if quiet:
        # Keep parallel downloads from talking over each other in the terminal.
        args.insert(1, "--quiet=true")
    print("[DOWNLOADING] " + target.name, flush=True)
    code = subprocess.run(args).returncode
    if code == 9:
        raise RuntimeError("You're out of disk space.")
    if code or control.exists() or not temp.is_file():
        raise ValueError(f"Download stopped (aria2c exit code {code}).")
    if not valid_file(temp, target.name):
        # Set bad responses aside so we don't resume an HTML page as an archive.
        rejected = temp.with_name(temp.name + f".rejected-{time.time_ns()}.txt")
        temp.rename(rejected)
        raise ValueError("Unexpected file format. Saved the response as " + rejected.name)
    temp.rename(target)


def part_size(target):
    for path in (Path(str(target) + ".partial"), target):
        try:
            return path.stat().st_size
        except FileNotFoundError:
            pass
    return 0


@contextmanager
def progress(items, out):
    """Estimate total speed from how much the files grow on disk."""
    paths = [out / name for name, _ in items]
    initial = sum(map(part_size, paths))
    start = time.monotonic()
    stop = threading.Event()

    def report():
        last_bytes, last_time = initial, start
        while not stop.wait(10):
            current = sum(map(part_size, paths))
            now = time.monotonic()
            recent = max(0, current - last_bytes) / (now - last_time) / 2**20
            average = max(0, current - initial) / (now - start) / 2**20
            print(f"[TOTAL] ~{recent:.1f} MiB/s over the last 10 seconds | "
                  f"session average ~{average:.1f} MiB/s", flush=True)
            last_bytes, last_time = current, now

    thread = threading.Thread(target=report, daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join()


def transfer(tab, items, parallel, out):
    # Only the main thread talks to Chrome. Wait for a free slot
    # before asking for the next link so it stays fresh.
    pending = deque((i, name, page, 1) for i, (name, page) in enumerate(items, 1))
    active = {}
    failed = []
    consecutive = finished = 0
    print(f"Using {parallel} download slot{'s' if parallel != 1 else ''}. You can minimize Chrome.")
    with progress(items, out), ThreadPoolExecutor(max_workers=parallel) as pool:
        while pending or active:
            if pending and len(active) < parallel and not any(f.done() for f in active):
                if shutil.disk_usage(out).free < 2 * GIB:
                    raise RuntimeError("Less than 2 GiB left. Free up some space and try again.")
                i, name, page, attempt = pending.popleft()
                print(f"\n[{i}/{len(items)}] {name} (try {attempt})", flush=True)
                url = tab.resolve(page)
                future = pool.submit(download, url, page, out / name, parallel > 1)
                active[future] = (i, name, page, attempt)
                continue
            done, _ = wait(active, timeout=0.5, return_when=FIRST_COMPLETED)
            for future in done:
                i, name, page, attempt = active.pop(future)
                try:
                    future.result()
                except ValueError as err:
                    print(f"[FAILED] {name} - {err}")
                    if attempt == 1:
                        print("Trying again with a fresh link in 5 seconds.")
                        time.sleep(5)
                        pending.appendleft((i, name, page, 2))
                        continue
                    failed.append(name)
                    consecutive += 1
                    with (out / "failures.log").open("a", encoding="utf-8") as f:
                        print(time.strftime("%Y-%m-%d %H:%M:%S"), name, err, file=f)
                    if consecutive >= 3:
                        raise RuntimeError("Three parts failed in a row. Check failures.log before trying again.")
                else:
                    consecutive = 0
                    finished += 1
                    print(f"[DONE {finished}/{len(items)}] {name}", flush=True)
    if failed:
        print(f"{len(failed)} {'files' if len(failed) != 1 else 'file'} left. Check failures.log, then run it again to resume.")
        return 1
    print("All done. You've got every part you picked.")
    return 0
