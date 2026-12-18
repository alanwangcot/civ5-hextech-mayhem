"""Screenshot the augment panel outside the game, from the real ui/CHMDraft.lua and CHMDraft.xml.

    python tools/ui_preview/run.py --game "<Civilization V folder>" [--lua lua5.1] [--out preview]

For each language and screen, driver.lua runs the panel script against stub game data and dumps
every control; render.py draws that dump with the panel's textures. Text wraps with the game's
Tw Cen MT metrics, read from the install, so overflow shows up here as it would in game.
Needs Lua 5.1 and Pillow. The install is only read.
"""
import argparse, json, os, re, runpy, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SCREENS = ["draft-0", "draft-1", "draft-2", "reading-2", "owned", "ledger", "targets", "map", "developer", "categories"]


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


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--game", type=Path, required=True, help="Civilization V install folder (read-only)")
    parser.add_argument("--lua", default="lua", help="Lua 5.1 interpreter")
    parser.add_argument("--out", type=Path, default=ROOT / "build/ui-preview")
    parser.add_argument("--lang", nargs="+", default=["EN_US", "ZH_HANT_HK"])
    parser.add_argument("--screen", nargs="+", default=SCREENS, choices=SCREENS)
    parser.add_argument("--hover", nargs="*", default=[], help="control IDs drawn in their mouse-over state")
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    runpy.run_path(str(ROOT / "tools/ui_strings.py"))["write_ui_strings"](out)
    font_metrics(args.game, out)
    sys.path.insert(0, str(HERE))
    from render import render
    colors = args.game / "Assets/Gameplay/XML/Interface/CIV5Colors.xml"
    for lang in args.lang:
        for screen in args.screen:
            dump = out / f"{lang}-{screen}.json"
            env = dict(os.environ, CHM_UI_TEST_TEXT=str(out), CHM_UI_TEST_LANG=lang, CHM_PREVIEW=screen,
                       CHM_PREVIEW_OUT=str(dump), CHM_PREVIEW_METRICS=str(out / "metrics.lua"))
            subprocess.run([args.lua, str(HERE / "driver.lua")], cwd=ROOT, env=env, check=True, stdout=subprocess.DEVNULL)
            sounds = render(ROOT, dump, out / f"{lang}-{screen}.png", out / "metrics.json", colors, args.hover)
            print(out / f"{lang}-{screen}.png", "sounds:", " ".join(sounds) or "-")


if __name__ == "__main__":
    main()
