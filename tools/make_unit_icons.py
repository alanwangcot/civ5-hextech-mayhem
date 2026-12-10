"""Build the Fox Apostle's unit portrait and map flag from Civ VI's Apostle glyph.

art/Civ6_Apostle.png is Civilization VI's icon_unit_apostle.png (Firaxis Games),
as published at https://static.civilopedia.net/images/core/icon_unit_apostle.png.
Run with Pillow; it writes ui/CHM_FoxApostle*.dds.
"""
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter


ROOT = Path(__file__).resolve().parents[1]
PORTRAIT_SIZES = (256, 128, 80, 64, 45)  # BNW's unit portrait atlas sizes


def glyph():
    # The source is a white silhouette; use its brightness as coverage.
    source = Image.open(ROOT / "art/Civ6_Apostle.png").convert("RGBA")
    alpha = ImageChops.multiply(source.getchannel("A"), source.convert("L"))
    return alpha.crop(alpha.getbbox())


def fitted(mask, box):
    scale = box / max(mask.size)
    return mask.resize((round(mask.width * scale), round(mask.height * scale)), Image.Resampling.LANCZOS)


def portrait(mask):
    # A faith-violet disc lit from above, with the white glyph and a soft shadow, at 4x before scaling.
    size = 1024
    image = Image.new("RGBA", (size, size))
    # Crop a larger gradient so its brightest point sits above the centre.
    light = Image.radial_gradient("L").resize((size + 180, size + 180)).crop((90, 180, size + 90, size + 180))
    centre, edge = (104, 74, 150), (28, 18, 50)
    disc = Image.merge("RGB", [light.point(lambda v, a=a, b=b: round(a + (b - a) * v / 255)) for a, b in zip(centre, edge)])
    circle = Image.new("L", (size, size))
    ImageDraw.Draw(circle).ellipse((24, 24, size - 24, size - 24), fill=255)
    image.paste(disc, (0, 0), circle)
    ImageDraw.Draw(image).ellipse((24, 24, size - 24, size - 24), outline=(214, 190, 126, 255), width=14)
    mark = fitted(mask, 600)
    at = ((size - mark.width) // 2, (size - mark.height) // 2)
    shadow = Image.new("L", (size, size))
    shadow.paste(mark, (at[0] + 14, at[1] + 18))
    shadow = shadow.filter(ImageFilter.GaussianBlur(18)).point(lambda v: v * 3 // 5)
    image.paste((8, 4, 16, 255), (0, 0), ImageChops.multiply(shadow, circle))
    image.paste((255, 255, 255, 255), at, mark)
    return image


def flag(mask):
    # BNW tints a white 32px glyph with the owner's colour.
    image = Image.new("RGBA", (32, 32))
    # Strengthen the thin wing feathers so they survive at 32px.
    mark = fitted(mask, 28).point(lambda v: min(255, v * 3 // 2))
    image.paste((255, 255, 255, 255), ((32 - mark.width) // 2, (32 - mark.height) // 2), mark)
    return image


def main():
    mask = glyph()
    large = portrait(mask)
    for size in PORTRAIT_SIZES:
        large.resize((size, size), Image.Resampling.LANCZOS).save(ROOT / f"ui/CHM_FoxApostle{size}.dds")
    flag(mask).save(ROOT / "ui/CHM_FoxApostleFlag32.dds")


if __name__ == "__main__":
    main()
