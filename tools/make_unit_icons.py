"""Pack the painted unit portraits and owner-tinted flags as BGRA DDS textures.

The Fox Apostle flag retains the supplied Civilization VI Apostle silhouette
(Firaxis Games, https://static.civilopedia.net/images/core/icon_unit_apostle.png).
Run with Pillow from any working directory.
"""
from pathlib import Path

from PIL import Image, ImageChops


ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "art/units"
PORTRAIT_SIZES = (256, 128, 80, 64, 45)
UNITS = ("ObservationBalloon", "Drone", "FoxApostle")


def bounds(mask):
    # Measure the opaque edge rather than the very faint antialiasing fringe.
    return mask.point(lambda alpha: 255 if alpha >= 128 else 0).getbbox()


def portrait(name):
    # The native 256px cells have a disc radius of about 86px. Pack the
    # source on a 4x canvas so even the 45px edition stays centered.
    source = Image.open(ART / (name + ".png")).convert("RGBA")
    disc = source.crop(bounds(source.getchannel("A")))
    side = 172 * 4
    image = Image.new("RGBA", (256 * 4, 256 * 4))
    image.paste(disc.resize((side, side), Image.Resampling.LANCZOS), (42 * 4, 42 * 4))
    return image


def flag_masks():
    # The two spotters are laid out left to right. The Apostle's original
    # glyph has a black outline so its brightness also controls coverage.
    sheet = Image.open(ART / "SpotterFlags.png").getchannel("A")
    half = sheet.width // 2
    yield sheet.crop((0, 0, half, sheet.height))
    yield sheet.crop((half, 0, sheet.width, sheet.height))
    apostle = Image.open(ROOT / "art/Civ6_Apostle.png").convert("RGBA")
    yield ImageChops.multiply(apostle.getchannel("A"), apostle.convert("L"))


def flag(mask):
    # The game adds the badge, tint and shadow. Leave five pixels of clearance.
    mask = mask.crop(bounds(mask))
    factor = 22 / max(mask.size)
    dimensions = (round(mask.width * factor), round(mask.height * factor))
    mark = mask.resize(dimensions, Image.Resampling.LANCZOS)
    coverage = Image.new("L", (32, 32))
    coverage.paste(mark, ((32 - mark.width) // 2, (32 - mark.height) // 2))
    image = Image.new("RGBA", coverage.size, "white")
    image.putalpha(coverage)
    return image


def formation_icons():
    # The tech tree uses 45px cells and the research panel uses 64px cells.
    corps, army = portrait("Corps"), portrait("Army")
    for size in (45, 64):
        sheet = Image.new("RGBA", (2 * size, size))
        for index, image in enumerate((corps, army)):
            sheet.paste(image.resize((size, size), Image.Resampling.LANCZOS), (index * size, 0))
        sheet.save(ROOT / f"ui/CHM_Formations{size}.dds")


def main():
    formation_icons()
    for name, mask in zip(UNITS, flag_masks()):
        large = portrait(name)
        for size in PORTRAIT_SIZES:
            large.resize((size, size), Image.Resampling.LANCZOS).save(ROOT / f"ui/CHM_{name}{size}.dds")
        flag(mask).save(ROOT / f"ui/CHM_{name}Flag32.dds")


if __name__ == "__main__":
    main()
