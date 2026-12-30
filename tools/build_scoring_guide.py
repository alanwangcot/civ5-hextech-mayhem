"""Build the two-page Chinese scoring guide for the first team tournament."""
import os
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from PIL import Image
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas


ROOT = Path(__file__).resolve().parents[1]
EVENT = "文明海斗 · 首届海克斯团队积分赏金赛"
OUTPUT = ROOT / "output/pdf/文明海斗-首届海克斯团队积分赏金赛-积分计算规则.pdf"
W, H, M = 500, 790, 26
RIGHT = W - M
INK, MUTED, NAVY = "#102D3C", "#465F69", "#102A39"
TEAL, GOLD, RED = "#006D67", "#FFD386", "#AC4534"
LINE, LIGHT, MINT = "#CCDADA", "#F3F7F7", "#DCF3ED"


def gain(lead, size):
    base = 10 if size == 1 else 20
    points = Decimal(base) - Decimal(lead) / 20
    return max(0, points.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def text(x, y, value, size=15, face="Body", color=INK, center=False):
    page.setFont(face, size)
    page.setFillColor(HexColor(color))
    draw = page.drawCentredString if center else page.drawString
    draw(x, H - y, value)


def band(x, y, width, height, color):
    page.setFillColor(HexColor(color))
    page.rect(x, H - y - height, width, height, fill=1, stroke=0)


def heading(y, title):
    band(M, y - 15, 4, 17, TEAL)
    text(M + 12, y, title, 18.5, "Bold")


def header(title):
    page.bookmarkPage(title)
    page.addOutlineEntry(title, title)
    band(0, 0, W, 98, NAVY)
    for radius in (49, 60, 71, 82):
        page.setStrokeColor(HexColor("#245062"))
        page.setLineWidth(0.75)
        path = page.beginPath()
        path.moveTo(429 - radius, H - 49)
        for dx, dy in ((-.5, -.866), (.5, -.866), (1, 0), (.5, .866), (-.5, .866)):
            path.lineTo(429 + radius * dx, H - 49 + radius * dy)
        path.close()
        page.drawPath(path)
    band(0, 98, W, H - 98, "#FFFFFF")
    band(0, 98, W, 2, GOLD)
    page.drawImage(logo, 397, H - 81, 64, 64, mask="auto")
    text(M, 31, EVENT, 14, "Bold", GOLD)
    text(M, 77, title, 31, "Bold", "#FFFFFF")


def footer(number):
    band(M, 746, RIGHT - M, 0.8, LINE)
    text(M, 770, "2026.12.19  00:00   至   2027.02.13  23:59", 12.5, "Body", MUTED)
    text(433, 770, f"0{number} / 02", 12, "Digits", TEAL)
    page.showPage()


def lookup():
    header("积分计算规则")
    text(M, 137, "每人初始 1000 分，单挑和团队赛最低均为 950 分。", 16.5, "Bold")
    text(M, 166, "每位选手用自己的赛前积分与对方全队的赛前均分比较。", 14.5)
    text(M, 189, "单挑基础分为 10 分，团队赛为 20 分。分差每 20 分调整 1 分。", 14.5)

    heading(231, "分差速查")
    text(137, 231, "分差 = 个人赛前积分 - 对方赛前均分", 13.5, "Body", MUTED)
    centers = (61, 135, 212, 287, 362, 437)
    band(M, 249, RIGHT - M, 55, NAVY)
    band(324, 249, 150, 55, "#075553")
    for i, pair in enumerate((("个人", "分差"), ("胜负", "调整分"))):
        for j, word in enumerate(pair):
            text(centers[i], 271 + 21*j, word, 13, "Bold", "#FFFFFF", True)
    text(249.5, 271, "1v1 单挑", 13.5, "Bold", GOLD, True)
    text(399, 271, "2v2、3v3、4v4", 13.5, "Bold", GOLD, True)
    for x, label in zip(centers[2:], ("获胜", "落败") * 2):
        text(x, 292, label, 12.5, "Body", "#FFFFFF", True)
    for i, gap in enumerate((-100, -35, -20, 0, 20, 35, 100)):
        y = 304 + i * 30
        if abs(gap) == 100 or i % 2:
            band(M, y, RIGHT - M, 30, MINT if abs(gap) == 100 else LIGHT)
        row = [f"{gap:+d}" if gap else "0", f"{-gap / 20:+.2f}" if gap else "0"]
        for size in (1, 2):
            row.extend((f"+{gain(gap, size):.1f}", f"-{gain(-gap, size):.1f}"))
        for col, (x, value) in enumerate(zip(centers, row)):
            text(x, y + 20, value, 15, "Digits", TEAL if col >= 4 else INK, True)
    for x in (174, 324):
        band(x, 304, .7, 210, LINE)
    band(M, 514, RIGHT - M, .7, LINE)
    text(M, 542, "表中为常规加扣分。实际最多扣到 950 分，胜方照常加分。", 14.5)
    text(M, 565, "例如赛前 955 分，原应扣 20 分，实际只扣 5 分。", 14.5)

    heading(608, "计分与排名")
    text(M, 637, "1v1 不限场次，每场计分。重开的原局不计分、不计场次。", 14.5)
    text(M, 660, "团队赛（2v2 至 4v4）累计满 5 场才参与排名和领奖。", 14.5)
    text(M, 683, "按总积分排名，同分先比团队赛胜场，仍相同则平分对应奖金。", 14.5)
    text(M, 706, "前五名以外的入榜选手各得 30 元参与奖。主办方只计分。", 14.5)
    footer(1)


def examples():
    header("个人积分结算示例")
    heading(136, "同队两人，得分各不同")
    text(M, 163, "左队两人分别为 1250 分和 950 分，右队两人均为 1100 分。", 14.5)
    text(M, 186, "两队均分都是 1100 分。左队乙处在积分下限，落败也能保留 950 分。", 13.5)
    centers = (65, 146, 232, 322, 424)
    band(M, 204, RIGHT - M, 31, NAVY)
    for x, label in zip(centers, ("选手", "个人积分", "对方均分", "本队获胜", "本队落败")):
        text(x, 225, label, 13, "Bold", "#FFFFFF", True)
    for i, (player, score) in enumerate((("左队甲", 1250), ("左队乙", 950), ("右队甲", 1100), ("右队乙", 1100))):
        y = 235 + i * 29
        if i % 2:
            band(M, y, RIGHT - M, 29, LIGHT)
        text(centers[0], y + 20, player, 14, "Body", INK, True)
        loss = min(score - 950, gain(1100 - score, 2))
        row = (str(score), "1100", f"+{gain(score - 1100, 2):.1f}", f"-{loss:.1f}" if loss else "0.0")
        for x, value, color in zip(centers[1:], row, (INK, INK, TEAL, RED)):
            text(x, y + 20, value, 15, "Digits", color, True)
    band(M, 351, RIGHT - M, .7, LINE)

    heading(388, "单局积分计算")
    text(M, 416, "调整分 =（对方赛前均分 - 个人赛前积分）÷ 20", 15, "Bold")
    band(M, 432, RIGHT - M, 70, MINT)
    text(W / 2, 460, "获胜加分 = 基础分 + 调整分", 16, "Bold", TEAL, True)
    text(W / 2, 486, "常规扣分 = 基础分 - 调整分", 16, "Bold", TEAL, True)
    text(M, 529, "均分和调整分保留精度，最后将加扣的数额四舍五入到一位小数。", 14)
    text(M, 552, "加分和扣分最低为 0 分。提前灭国也按本队胜负计分。", 14.5)
    text(M, 575, "北京时间 2026 年 12 月 27 日 11:29 起，积分最低为 950 分。", 14.5)

    heading(617, "个人积分重置")
    text(M, 646, "记分员可将一名选手的当前积分重置到 1000 分。", 14.5)
    text(M, 669, "历史赛果、胜负和参赛场次全部保留，其他选手的积分不变。", 14.5)
    text(M, 692, "排名和预计奖金随积分更新，后续比赛从重置后的积分开始结算。", 14)
    text(M, 715, "同一分钟内的比赛和重置，按录入顺序结算。", 14.5)
    footer(2)


if __name__ == "__main__":
    for name, filename in (("Body", "msyh.ttc"), ("Bold", "msyhbd.ttc"), ("Digits", "segoeuib.ttf")):
        pdfmetrics.registerFont(TTFont(name, str(Path(os.environ["WINDIR"]) / "Fonts" / filename)))
    logo = ImageReader(Image.open(ROOT / "launcher/assets/hextech.ico"))
    OUTPUT.parent.mkdir(exist_ok=True, parents=True)
    page = Canvas(str(OUTPUT), pagesize=(W, H), pageCompression=1)
    page.setTitle(EVENT + " · 积分计算规则")
    page.setSubject("基础分、分差调整、胜负结算示例与个人积分重置")
    page.setCreator("Alan Wang")
    page.setAuthor("Alan Wang")
    lookup()
    examples()
    page.save()
    print(OUTPUT)
