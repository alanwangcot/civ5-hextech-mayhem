"""Screenshot the augment panel outside the game, from the real ui/CHMDraft.lua and CHMDraft.xml.

    python tools/ui_preview/run.py --game "<Civilization V folder>" [--lua lua5.1] [--out preview]
    Add --cache "<Civilization 5 cache folder>" --screen wonder-PYRAMID to preview a wonder.

For each language and screen, driver.lua runs the panel script against stub game data and dumps
every control; render.py draws that dump with the panel's textures. Text wraps with the game's
Tw Cen MT metrics, read from the install, so overflow shows up here as it would in game.
Needs Lua 5.1 and Pillow, plus NumPy for wonder art. The install is only read.
"""
import argparse, io, json, os, re, runpy, sqlite3, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SCREENS = ["draft-0", "draft-1", "draft-2", "reading-2", "owned", "ledger", "odds", "odds-overall", "targets", "map", "developer", "categories"]


def font_metrics(game, out):
    """Glyph advances and line heights of the game's Tw Cen MT sizes, as JSON and as a Lua table."""
    metrics = {}
    for f in sorted((game / "Assets/UI/Fonts/Tw Cent MT").glob("TwCenMT*.ggxml")):
        text = f.read_text(encoding="utf-8")
        head = re.search(r'<glyphs [^>]*height="(\d+)" ascent="(\d+)" descent="(\d+)"', text)
        adv = {int(m[0]): int(m[1]) + int(m[2]) + int(m[3])
               for m in re.findall(r'<glyph ch="(\d+)"[^>]* a="(-?\d+)" b="(-?\d+)" c="(-?\d+)"', text)}
        metrics[int(f.stem[7:])] = {"line": int(head[2]) + int(head[3]), "adv": adv}
    (out / "metrics.json").write_text(json.dumps(metrics))
    with open(out / "metrics.lua", "w") as lua:
        lua.write("return {\n")
        for size, m in metrics.items():
            lua.write(f" [{size}]={{line={m['line']},adv={{" + ",".join(f"[{k}]={v}" for k, v in m["adv"].items()) + "}},\n")
        lua.write("}\n")


def wonder_texture(game, name, textures, fpk_file):
    """Read BNW art into the renderer's memory cache. Some portrait atlases index 4x4 blocks."""
    import numpy as np
    from PIL import Image
    if name in textures:
        return
    for pack in ("Expansion2UITextures", "UITextures", "AncientWondersTextures"):
        path = game / "Resource/DX9" / (pack + ".fpk")
        try:
            image = Image.open(io.BytesIO(fpk_file(path, name))).convert("RGBA")
        except KeyError:
            continue
        try:
            index = fpk_file(path, name[:-4] + "-index.dds")
        except KeyError:
            textures[name] = image
            return
        rows, cols = np.frombuffer(index, "<u4", count=2, offset=12)
        tiles = np.frombuffer(index, "<u2", offset=128).reshape(rows, cols)
        blocks = np.asarray(image).reshape(image.height//4, 4, image.width//4, 4, 4)
        blocks = blocks.swapaxes(1, 2).reshape(-1, 4, 4, 4)
        textures[name] = Image.fromarray(blocks[tiles].swapaxes(1, 2).reshape(rows*4, cols*4, 4))
        return
    raise FileNotFoundError(name)


def wonder_data(cache, lang):
    """Localized wonder data and 80px seals from the installed game, keyed by preview screen."""
    with sqlite3.connect((cache / "Civ5DebugDatabase.db").as_uri() + "?mode=ro", uri=True) as db:
        db.execute("ATTACH ? AS loc", ((cache / "Localization-Merged.db").as_uri() + "?mode=ro",))
        rows = db.execute("""SELECT b.Type,n.Text,q.Text,coalesce(h.Text,''),b.WonderSplashImage,
                                    b.PortraitIndex,i.Filename,i.IconsPerRow,c.Text
            FROM Buildings b
            JOIN IconTextureAtlases i ON i.Atlas=b.IconAtlas AND i.IconSize=80
            JOIN loc.LocalizedText n ON n.Tag=b.Description AND n.Language=? COLLATE NOCASE
            JOIN loc.LocalizedText q ON q.Tag=b.Quote AND q.Language=n.Language
            LEFT JOIN loc.LocalizedText h ON h.Tag=b.Help AND h.Language=n.Language
            JOIN loc.LocalizedText c ON c.Tag='TXT_KEY_CLOSE' AND c.Language=n.Language
            WHERE b.WonderSplashImage IS NOT NULL""", (lang,))
        return {"wonder-" + row[0].removeprefix("BUILDING_"): row[1:] for row in rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--game", type=Path, required=True, help="Civilization V install folder (read-only)")
    parser.add_argument("--lua", default="lua", help="Lua 5.1 interpreter")
    parser.add_argument("--out", type=Path, default=ROOT / "build/ui-preview")
    parser.add_argument("--lang", nargs="+", default=["EN_US", "ZH_HANT_HK"])
    parser.add_argument("--screen", nargs="+", default=SCREENS, help="Panel screens or wonder-<building suffix>")
    parser.add_argument("--cache", type=Path, help="Civ V cache directory for localized wonder previews")
    parser.add_argument("--hover", nargs="*", default=[], help="control IDs drawn in their mouse-over state")
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    runpy.run_path(str(ROOT / "tools/ui_strings.py"))["write_ui_strings"](out)
    font_metrics(args.game, out)
    sys.path.insert(0, str(HERE))
    from render import render, textures
    preview_wonders = any(s.startswith("wonder-") for s in args.screen)
    if preview_wonders:
        if not args.cache:
            parser.error("Wonder previews need --cache pointing to the Civilization V cache folder")
        fpk_file = runpy.run_path(str(ROOT / "tools/make_chm_sounds.py"))["fpk_file"]
    colors = args.game / "Assets/Gameplay/XML/Interface/CIV5Colors.xml"
    for lang in args.lang:
        wonders = wonder_data(args.cache.resolve(), lang) if preview_wonders else {}
        for screen in args.screen:
            dump = out / f"{lang}-{screen}.json"
            env = dict(os.environ, CHM_UI_TEST_TEXT=str(out), CHM_UI_TEST_LANG=lang, CHM_PREVIEW=screen,
                       CHM_PREVIEW_OUT=str(dump), CHM_PREVIEW_METRICS=str(out / "metrics.lua"))
            if screen in wonders:
                row = wonders[screen]
                splash, atlas = row[3], row[5]
                for name in (splash, atlas):
                    wonder_texture(args.game, name, textures, fpk_file)
                values = json.dumps(row + textures[splash].size, ensure_ascii=False)
                data = dump.with_suffix(".lua")
                data.write_text("return " + values[1:-1], encoding="utf-8")
                env["CHM_PREVIEW_WONDER"] = str(data)
            elif screen not in SCREENS:
                parser.error(f"Unknown screen for {lang}: {screen}")
            subprocess.run([args.lua, str(HERE / "driver.lua")], cwd=ROOT, env=env, check=True, stdout=subprocess.DEVNULL)
            sounds = render(ROOT, dump, out / f"{lang}-{screen}.png", out / "metrics.json", colors, args.hover)
            print(out / f"{lang}-{screen}.png", "sounds:", " ".join(sounds) or "-")


if __name__ == "__main__":
    main()
