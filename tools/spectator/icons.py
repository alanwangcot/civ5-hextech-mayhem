"""Read spectator portraits and symbols from the local Civ V install on demand."""

from contextlib import closing
from functools import lru_cache
from io import BytesIO
from pathlib import Path
import re
import sqlite3
import struct
import threading

from PIL import Image


_TABLES = {
    "civ": "Civilizations", "unit": "Units", "building": "Buildings", "tech": "Technologies",
    "project": "Projects", "process": "Processes", "religion": "Religions",
    "improvement": "Improvements", "resource": "Resources", "specialist": "Specialists",
}
_GLYPHS = {
    "strength": "ICON_STRENGTH", "ranged": "ICON_RANGE_STRENGTH", "damage": "ICON_WAR",
    "greatperson": "ICON_GREAT_PEOPLE", "happiness": "ICON_HAPPINESS_1", "population": "ICON_CITIZEN",
}
_YIELDS = ("science", "gold", "production", "faith", "culture", "food")


def _archive_entries(path):
    """The FPK directory stores each file's length and absolute offset."""
    with path.open("rb") as f:
        header = f.read(14)
        if header[4:8] != b"FPK_":
            return
        for _ in range(struct.unpack_from("<I", header, 10)[0]):
            length, = struct.unpack("<I", f.read(4))
            name = f.read(length).decode("latin1").lower()
            f.read((-length) % 4 + 8)
            size, offset = struct.unpack("<II", f.read(8))
            if name.endswith(".dds"):
                yield name, (path, offset, size)


def _indexed_crop(raw, index, x, y, size):
    """Reassemble only the selected icon from Firaxis' deduplicated DDS blocks."""
    block = int(raw[118:121])
    rows, cols = struct.unpack_from("<II", index, 12)
    stride = struct.unpack_from("<I", raw, 16)[0]
    ids = memoryview(index)[128:].cast({8: "B", 16: "H"}[index[88]])
    if x + size > cols * block or y + size > rows * block:
        return None
    # The atlas stores a raster of unique 2x2, 4x4 or 8x8 BGRA tiles.
    blocks_per_row = stride // block
    pieces = []
    for by in range(y // block, (y + size) // block):
        start = by * cols + x // block
        offsets = [128 + 4 * block * ((i // blocks_per_row) * stride + i % blocks_per_row)
                   for i in ids[start:start + size // block]]
        for row in range(block):
            delta = row * stride * 4
            pieces.extend(raw[p + delta:p + delta + block * 4] for p in offsets)
    return Image.frombytes("RGBA", (size, size), b"".join(pieces), "raw", "BGRA")


class Icons:
    def __init__(self, game: Path, db: Path, cache: Path):
        self.cache = Path(cache)
        self.cache.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._files = {}
        self._sources = {}
        self._modified = Path(db).stat().st_mtime_ns
        game = Path(game)
        for path in sorted((game / "Resource/DX9").glob("*.fpk")):
            self._files.update(_archive_entries(path))
        for folder in (game / "Assets/UI/Art/Icons", game / "Assets/DLC/HextechMayhem/UI"):
            for path in folder.glob("*.dds"):
                self._files[path.name.lower()] = (path, 0, path.stat().st_size)
        for path in (game / "Assets/DLC/Shared/StrategicView").rglob("SV_*.dds"):
            self._files[path.name.lower()] = (path, 0, path.stat().st_size)
        for name in self._files:
            if name.startswith("sv_") and not name.endswith("-index.dds"):
                key = re.sub("[^a-z0-9]", "", name[3:-4])
                self._sources["terrain", key] = name, 0, 0, None
        with closing(sqlite3.connect(Path(db).resolve().as_uri() + "?mode=ro", uri=True)) as conn:
            for kind, table in _TABLES.items():
                rows = conn.execute(f"""SELECT t.ID, t.PortraitIndex, a.Filename, a.IconSize, a.IconsPerRow
                    FROM {table} t JOIN IconTextureAtlases a ON a.Atlas=t.IconAtlas
                    WHERE a.IconSize IN (64,128) AND t.PortraitIndex >= 0 ORDER BY a.IconSize""")
                for number, portrait, filename, size, columns in rows:
                    if filename and filename.lower() in self._files:
                        row, col = divmod(portrait, int(columns))
                        self._sources[kind, str(number)] = filename.lower(), col * size, row * size, size
            for number, code in conn.execute("SELECT ID,Type FROM Resources"):
                key = code.removeprefix("RESOURCE_").replace("_", "").lower()
                if ("terrain", key) in self._sources:
                    self._sources.setdefault(("resource", str(number)), self._sources["terrain", key])
            flags = """SELECT u.ID, u.UnitFlagIconOffset, a.Filename, a.IconsPerRow
                       FROM Units u JOIN IconTextureAtlases a ON a.Atlas=u.UnitFlagAtlas
                       WHERE a.IconSize=32 AND u.UnitFlagIconOffset>=0"""
            for number, index, filename, columns in conn.execute(flags):
                row, col = divmod(index, int(columns))
                self._sources["flag", str(number)] = filename.lower(), col * 32, row * 32, 32
            for number, filename in conn.execute("SELECT ID, WonderSplashImage FROM Buildings WHERE WonderSplashImage IS NOT NULL"):
                self._sources["wonder", str(number)] = filename.lower(), 0, 0, None
            catalog = game / "Assets/DLC/HextechMayhem/UI/CHM_English.lua"
            if catalog.is_file():
                text = catalog.read_text(encoding="utf-8")
                for number, filename, cell in re.findall(r'\[(\d+)\] = \{code="[^"]+",.*?texture="([^"]+)", cell=(\d+)', text):
                    row, col = divmod(int(cell), 5)
                    self._sources["augment", number] = filename.lower(), col * 128, row * 128, 128
            # Individual pantheon beliefs have no artwork. Civ V uses a common symbol.
            pantheon = conn.execute("SELECT ID FROM Religions WHERE Type='RELIGION_PANTHEON'").fetchone()
            self._pantheon = str(pantheon[0]) if pantheon else None
            self._beliefs = {str(i) for i, in conn.execute("SELECT ID FROM Beliefs WHERE Pantheon=1")}
            mapping = dict(conn.execute("SELECT IconName,IconMapping FROM IconFontMapping"))
            for key, glyph in _GLYPHS.items():
                if glyph in mapping:
                    row, col = divmod(mapping[glyph] - 1, 11)
                    self._sources["yield", key] = "fonticons.dds", col * 22, row * 22, 22
        for key in _YIELDS:
            self._sources["yield", key] = f"yield{key}64.dds", 0, 0, 64
        self._sources["yield", "city"] = "cityicon100.dds", 0, 0, 100
        for key in ("notredame", "hagiasophia", "terracottaarmy"):
            self._sources["backdrop", key] = f"wonderconcept{key}.dds", 0, 0, None

    @lru_cache(maxsize=16)
    def _texture(self, name):
        entry = self._files.get(name)
        if entry:
            path, offset, size = entry
            with path.open("rb") as f:
                f.seek(offset)
                return f.read(size)
        return None

    @lru_cache(maxsize=2)
    def _atlas(self, name):
        """The decoded sheet. Its icons are usually asked for together."""
        return Image.open(BytesIO(self._texture(name))).convert("RGBA")

    def get(self, kind: str, key: str) -> bytes | None:
        """Return encoded PNG data. Only known database IDs and symbol names are accepted."""
        key = str(key)
        if kind == "pantheon" and key in self._beliefs:
            kind, key = "religion", self._pantheon
        source = self._sources.get((kind, key))
        if not source:
            return None
        name, x, y, size = source
        path = self.cache / f"{kind}-{key}.png"
        with self._lock:
            if path.is_file() and path.stat().st_mtime_ns >= self._modified:
                return path.read_bytes()
            raw = self._texture(name)
            if not raw:
                return None
            index = self._texture(name[:-4] + "-index.dds")
            if size is None:
                with Image.open(BytesIO(raw)) as picture:
                    icon = picture.convert("RGBA" if kind in ("terrain", "resource") else "RGB")
            elif index:
                icon = _indexed_crop(raw, index, x, y, size)
            else:
                icon = self._atlas(name).crop((x, y, x + size, y + size))
            if icon is None or not icon.getbbox():
                return None
            if size is not None and kind != "flag":
                icon = icon.crop(icon.getbbox())
            data = BytesIO()
            icon.save(data, "PNG", compress_level=2)
            path.write_bytes(data.getvalue())
            return data.getvalue()
