# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Small JSON server shared by the public site and the administrator panel."""
import gzip
from dataclasses import dataclass
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import CookieError, SimpleCookie
import json
from pathlib import Path
import sys
import traceback

from store import Refuse

HERE = Path(__file__).resolve().parent
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".png": "image/png", ".jpg": "image/jpeg", ".ico": "image/x-icon",
         ".webp": "image/webp", ".json": "application/json; charset=utf-8"}
POLICY = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; "
          "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


def load(*folders):
    """Read the published files once. A request can only name one of these."""
    files = {}
    for folder in folders:
        for path in sorted(Path(folder).rglob("*")):
            if path.is_file() and path.suffix in TYPES:
                files["/" + path.relative_to(folder).as_posix()] = TYPES[path.suffix], path.read_bytes()
    files["/"] = files["/index.html"]
    return files


def field(body, name, kind):
    value = body.get(name)
    # JSON true is an int in Python.
    if type(value) is not kind or kind is str and len(value) > 200:
        raise Refuse("bad_request")
    return value


@dataclass(frozen=True)
class Attachment:
    filename: str
    data: bytes


class Page(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version, sys_version = "CHM", ""
    timeout = 20
    files = {}
    largest = 8192

    def get(self, path):
        raise NotImplementedError

    def post(self, path, body):
        raise NotImplementedError

    def allowed_host(self):
        return True

    def cookie(self, name):
        try:
            jar = SimpleCookie(self.headers.get("Cookie", ""))
        except CookieError:
            return None
        return jar[name].value if name in jar else None

    def reply(self, status, kind, data, cookies=(), cache="no-store", **headers):
        self.send_response(status)
        if status != 304:
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", cache)
        # Only a page can load or link anything. The many small answers go without these.
        if kind != TYPES[".json"]:
            self.send_header("Content-Security-Policy", POLICY)
            self.send_header("Referrer-Policy", "no-referrer")
        for name, value in headers.items():
            self.send_header(name, value)
        if self.close_connection:
            self.send_header("Connection", "close")
        for value in cookies:
            self.send_header("Set-Cookie", value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def answer(self, status, value, cookies=()):
        data, packed = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), {}
        # A whole live map is large. Nothing this long echoes a request next to a secret.
        if len(data) > 8192 and "gzip" in self.headers.get("Accept-Encoding", ""):
            data, packed = gzip.compress(data, 4), {"Content-Encoding": "gzip"}
        if self.command != "GET" or status != 200 or cookies or not self.repeats():
            return self.reply(status, TYPES[".json"], data, cookies, **packed)
        # An open page asks for the same thing again and again. Say so when nothing has changed.
        mark = '"' + sha256(data).hexdigest()[:20] + '"'
        if mark in self.headers.get("If-None-Match", ""):
            return self.reply(304, TYPES[".json"], b"", cache="private, no-cache", ETag=mark)
        self.reply(status, TYPES[".json"], data, cache="private, no-cache", ETag=mark, **packed)

    def repeats(self):
        """Whether this address is asked again. The live map's addresses all differ, so nobody should keep them."""
        return not self.path.startswith("/api/live")

    def _run(self, work):
        try:
            if not self.allowed_host():
                raise Refuse("bad_request", 403)
            result = work()
            if isinstance(result, Attachment):
                return self.reply(200, "application/octet-stream", result.data,
                                  **{"Content-Disposition": f'attachment; filename="{result.filename}"'})
            value, cookies = result if isinstance(result, tuple) else (result, ())
            self.answer(200, value if value is not None else {}, cookies)
        except Refuse as refusal:
            self.answer(refusal.status, dict(error=refusal.code, **refusal.info))
        except (ConnectionError, TimeoutError):
            self.close_connection = True
        except Exception:
            traceback.print_exc()
            self.close_connection = True
            self.answer(500, dict(error="server"))

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path.startswith("/api/"):
            return self._run(lambda: self.get(path[5:]))
        if not self.allowed_host() or path not in self.files:
            return self.reply(404, "text/plain; charset=utf-8", b"Not found")
        kind, data = self.files[path]
        self.reply(200, kind, data, cache="max-age=86400" if kind.startswith("image/") else "no-cache")

    do_HEAD = do_GET

    def do_POST(self):
        # An unread body must not be parsed as the connection's next request.
        reuse, self.close_connection = self.close_connection, True

        def work():
            # Another website can make a browser send a form here, but it
            # cannot fake Origin or send JSON without permission.
            origin, host = self.headers.get("Origin"), self.headers.get("Host")
            kind = self.headers.get("Content-Type", "").split(";")[0].strip()
            if not host or origin not in ("http://" + host, "https://" + host) or kind != "application/json":
                raise Refuse("bad_request", 403)
            length = self.headers.get("Content-Length", "")
            if not (length.isascii() and length.isdigit()) or int(length) > self.largest:
                raise Refuse("bad_request", 413)
            try:
                data = self.rfile.read(int(length))
                self.close_connection = reuse
                body = json.loads(data)
            except (ValueError, RecursionError):
                raise Refuse("bad_request") from None
            if not self.path.startswith("/api/") or not isinstance(body, dict):
                raise Refuse("bad_request")
            return self.post(self.path[5:], body)
        self._run(work)

    def log_message(self, *args):
        pass


def serve(page, port):
    class Server(ThreadingHTTPServer):
        daemon_threads = True
        request_queue_size = 64

        def handle_error(self, request, address):
            if not isinstance(sys.exception(), (ConnectionError, TimeoutError)):
                traceback.print_exc()

    return Server(("127.0.0.1", port), page)
