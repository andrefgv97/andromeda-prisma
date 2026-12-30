# SPDX-License-Identifier: GPL-3.0-or-later
"""Private local MCP endpoint. The UI timer services it; bpy is never used on worker threads."""

import contextlib
import hmac
import json
import os
import secrets
import socket
import stat
import time
from pathlib import Path

from .protocol import Session
from .schema import MAX_MESSAGE, Invalid, loads

MAX_PEERS = 8
MAX_BUFFER = MAX_MESSAGE * 2


def home():
    return Path(os.environ.get("PRISMA_HOME") or Path.home() / ".andromeda-prisma").expanduser().absolute()


def private_directory(path):
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.is_symlink() or not path.is_dir():
        raise Invalid("Se necesita un directorio local y privado.")
    if os.name == "posix":
        attrs = path.stat()
        if attrs.st_uid != os.getuid() or (attrs.st_mode & 0o077):
            raise Invalid("La carpeta de Prisma debe ser privada (modo 700).")


def owner_lock(folder):
    path = folder / "mcp.lock"
    if path.is_symlink():
        raise Invalid("Bloqueo no válido.")
    fd = os.open(path, os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        os.close(fd)
        raise Invalid("Otra ventana de Prisma ya comparte la escena.") from exc
    return fd


class Peer:
    def __init__(self, sock, inbox):
        self.socket = sock
        self.socket.setblocking(False)
        self.session = Session(inbox)
        self.incoming = bytearray()
        self.out = bytearray()
        self.verified = False
        self.since = time.monotonic()
        self.credits = 40.0

    def send(self, data):
        if data is None:
            return
        encoded = json.dumps(data, separators=(",", ":"), allow_nan=False).encode()
        if len(encoded) > MAX_MESSAGE:
            encoded = json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": data.get("id"),
                    "error": {"code": -32603, "message": "Response too large; request a smaller page"},
                }
            ).encode()
        self.out.extend(encoded + b"\n")
        if len(self.out) > MAX_BUFFER:
            raise Invalid("Demasiadas respuestas en espera.")

    def handle(self, key):
        now = time.monotonic()
        if not self.verified and now - self.since > 5:
            raise Invalid("Autenticación vencida.")
        if self.out:
            with contextlib.suppress(BlockingIOError):
                del self.out[: self.socket.send(self.out)]
        with contextlib.suppress(BlockingIOError):
            chunk = self.socket.recv(65536 if self.verified else 2048)
            if not chunk:
                raise EOFError
            self.incoming.extend(chunk)
        if len(self.incoming) > (MAX_BUFFER if self.verified else 2048):
            raise Invalid("Límite de entrada.")
        if self.verified:
            self.credits = min(40.0, self.credits + max(0.0, now - self.since) * 12)
            self.since = now
        # Per-peer work and outgoing pressure are bounded to keep the UI responsive.
        for _ in range(4):
            if self.credits < 1 or len(self.out) > MAX_MESSAGE:
                return
            end = self.incoming.find(b"\n")
            if end < 0:
                if len(self.incoming) > MAX_MESSAGE:
                    raise Invalid("Mensaje demasiado grande.")
                return
            if end > MAX_MESSAGE:
                raise Invalid("Mensaje demasiado grande.")
            line = bytes(self.incoming[:end])
            del self.incoming[: end + 1]
            self.credits -= 1
            try:
                data = loads(line.decode("utf8"))
            except (Invalid, UnicodeError):
                if not self.verified:
                    raise Invalid("Autenticación no válida.") from None
                self.send(
                    {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
                )
                continue
            if not self.verified:
                token = data.get("llave") if isinstance(data, dict) else None
                if not isinstance(token, str) or not hmac.compare_digest(token.encode(), key.encode()):
                    raise Invalid("Sesión no autorizada.")
                self.verified = True
                self.send({"ok": True})
            else:
                self.send(self.session.process(data))


class Server:
    def __init__(self, inbox):
        self.inbox = inbox
        self.socket = None
        self.peers = []
        self.folder = None
        self._lock = None
        self._key = None
        self._address = None

    @property
    def enabled(self):
        return self.socket is not None

    @property
    def clients(self):
        return [p.session.client for p in self.peers if p.verified and p.session.client]

    def start(self):
        if self.enabled:
            return
        base = home()
        private_directory(base)
        folder = base / "mcp"
        private_directory(folder)
        self.folder = folder
        self._lock = owner_lock(folder)
        tmp = folder / ("." + secrets.token_hex(12) + ".tmp")
        try:
            self._key = secrets.token_hex(32)
            unix = folder / "prisma.sock"
            if os.name == "posix" and len(os.fsencode(unix)) < 100:
                if unix.exists():
                    if not stat.S_ISSOCK(unix.lstat().st_mode):
                        raise Invalid("Ya existe un archivo en la ruta del socket.")
                    unix.unlink()
                self.socket = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                self.socket.bind(str(unix))
                self._address = str(unix)
                unix.chmod(0o600)
            else:
                self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                self.socket.bind(("127.0.0.1", 0))
                self._address = {"host": "127.0.0.1", "port": self.socket.getsockname()[1]}
            self.socket.listen(MAX_PEERS)
            self.socket.setblocking(False)
            with os.fdopen(
                os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf8"
            ) as f:
                json.dump({"llave": self._key, "direccion": self._address}, f)
            os.replace(tmp, folder / "llave.json")
        except Exception:
            self.stop()
            raise
        finally:
            with contextlib.suppress(OSError):
                tmp.unlink()

    def tick(self):
        if not self.enabled:
            return
        with contextlib.suppress(BlockingIOError):
            for _ in range(2):
                conn, _ = self.socket.accept()
                if len(self.peers) >= MAX_PEERS:
                    conn.close()
                else:
                    self.peers.append(Peer(conn, self.inbox))
        for peer in self.peers[:]:
            try:
                peer.handle(self._key)
            except (OSError, ValueError, EOFError, TypeError, RecursionError):
                peer.socket.close()
                self.peers.remove(peer)

    def stop(self):
        for peer in self.peers:
            peer.socket.close()
        self.peers.clear()
        if self.socket:
            self.socket.close()
            self.socket = None
        if self._lock is not None:
            with contextlib.suppress(OSError):
                (self.folder / "llave.json").unlink()
            if isinstance(self._address, str):
                with contextlib.suppress(OSError):
                    Path(self._address).unlink()
            os.close(self._lock)
            self._lock = None
        self._address = self._key = None
