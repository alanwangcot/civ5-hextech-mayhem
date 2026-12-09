"""Render the small UI glyphs and two transparent light passes for BNW's native animation."""
import colorsys
import math
from pathlib import Path

from PIL import Image, ImageDraw


UI = Path(__file__).resolve().parents[1] / "ui"


def control_marks():
    # Draw at four times native size to keep the tips readable in a 32px button.
    scale = 4
    sheet = Image.new("RGBA", (128 * scale, 32 * scale))
    d = ImageDraw.Draw(sheet)

    def points(vertices):
        return [(round(x * scale), round(y * scale)) for x, y in vertices]

    def polygon(vertices, color):
        d.polygon(points(vertices), fill=color)

    def line(vertices, color, width):
        d.line(points(vertices), fill=color, width=round(scale * width), joint="curve")

    # Two clockwise strokes and arrowheads inside a bronze medallion.
    d.ellipse((1*scale, 1*scale, 31*scale, 31*scale), fill="#192431", outline="#aa9569", width=scale)
    d.ellipse((3*scale, 3*scale, 29*scale, 29*scale), outline="#46515b", width=scale)
    for start, end, color in ((-153, -16, "#f4de99"), (27, 164, "#70d0cd")):
        angles = [math.radians(start + i * (end - start) / 35) for i in range(36)]
        arc = [(16 + 8.2 * math.cos(a), 16 + 8.2 * math.sin(a)) for a in angles]
        line(arc, color, 2.3)
        a = angles[-1]
        x, y = arc[-1]
        dx, dy = -math.sin(a), math.cos(a)
        polygon([(x + 3.3*dx, y + 3.3*dy), (x-2*dx-3*dy, y-2*dy+3*dx),
                 (x-2*dx+3*dy, y-2*dy-3*dx)], color)

    # Faceted hextech crystal and a separate check for a locked card.
    rim = [(48,1),(59,7),(63,17),(55,28),(48,31),(40,27),(33,17),(37,7),(48,1)]
    polygon(rim, "#152730")
    line(rim, "#dbbb77", 1.4)
    polygon([(48,5),(55,13),(48,27),(41,13)], "#24a6b8")
    polygon([(48,5),(48,17),(41,13)], "#c1ffff")
    polygon([(48,5),(55,13),(48,17)], "#65cedc")
    polygon([(48,17),(55,13),(48,27)], "#18798c")
    line([(40,14),(48,28),(56,14)], "#ddbd7c", 1)
    polygon([(80,1),(95,16),(80,31),(65,16)], "#182b30")
    line([(80,1),(95,16),(80,31),(65,16),(80,1)], "#edd390", 1.3)
    line([(73,16),(78,21),(87,11)], "#98e5d5", 2.7)
    sheet.resize((128,32), Image.Resampling.LANCZOS).save(UI / "CHM_Controls.dds")


def prism_passes():
    # Preserve the facets in the painted frame. Only the rim receives light;
    # the card art, labels and interior do not flash as the two phases blend.
    frame = Image.open(UI / "CHM_Frame2.dds").convert("RGBA")
    result = Image.new("RGBA", (512,512))
    for y in range(384):
        for x in range(256):
            left, top = min(x,255-x), min(y,383-y)
            if left > 22 and top > 22 and left + top > 76 and not (abs(x-128) < 53 and top < 49):
                continue
            r,g,b,a = frame.getpixel((x,y))
            intensity = max(0, (max(r,g,b) / 255 - .20) / .80)
            if not intensity or not a:
                continue
            angle = math.atan2((y-192)/192, (x-128)/128) / (2*math.pi)
            for phase in range(2):
                hue = (angle + phase*.33 + .12*intensity + .51) % 1
                glow = .57 + .43*math.cos(2*math.pi*(angle*2 + phase*.5))
                color = colorsys.hsv_to_rgb(hue, .83 - .30*intensity, 1)
                alpha = round(225 * intensity**.76 * glow)
                result.putpixel((x+256*phase,y), tuple(round(255*v) for v in color) + (alpha,))
    result.save(UI / "CHM_PrismLight.dds")


if __name__ == "__main__":
    control_marks()
    art = Image.open(UI / "CHM_Categories.dds").convert("RGBA")
    art.resize((256,256), Image.Resampling.LANCZOS).save(UI / "CHM_TargetIcons.dds")
