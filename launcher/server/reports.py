"""Receive CHM diagnostic bundles from the local HTTP reverse proxy."""

import argparse
import io
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
import tempfile
import time
import zipfile


MAX_BYTES = 5 * 1024 * 1024
REPORT_FILES = {"report.json", "Lua.log", "Database.log", "xml.log", "Localization.log",
                "net_message_debug.log", "crash.mdmp"}
REPORT_ID = re.compile(r"[0-9a-f]{32}")
# Reports from the dev edition of the launcher are kept apart, in a dev subfolder.
ROUTES = {"/chm/v1/reports": "", "/chm-dev/v1/reports": "dev"}


def read_report_id(body):
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        files = archive.infolist()
        names = {entry.filename for entry in files}
        if len(names) != len(files) or "report.json" not in names or names - REPORT_FILES:
            raise ValueError("Unexpected report files")
        if any(entry.file_size > (4 if entry.filename == "crash.mdmp" else 1) * 1024 * 1024
               for entry in files):
            raise ValueError("Report entry too large")
        if archive.getinfo("report.json").file_size > 64 * 1024:
            raise ValueError("Report metadata too large")
        report = json.loads(archive.read("report.json"))
        report_id = report.get("reportId") if isinstance(report, dict) else None
        if not isinstance(report_id, str) or not REPORT_ID.fullmatch(report_id):
            raise ValueError("Invalid report ID")
        return report_id


class Reports(ThreadingHTTPServer):
    def __init__(self, bind, directory):
        self.directory = directory
        self.next_cleanup = 0
        for folder in ROUTES.values():
            (directory / folder).mkdir(mode=0o700, parents=True, exist_ok=True)
        super().__init__(bind, Handler)

    def service_actions(self):
        now = time.time()
        if now < self.next_cleanup:
            return
        self.next_cleanup = now + 3600
        for folder in ROUTES.values():
            for file in (self.directory / folder).glob("*.zip"):
                try:
                    if REPORT_ID.fullmatch(file.stem) and now - file.stat().st_mtime > 30 * 86400:
                        file.unlink()
                except FileNotFoundError:
                    pass

    def save(self, folder, report_id, body):
        directory = self.directory / folder
        with tempfile.NamedTemporaryFile(dir=directory, delete=False) as temp:
            staged = Path(temp.name)
        try:
            staged.write_bytes(body)
            os.link(staged, directory / f"{report_id}.zip")
        except FileExistsError:
            pass
        finally:
            staged.unlink()


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        folder = ROUTES.get(self.path)
        if folder is None:
            self.send_error(404)
            return
        if self.headers.get_content_type() != "application/zip":
            self.send_error(415)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.send_error(400)
            return
        if size <= 0 or size > MAX_BYTES:
            self.send_error(413)
            return
        self.connection.settimeout(15)
        try:
            body = self.rfile.read(size)
            if len(body) != size:
                raise ValueError("Incomplete request")
            report_id = read_report_id(body)
        except (ValueError, zipfile.BadZipFile, NotImplementedError, OSError, RuntimeError):
            self.send_error(400)
            return
        try:
            self.server.save(folder, report_id, body)
        except OSError:
            self.send_error(503)
            return
        receipt = json.dumps({"reportId": report_id}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(receipt)))
        self.end_headers()
        self.wfile.write(receipt)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--port", type=int, default=8087)
    args = parser.parse_args()
    with Reports(("127.0.0.1", args.port), args.directory) as server:
        server.serve_forever()
