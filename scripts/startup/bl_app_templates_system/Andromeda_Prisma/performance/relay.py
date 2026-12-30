#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Isolated loopback stage. Media stays in the browser. Only validated numeric poses reach Blender."""

import argparse
import contextlib
import hashlib
import json
import secrets
import shutil
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

if __package__:
    from . import motion
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import motion

ROOT = Path(__file__).resolve().parents[1]
STAGE = ROOT / "stage"
MIME = {
    ".js": "text/javascript",
    ".mjs": "text/javascript",
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".wasm": "application/wasm",
    ".json": "application/json",
    ".task": "application/octet-stream",
    ".glb": "model/gltf-binary",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".woff2": "font/woff2",
}
CSP = (
    "default-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'; "
    "script-src 'self' 'wasm-unsafe-eval'; style-src 'self'; worker-src 'self'; connect-src 'self' blob:; "
    "img-src 'self' blob: data:; media-src blob: 'self'; font-src 'self'; object-src 'none'"
)


def assets():
    data = {}
    for name in (
        "index.html",
        "stage.css",
        "Lira.glb",
        "manrope.woff2",
        "bind.json",
        "channels.json",
        "viewer.mjs",
        "studio.mjs",
        "demo.mjs",
        "tracking.mjs",
        "film.mjs",
        "feed.mjs",
        "worker.mjs",
        "icons.mjs",
    ):
        path = STAGE / name
        if path.is_symlink() or not path.is_file():
            raise ValueError("Archivo de Actuación no válido.")
        data["/" + name] = path
    manifest = json.loads((STAGE / "integrity.json").read_text("utf-8"))
    for key, value in manifest.items():
        path = STAGE / "vendor" / key
        if not path.is_relative_to(STAGE) or not path.resolve().is_relative_to(STAGE):
            raise ValueError("Ruta de recurso no válida.")
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != value:
            raise ValueError("Faltan recursos de Actuación. Ejecuta python tools/prepare_stage.py.")
        if path.suffix in MIME:
            data["/vendor/" + key] = path
    data["/"] = data["/index.html"]
    data["/prisma.svg"] = ROOT / "art/prisma.svg"
    return data


class Stage(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 12

    def __init__(self, bridge=False, port=0):
        self.files = assets()
        self.secret = secrets.token_urlsafe(32)
        self.bridge = bridge
        self.live = False
        self.lock = threading.Lock()
        super().__init__(("127.0.0.1", port), Handler)
        self.host = "127.0.0.1:" + str(self.server_port)
        self.origin = "http://" + self.host

    def emit(self, kind, obj):
        if not self.bridge:
            return False
        with self.lock:
            packet = json.dumps(obj, allow_nan=False, ensure_ascii=True, separators=(",", ":")).encode()
            if len(packet) > motion.LIMIT:
                return False
            rest = memoryview(kind + packet + b"\n")
            while rest:
                written = sys.stdout.buffer.write(rest)
                if not written:
                    raise BrokenPipeError
                rest = rest[written:]
            sys.stdout.buffer.flush()
        return True

    def listen(self):
        for line in sys.stdin.buffer:
            self.live = line.strip() == b"1"
        self.shutdown()

    def handle_error(self, *args):
        # Browser navigations can cancel large asset requests at any point.
        pass


class Handler(BaseHTTPRequestHandler):
    server_version = "Prisma"
    sys_version = ""

    def setup(self):
        self.request.settimeout(12)
        super().setup()

    def log_message(self, *args):
        pass

    def common(self, code, length, kind="application/json"):
        self.send_response(code)
        self.send_header("Content-Length", str(length))
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header(
            "Permissions-Policy", "camera=(self), microphone=(), geolocation=(), display-capture=()"
        )
        self.end_headers()

    def answer(self, code, **doc):
        data = json.dumps(doc, separators=(",", ":")).encode()
        self.common(code, len(data))
        self.wfile.write(data)

    def local(self):
        return self.headers.get_all("Host") == [self.server.host] and self.headers.get(
            "Sec-Fetch-Site", "none"
        ) in ("none", "same-origin")

    def connected(self):
        return self.server.bridge and secrets.compare_digest(
            self.headers.get("Authorization", "").encode("utf8"), ("Bearer " + self.server.secret).encode()
        )

    def do_GET(self):
        if not self.local():
            return self.answer(403)
        if self.path == "/session":
            return self.answer(200, blend=self.connected(), live=self.connected() and self.server.live)
        path = self.server.files.get(self.path)
        if not path:
            return self.answer(404)
        self.common(200, path.stat().st_size, MIME[path.suffix])
        with path.open("rb") as stream:
            shutil.copyfileobj(stream, self.wfile)

    def do_POST(self):
        if not (
            self.local() and self.connected() and self.headers.get_all("Origin") == [self.server.origin]
        ):
            return self.answer(403)
        if self.path not in ("/motion", "/pose") or (self.path == "/pose" and not self.server.live):
            return self.answer(403)
        if self.headers.get("Content-Type") != "application/json" or self.headers.get("Transfer-Encoding"):
            return self.answer(415)
        limit = motion.LIMIT if self.path == "/motion" else 16384
        try:
            total = int(self.headers.get("Content-Length", "0"))
            if not 0 < total <= limit:
                return self.answer(413)
            data = self.rfile.read(total)
            if len(data) != total:
                return self.answer(400)
            raw = json.loads(data.decode("utf-8"), object_pairs_hook=motion.unique)
            if self.path == "/motion":
                ok = self.server.emit(b"T", motion.clip(raw))
            else:
                ok = self.server.emit(b"P", motion.sample(raw))
            return self.answer(202 if ok else 413, ok=ok)
        except (ValueError, RecursionError, UnicodeError):
            return self.answer(422)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bridge", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--open", action="store_true")
    args = parser.parse_args()
    with Stage(args.bridge, args.port) as server:
        if args.bridge:
            server.emit(b"R", {"port": server.server_port, "secret": server.secret})
            threading.Thread(target=server.listen, daemon=True).start()
        else:
            print("Prisma · Actuación", server.origin, flush=True)
            if args.open:
                import webbrowser

                webbrowser.open_new_tab(server.origin)
        with contextlib.suppress(KeyboardInterrupt):
            server.serve_forever(poll_interval=0.2)


if __name__ == "__main__":
    main()
