"""Render a driver.lua dump of ui/CHMDraft.xml to a PNG with the panel's own textures.

Line breaks and label sizes use the game's Tw Cen MT metrics; the glyphs themselves come from
stand-in fonts (Tw Cen MT or a narrow sans for Latin text, a CJK sans for Chinese).
"""
import json, os, re, xml.etree.ElementTree as ET
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

NAMED = {"Black": (0, 0, 0), "White": (255, 255, 255), "Beige": (232, 216, 180)}
BEIGE = (237, 224, 191, 255)
SCREEN = (1280, 800)
if os.name == "nt":
    WINDOWS = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    LATIN = [WINDOWS / "TCM_____.TTF", WINDOWS / "arialn.ttf", WINDOWS / "arial.ttf"]
    CJK = [WINDOWS / "msjh.ttc", WINDOWS / "mingliu.ttc"]
else:
    LATIN = [Path("/usr/share/fonts/opentype/urw-base35/NimbusSansNarrow-Regular.otf"),
             Path("/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed.ttf")]
    CJK = [Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")]
METRICS, GAME_COLORS, HOVER = {}, {}, set()
REPO = templates = None
textures, fonts = {}, {}


def texture(name):
    if name not in textures:
        textures[name] = Image.open(REPO / "ui" / name).convert("RGBA")
    return textures[name]


def font(size, cjk):
    key = (size, cjk)
    if key not in fonts:
        path = next(p for p in (CJK if cjk else LATIN) if p.exists())
        fonts[key] = ImageFont.truetype(str(path), int(size * (0.92 if cjk else 1.02)))
    return fonts[key]

def wide(ch): return ord(ch) >= 0x2E80
def advance(ch, size):
    if ch == "\1": return size
    return METRICS[size]["adv"].get(str(ord(ch)), size if wide(ch) else size // 2)

def color_of(value, default):
    if not value: return default
    parts = value.split(",")
    if parts[0] in NAMED: return NAMED[parts[0]] + (int(parts[1]) if len(parts) > 1 else 255,)
    v = tuple(int(p) for p in parts)
    return v if len(v) == 4 else v + (255,)

def runs(text, base):
    """Split Civ markup into (text, color) runs; icons become \1."""
    out, color = [], base
    for part in re.split(r"(\[COLOR_[A-Z_0-9]+\]|\[ENDCOLOR\]|\[NEWLINE\]|\[ICON_[A-Z_0-9]+\])", text):
        if not part: continue
        if part.startswith("[COLOR_"):
            color = GAME_COLORS.get(part[1:-1], base)
        elif part == "[ENDCOLOR]": color = base
        elif part == "[NEWLINE]": out.append(("\n", color))
        elif part.startswith("[ICON_"): out.append(("\1", color))
        else: out.append((part, color))
    return out

def layout_text(text, size, wrap, base):
    """Return lines of [(x, token, color)] and (width, height), wrapping like UiPreview.lua."""
    lines, line, x, width = [], [], 0, 0
    for chunk, color in runs(text, base):
        if chunk == "\n":
            lines.append(line); line, x = [], 0; continue
        tokens = re.findall("[\u2e80-\U0010ffff]| |\x01|[^ \x01\u2e80-\U0010ffff]+", chunk)
        for tok in tokens:
            w = sum(advance(c, size) for c in tok)
            if wrap and x > 0 and x + w > wrap and tok != " ":
                lines.append(line); line, x = [], 0
            if x == 0 and tok == " " and lines: continue
            line.append((x, tok, color)); x += w
            width = max(width, x)
    lines.append(line)
    return lines, (width, len(lines) * METRICS[size]["line"])

class Ctx:
    def __init__(self, controls): self.controls = controls
    def state(self, node):
        i = node.get("ID")
        s = self.controls.get(i) if i else None
        return s if isinstance(s, dict) else {}

def hidden(node, ctx):
    s = ctx.state(node)
    if "hidden" in s: return s["hidden"]
    return node.get("Hidden") == "1"

def fsize(node, s): return int(re.search(r"\d+", s.get("font") or node.get("Font") or "TwCenMT18")[0])

def children(node, ctx):
    """Static children then the instances built into this control, each with its own scope."""
    out = [(c, ctx) for c in node if c.tag not in ("ShowOnMouseOver", "ScrollBar", "UpButton", "DownButton") or (c.tag == "ShowOnMouseOver" and node.get("ID") in HOVER)]
    for inst in ctx.state(node).get("children", []) or []:
        out.append((templates[inst["template"]], Ctx(inst["controls"])))
    return out

def size(node, ctx, parent=(0, 0)):
    s = ctx.state(node)
    w, h = None, None
    if node.get("Size"):
        a, b = node.get("Size").split(",")
        w = parent[0] if a == "Full" else int(a)
        h = parent[1] if b == "Full" else int(b)
    if node.tag == "Label":
        text = s.get("text", node.get("String", "")) or ""
        _, (w, h) = layout_text(text, fsize(node, s), int(node.get("WrapWidth")) if node.get("WrapWidth") else None, BEIGE)
    if node.tag == "Stack":
        grow = node.get("StackGrowth", "Bottom"); pad = int(node.get("Padding", 0))
        dims = [size(c, cx) for c, cx in children(node, ctx) if not hidden(c, cx)]
        if grow in ("Right", "Left"):
            w = sum(d[0] for d in dims) + pad * max(0, len(dims) - 1); h = max([d[1] for d in dims] or [0])
        else:
            h = sum(d[1] for d in dims) + pad * max(0, len(dims) - 1); w = max([d[0] for d in dims] or [0])
    if node.tag == "ShowOnMouseOver": w, h = parent
    w = s.get("sizeX", w); h = s.get("sizeY", h)
    return (w or 0, h or 0)

def place(node, ctx, rect, dims):
    px, py, pw, ph = rect
    s = ctx.state(node)
    ax, ay = (node.get("Anchor") or "L,T").split(",")
    ox, oy = (int(v) for v in (node.get("Offset") or "0,0").split(","))
    ox = s.get("offsetX", ox); oy = s.get("offsetY", oy)
    w, h = dims
    x = px + ox if ax == "L" else px + pw - w - ox if ax == "R" else px + (pw - w) // 2 + ox
    y = py + oy if ay == "T" else py + ph - h - oy if ay == "B" else py + (ph - h) // 2 + oy
    return x, y

def draw_node(canvas, node, ctx, rect, alpha=1.0, at=None):
    if hidden(node, ctx): return
    s = ctx.state(node)
    dims = size(node, ctx, (rect[2], rect[3]))
    x, y = at if at else place(node, ctx, rect, dims)
    w, h = dims
    alpha *= s.get("alpha", 1.0)
    if alpha <= 0: return
    if s.get("disabled"): alpha *= 0.55
    if node.tag == "Box":
        c = color_of(node.get("Color"), (0, 0, 0, 0))
        if c[3]:
            layer = Image.new("RGBA", canvas.size); ImageDraw.Draw(layer).rectangle([x, y, x + w - 1, y + h - 1], fill=c[:3] + (int(c[3] * alpha),))
            canvas.alpha_composite(layer)
    elif node.tag == "Image" and (s.get("texture") or node.get("Texture")):
        tex = texture(s.get("texture") or node.get("Texture"))
        tx, ty = (int(v) for v in (node.get("TextureOffset") or "0,0").split(","))
        tx = s.get("texX", tx); ty = s.get("texY", ty)
        crop = tex.resize((w, h), Image.Resampling.LANCZOS) if s.get("fullTexture") else tex.crop((tx, ty, tx + w, ty + h))
        if alpha < 1: crop.putalpha(crop.getchannel("A").point(lambda a: int(a * alpha)))
        canvas.alpha_composite(crop, (x, y))
    elif node.tag == "Label":
        text = s.get("text", node.get("String", "")) or ""
        size_ = fsize(node, s)
        base = color_of(node.get("Color0"), BEIGE)
        lines, _ = layout_text(text, size_, int(node.get("WrapWidth")) if node.get("WrapWidth") else None, base)
        cjk = any(wide(c) for c in text)
        f = font(size_, cjk)
        d = ImageDraw.Draw(canvas)
        lh = METRICS[size_]["line"]
        ax = (node.get("Anchor") or "L,T").split(",")[0]
        for i, line in enumerate(lines):
            lw = (line[-1][0] + sum(advance(c, size_) for c in line[-1][1])) if line else 0
            lx = x if ax == "L" else x + w - lw if ax == "R" else x + (w - lw) // 2
            for tx, tok, col in line:
                if tok == "\1":
                    d.rectangle([lx + tx + 2, y + i * lh + 3, lx + tx + size_ - 3, y + i * lh + size_ - 2], outline=col[:3] + (200,))
                    continue
                pos = (lx + tx, y + i * lh + (0 if cjk else 1))
                d.text((pos[0] + 1, pos[1] + 1), tok, font=f, fill=(0, 0, 0, int(200 * alpha)))
                d.text(pos, tok, font=f, fill=col[:3] + (int(col[3] * alpha),))
    if node.tag == "AlphaAnim": alpha *= 0.5
    kids = children(node, ctx)
    inner = (x, y, w, h)
    if node.tag == "Stack":
        grow = node.get("StackGrowth", "Bottom"); pad = int(node.get("Padding", 0)); cursor = 0
        for c, cx in kids:
            if hidden(c, cx): continue
            cw, ch = size(c, cx)
            if grow in ("Right", "Left"): draw_node(canvas, c, cx, inner, alpha, (x + cursor, place(c, cx, inner, (cw, ch))[1])); cursor += cw + pad
            else: draw_node(canvas, c, cx, inner, alpha, (place(c, cx, inner, (cw, ch))[0] if c.get("Anchor", "L,T")[0] != "L" else x, y + cursor)); cursor += ch + pad
        return
    if node.tag == "ScrollPanel":
        clip = Image.new("RGBA", canvas.size)
        for c, cx in kids: draw_node(clip, c, cx, inner, alpha)
        canvas.alpha_composite(clip.crop((x, y, x + w, y + h)), (x, y))
        return
    for c, cx in kids:
        if c.tag == "ShowOnMouseOver":
            for g in c: draw_node(canvas, g, cx, inner, alpha)
        else: draw_node(canvas, c, cx, inner, alpha)


def render(repo, dump_path, out_path, metrics_path, colors_xml=None, hover=()):
    global REPO, templates, METRICS
    REPO = Path(repo)
    METRICS = {int(k): v for k, v in json.loads(Path(metrics_path).read_text()).items()}
    if colors_xml and Path(colors_xml).exists():
        for row in ET.parse(colors_xml).getroot().iter("Row"):
            t = row.findtext("Type")
            if t and row.findtext("Red") is not None:
                GAME_COLORS[t] = tuple(int(float(row.findtext(c)) * 255) for c in ("Red", "Green", "Blue", "Alpha"))
    HOVER.clear(); HOVER.update(hover)
    root = ET.parse(REPO / "ui/CHMDraft.xml").getroot()
    templates = {i.get("Name"): i[0] for i in root.findall("Instance")}
    dump = json.loads(Path(dump_path).read_text(encoding="utf-8"))
    canvas = Image.new("RGBA", SCREEN, (52, 74, 60, 255))
    d = ImageDraw.Draw(canvas)
    for i in range(0, SCREEN[0], 64):  # a faint hex field, so the shade reads as an overlay on the map
        for j in range(0, SCREEN[1], 56):
            d.regular_polygon((i + (32 if (j // 56) % 2 else 0), j, 30), 6, fill=(64 + (i * 7 + j) % 30, 88 + (i * 3) % 24, 62, 255))
    ctx = Ctx(dump["controls"])
    for node in root:
        if node.tag != "Instance": draw_node(canvas, node, ctx, (0, 0) + SCREEN)
    canvas.convert("RGB").save(out_path)
    return dump.get("sounds", [])
