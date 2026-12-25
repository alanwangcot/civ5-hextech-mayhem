"""Build an offline HTML observer or follow one local CHM development game's log."""
from argparse import ArgumentParser
from base64 import b64encode
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json
import os
import re
import webbrowser

from catalog import catalogs
from example import example
from icons import Icons

HERE = Path(__file__).resolve().parent


def civ_home():
    docs = Path.home() / "Documents"
    if os.name == "nt":
        import ctypes
        buf = ctypes.create_unicode_buffer(260)
        if not ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf):
            docs = Path(buf.value)
    return docs / "My Games" / "Sid Meier's Civilization 5"


def install():
    roots = [Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")) / "Steam"]
    if os.name == "nt":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
                roots.insert(0, Path(winreg.QueryValueEx(key, "SteamPath")[0]))
        except OSError:
            pass
    for root in roots[:]:
        cfg = root / "steamapps/libraryfolders.vdf"
        if cfg.is_file():
            roots.extend(Path(s.replace("\\\\", "\\")) for s in
                         re.findall(r'"path"\s+"([^"]+)"', cfg.read_text(encoding="utf-8-sig")))
    for root in roots:
        folder = root / "steamapps/common/Sid Meier's Civilization V"
        if (folder / "Assets/DLC/Expansion2").is_dir():
            return folder
    return None


def render(game, db, cache, embed):
    data = catalogs(db.resolve(), game)
    demo = example(db)
    bundle = {}
    if embed:
        atlas = Icons(game, db, cache)
        keys = {**data["en"], "backdrop": ["notredame", "terracottaarmy"], "yield": (
            "science gold faith food production culture city strength ranged damage population greatperson happiness"
        ).split()}
        for kind, ids in keys.items():
            if kind in ("eras", "cities", "leaders"):
                continue
            for key in ids:
                png = atlas.get(kind, key)
                if png:
                    bundle[kind+"/"+key] = "data:image/png;base64," + b64encode(png).decode("ascii")
    doc = (HERE / "index.html").read_text(encoding="utf8")
    js = "\n".join((HERE / file).read_text(encoding="utf8") for file in ("language.js", "battle.js", "app.js"))
    css = "\n".join((HERE / file).read_text(encoding="utf8") for file in ("style.css", "battle.css"))
    data = json.dumps({"catalogs": data, "demo": demo, "art": bundle},
                      ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    return doc.replace("/*STYLE*/", css).replace("/*DATA*/", data).replace("/*APP*/", js).encode("utf8")


def serve(game, db, cache, log, port, launch):
    from feed import Feed
    feed = Feed(log)
    icons = Icons(game, db, cache)
    page = render(game, db, cache, False)

    class LocalHandler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            # Never expose the log or a directory listing to another origin.
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                return self.send_error(403)
            if self.headers.get("Sec-Fetch-Site") == "cross-site":
                return self.send_error(403)
            path = self.path.partition("?")[0]
            if path == "/":
                return self.send_bytes("text/html; charset=utf-8", page)
            if path == "/feed":
                current = feed.poll()
                etag = '"%d"' % current["revision"]
                if self.headers.get("If-None-Match") == etag:
                    self.send_response(304)
                    self.end_headers()
                    return
                payload = json.dumps(current, ensure_ascii=False, separators=(",", ":")).encode("utf8")
                return self.send_bytes("application/json", payload, etag)
            match = re.fullmatch(r"/art/([a-z]+)/([a-z0-9]+)", path)
            if match:
                raw = icons.get(*match.groups())
                if raw:
                    return self.send_bytes("image/png", raw)
            self.send_error(404)

        def send_bytes(self, kind, body, tag=None):
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header("Cache-Control", "private, max-age=3600" if kind=="image/png" else "no-store")
            if tag:
                self.send_header("ETag", tag)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            try:
                self.wfile.write(body)
            except (ConnectionResetError, BrokenPipeError):
                pass

    with ThreadingHTTPServer(("127.0.0.1", port), LocalHandler) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print(f"CHM Observer   {url}\nWatching {log}\nClose this window to stop.", flush=True)
        if launch:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--game", type=Path, default=install())
    parser.add_argument("--db", type=Path, default=civ_home() / "cache/Civ5DebugDatabase.db")
    parser.add_argument("--log", type=Path, default=civ_home() / "Logs/CHMSpectator.jsonl")
    parser.add_argument("--cache", type=Path, default=Path(os.getenv("LOCALAPPDATA", Path.home())) / "CHMObserver/Icons")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--export", type=Path, help="Make a private, single-file HTML copy with your game art")
    args = parser.parse_args()
    if not args.game or not (args.game/"Assets").is_dir():
        parser.error("Civ V not found. Supply --game with the path to your game folder.")
    if not args.db.is_file():
        parser.error("Run Civ V with the mod once to create its cached database, or specify --db.")
    if args.export:
        args.export.parent.mkdir(exist_ok=True, parents=True)
        args.export.write_bytes(render(args.game, args.db.resolve(), args.cache, True))
        print(args.export)
    else:
        serve(args.game, args.db.resolve(), args.cache, args.log, args.port, not args.no_browser)


if __name__ == "__main__":
    main()
