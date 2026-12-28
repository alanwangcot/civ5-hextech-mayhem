"""Build an offline HTML observer or follow one local CHM development game's log."""
from argparse import ArgumentParser
from base64 import b64encode
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json
import os
import re
import webbrowser

from catalog import catalogs, map_catalog
from urllib.parse import parse_qs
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


def render(game, db, cache, embed, replay=None):
    data = catalogs(db.resolve(), game)
    maps = map_catalog(db.resolve(), game)
    demo = example(db)
    bundle = {}
    if embed:
        atlas = Icons(game, db, cache)
        keys = {**data["en"], "backdrop": ["notredame", "terracottaarmy"], "yield": (
            "science gold faith food production culture city strength ranged damage population greatperson happiness"
        ).split()}
        if replay:
            state = replay["world"]
            keys["terrain"] = [key for kind, key in atlas._sources if kind == "terrain"]
            keys["flag"] = {u["type"] for u in state["units"]}
            keys["augment"] = {a for p in state["players"] for a in p.get("augments", ())}
            for kind in ("resource", "improvement"):
                keys[kind] = {tile[kind] for tile in state["plots"] if tile[kind] >= 0}
        for kind, ids in keys.items():
            if kind in ("eras", "cities", "leaders"):
                continue
            for key in ids:
                png = atlas.get(kind, key)
                if png:
                    bundle[f"{kind}/{key}"] = "data:image/png;base64," + b64encode(png).decode("ascii")
    doc = (HERE / "index.html").read_text(encoding="utf8")
    js = "\n;\n".join((HERE / file).read_text(encoding="utf8") for file in ("language.js", "battle.js", "worldmap.js", "cast.js", "app.js", "world.js"))
    css = "\n".join((HERE / file).read_text(encoding="utf8") for file in ("style.css", "battle.css", "cast.css"))
    data = json.dumps({"catalogs": data, "demo": demo, "art": bundle, "maps": maps, "replay": replay},
                      ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    return doc.replace("/*STYLE*/", css).replace("/*DATA*/", data).replace("/*APP*/", js).encode("utf8")


def world_feed(log, feed, db=None):
    from world import WorldFeed
    from saved_cities import SavedCities
    home = civ_home()
    saved = None
    if log == home / "Logs/CHMSpectator.jsonl":
        saved = SavedCities(home / "Saves/multi/auto", feed, db or home / "cache/Civ5DebugDatabase.db")
    return WorldFeed(log.with_name("CHMWorld.jsonl"), saved)


def serve(game, db, cache, log, port, launch, broadcast=False):
    from feed import Feed
    feed = Feed(log)
    world = world_feed(log, feed, db)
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
            if path == "/world":
                query = parse_qs(self.path.partition("?")[2])
                try:
                    turn = int(query["turn"][0]) if "turn" in query else None
                    after = int(query.get("after", ["-1"])[0])
                except ValueError:
                    return self.send_error(400)
                view = world.view(query.get("session", [None])[0], after, turn)
                if view is None:
                    self.send_response(204)
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    return
                return self.send_bytes("application/json", json.dumps(
                    view, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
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

    # A single map can request dozens of portraits and terrain tiles at once.
    # The default five-connection backlog drops images during that first draw.
    class ObserverServer(ThreadingHTTPServer):
        request_queue_size = 128

    with ObserverServer(("127.0.0.1", port), LocalHandler) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        if broadcast:
            url += "#map"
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
    parser.add_argument("--map", action="store_true", help="Open the live map broadcast directly")
    export = parser.add_mutually_exclusive_group()
    export.add_argument("--export", type=Path, help="Single-file HTML with game art and example data only")
    export.add_argument("--export-map", type=Path, help="Private HTML snapshot with your current map and match log")
    args = parser.parse_args()
    if not args.game or not (args.game/"Assets").is_dir():
        parser.error("Civ V not found. Supply --game with the path to your game folder.")
    if not args.db.is_file():
        parser.error("Run Civ V with the mod once to create its cached database, or specify --db.")
    if args.export or args.export_map:
        target = args.export or args.export_map
        target.parent.mkdir(exist_ok=True, parents=True)
        replay = None
        if args.export_map:
            from feed import Feed
            feed = Feed(args.log)
            world = world_feed(args.log, feed, args.db.resolve()).view()
            if world.get("waiting"):
                parser.error("No map recorded yet. Start or load a match with the development build.")
            world.update(live=False, turns=[world["turn"]])
            replay = {"world": world, "feed": feed.poll()}
        target.write_bytes(render(args.game, args.db.resolve(), args.cache, True, replay))
        print(target)
    else:
        serve(args.game, args.db.resolve(), args.cache, args.log, args.port, not args.no_browser, args.map)


if __name__ == "__main__":
    main()
