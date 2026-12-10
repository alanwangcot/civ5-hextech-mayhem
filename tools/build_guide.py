"""Build the Chinese player guide with the same cards and illustrations as the review board."""
import base64
import io
import os
import re
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph

from build_review import ROOT, ROUND_TEXT, read_review_catalog

OUTPUT = ROOT / "output/pdf/文明5海克斯大乱斗-玩法与海克斯清单-Alpha27.pdf"
TURNS = ROUND_TEXT["TURNS"]
TIERS = {"silver": ("白银", "#486879"), "gold": ("黄金", "#856021"), "prismatic": ("棱彩", "#79518B")}
CIVS = dict(MAYA="瑪雅", ENGLAND="英格蘭", POLAND="波蘭", PERSIA="波斯", INCA="印加",
            ROME="羅馬", AMERICA="美國", NETHERLANDS="荷蘭", AZTEC="阿茲特克", ARABIA="阿拉伯",
            OTTOMAN="鄂圖曼", POLYNESIA="玻里尼西亞", MOROCCO="摩洛哥", BABYLON="巴比倫", SIAM="暹羅")
REQUIRES = {"cityStates": "需城邦", "nukes": "需啟用核武", "barbarians": "需蠻族"}
W,H = A4
M = 42
CONTENT = W-2*M
INK,MUTED,TEAL,RULE = "#203537","#4E6867","#1F665C","#CCD9D2"
NUM = re.compile(r"([0-9]+(?:,[0-9]{3})*)")


def face(name, filename):
    pdfmetrics.registerFont(TTFont(name, str(Path(os.environ["WINDIR"])/"Fonts"/filename), subfontIndex=0))


def txt(page,x,y,s,size=10,font="TC",color=INK):
    page.setFillColor(colors.HexColor(color))
    page.setFont(font,size)
    page.drawString(x,H-y-size,s)


def rule(page,y,x=M,width=CONTENT):
    page.setStrokeColor(colors.HexColor(RULE))
    page.line(x,H-y,x+width,H-y)


def paragraph(value,size=10,leading=15,color=INK):
    return Paragraph(escape(value.replace("−","-")),ParagraphStyle("p",fontName="TC",fontSize=size,leading=leading,
                     wordWrap="CJK",textColor=colors.HexColor(color),splitLongWords=True))


def place(page,para,x,y,width):
    _,height=para.wrap(width,H)
    if page:
        para.drawOn(page,x,H-y-height)
    return y+height


def effect_lines(card):
    indices=[TURNS.index(t) for t in card["turns"]]
    effects=[card["zh"]["full"][i] for i in indices]
    if len(set(effects))==1:
        return effects[:1]
    parts=[NUM.split(s) for s in effects]
    if all(p[::2]==parts[0][::2] for p in parts):
        text=[]
        for values in zip(*parts):
            text.append(values[0] if len(set(values))==1 else "/".join(values))
        return ["".join(text)]
    groups={}
    for i,s in zip(indices,effects):
        groups.setdefault(s,[]).append("T"+str(TURNS[i]))
    return ["、".join(turns)+"　"+s for s,turns in groups.items()]


def card_labels(card):
    turns=card["turns"]
    labels=[card["id"], "八轮皆可" if len(turns)==8 else " / ".join("T"+str(t) for t in turns)]
    if card.get("onlyCiv"):
        labels.append(card["onlyCiv"]+"限定")
    if card["native"]:
        labels.append("排除"+CIVS[card["native"]])
    labels.extend(REQUIRES[k] for k in card["requires"])
    gate=card.get("gate")
    if gate and gate not in ("通用","需原型验证"):
        labels.append(gate)
    if card.get("manual"):
        labels.append("待实机验证")
    return "   ·   ".join(labels)


def card_block(page,c,y,art):
    x=M+49
    width=CONTENT-49
    if page:
        ref=c.get("artFrom",c["id"])
        page.drawImage(art[ref],M,H-y-39,39,39,mask="auto")
    # Use the exact shipped Chinese name and the English search name on separate lines.
    y=place(page,paragraph(c["zh"]["name"],13,16,TIERS[c["tier"]][1]),x,y,width)
    y=place(page,paragraph(c["en"]["name"],8,10.5,MUTED),x,y+1,width)
    y=place(page,paragraph(card_labels(c),8.3,12,"#815525" if c.get("manual") else MUTED),x,y+2,width)
    for line in effect_lines(c):
        y=place(page,paragraph(line,10.1,14.6),x,y+3,width)
    if page:
        rule(page,y+7)
    return y+16


def footer(page,num,total):
    rule(page,H-31)
    txt(page,M,H-26,"文明 V   /   海克斯大乱斗     ·     ALPHA 27",8,color=MUTED)
    txt(page,W-M-51,H-26,f"{num:02d}  /  {total:02d}",8,"Helvetica",MUTED)


def contents(page,sections,total):
    page.bookmarkPage("index")
    page.addOutlineEntry("玩法与图鉴目录","index",level=0)
    txt(page,M,36,"CIVILIZATION V     /     BRAVE NEW WORLD",10,"Helvetica-Bold",TEAL)
    txt(page,M,64,"海克斯大乱斗",38,"TCB")
    txt(page,M,121,"玩法与海克斯清单",23,"TC")
    txt(page,M,164,"ALPHA 27     /     WINDOWS · BNW · 全 DLC",10,"TC",MUTED)
    rule(page,198)
    y=227
    for title,body in [
        ("从第 0 回合开始选牌","每轮所有玩家拿到同一品级，每人从自己的候选中选一张。两名玩家可以抽到同一张牌。已选海克斯全场可查，候选和刷新结果只对本人可见。"),
        ("安装与联机","全桌使用相同版本的联机包，安装到文明 V 的 Assets/DLC。由普通多人大厅进入，选择游戏速度和地图，每位玩家各自一队。原版与 EUI 均使用同一选牌入口。"),
    ]:
        txt(page,M,y,title,15,"TCB",TEAL)
        y=place(page,paragraph(body,11,17),M,y+25,CONTENT)+19
    txt(page,M,y,"图鉴目录",19,"TCB")
    y+=41
    txt(page,M,y,"第 2 页　　八轮日程、品级概率与选牌操作",11,color=TEAL)
    page.linkRect("", "rules",(M,H-y-18,W-M,H-y+2),relative=0,thickness=0)
    y+=35
    txt(page,M,y,f"海克斯图鉴　共 {sum(len(s[1]) for s in sections)} 张",14,"TCB")
    y+=32
    for tier,cards,pages,first,key in sections:
        txt(page,M+14,y,TIERS[tier][0],12,"TCB",TIERS[tier][1])
        txt(page,M+78,y,f"{len(cards)} 张",11)
        txt(page,M+194,y,f"第 {first} 至 {first+len(pages)-1} 页",11,color=TEAL)
        page.linkRect("",key,(M,H-y-18,W-M,H-y+2),relative=0,thickness=0)
        y+=31
    footer(page,1,total)
    page.showPage()


def rules_page(page,total):
    page.bookmarkPage("rules")
    page.addOutlineEntry("八轮日程与操作","rules")
    txt(page,M,34,"玩法说明",26,"TCB")
    txt(page,M,88,"每轮怎样选",16,"TCB",TEAL)
    y=115
    for title,body in [
        ("选取与刷新","每手至多三张。页面初次显示后有约 2 秒阅读时间，再点卡面即可选取。每个槽可用圆箭头免费刷新一次。自己看过的牌本局不再出现，余池不足时可能少于三张。"),
        ("查看与使用","点地图顶部的海克斯按钮或按 Ctrl+Shift+H。待选时显示手牌，平时显示「我的符文」。需要目标的奖励可在该页另行使用，公开总览按文明列出持有的海克斯。"),
        ("倒计时与补选","手动结束回合前须完成选牌。多人计时器强制换回合时，手牌和刷新状态保留；有多轮积压就按原顺序补选，奖励沿用原发牌轮次。")]:
        txt(page,M,y,title,11,"TCB")
        y=place(page,paragraph(body,10.5,16),M+90,y,CONTENT-90)+14
    txt(page,M,y+2,"发牌日程与通常局概率",16,"TCB",TEAL)
    y+=38
    rows=[("轮次",list(range(1,9)))]
    for name,speed in [("快速",67),("标准",100),("史诗",150),("马拉松",300)]:
        rows.append((name,[ROUND_TEXT["at_game_speed"](t,speed) for t in TURNS]))
    rows+= [("白银",["36%","30%","22%","20%","17%","14%","11%","8%"]),
            ("黄金",["32%","32%","32%","34%","35%","34%","31%","27%"]),
            ("棱彩",["32%","38%","46%","46%","48%","52%","58%","65%"])]
    for name,vals in rows:
        rule(page,y-2)
        txt(page,M+3,y,name,10,"TCB")
        for i,v in enumerate(vals):
            txt(page,M+83+54*i,y,str(v),10,"Helvetica",INK)
        y+=21
    y=place(page,paragraph("88% 的对局采用通常局概率。前两轮均未出棱彩时，第三轮保证棱彩。另有 8% 的对局八轮全棱彩，4% 的对局仅第三轮为棱彩，其余七轮全白银。",10,15),M,y+4,CONTENT)+19
    txt(page,M,y,"怎样读卡面",16,"TCB",TEAL)
    y=place(page,paragraph("图鉴使用繁中卡名与效果，并列出英文名称。T 表示快速速度回合；用上表同一列换算其他速度。效果中以斜线排列的数值，依次对应该牌可出现的轮次。固定经济奖励和部分期限随速度换算，实际数额以游戏卡面为准。",10.5,16),M,y+26,CONTENT)
    place(page,paragraph("标有「待实机验证」的卡牌可能出现未预期的错误。城邦、蛮族、核武、地形和文明资格还会影响本人能否抽到某张牌。",10.5,16),M,y+10,CONTENT)
    footer(page,2,total)
    page.showPage()


def main():
    face("TC","msjh.ttc")
    face("TCB","msjhbd.ttc")
    data=read_review_catalog()
    art={}
    for c in data:
        if c.get("icon"):
            raw=base64.b64decode(c["icon"].split(",",1)[1])
            with Image.open(io.BytesIO(raw)) as im:
                art[c["id"]]=ImageReader(im.convert("RGBA"))
    sections=[]
    first=3
    for tier in TIERS:
        cards=sorted((c for c in data if not c["retired"] and c["tier"]==tier),
                     key=lambda c:(c["id"][0],int(c["id"][1:])))
        pages=[[]]
        y=84
        for c in cards:
            bottom=card_block(None,c,y,None)
            if bottom>H-37 and pages[-1]:
                pages.append([])
                bottom=card_block(None,c,84,None)
            assert bottom<=H-37,c["id"]
            pages[-1].append(c)
            y=bottom
        # Keep a short final page and its neighbour useful as a spread.
        if len(pages)>1:
            previous,last=pages[-2:]
            while len(last)+1<len(previous):
                height=sum(card_block(None,row,0,None) for row in [previous[-1],*last])
                if 84+height>H-37:
                    break
                last.insert(0,previous.pop())
        key="tier-"+tier
        sections.append((tier,cards,pages,first,key))
        first+=len(pages)
    OUTPUT.parent.mkdir(parents=True,exist_ok=True)
    page=canvas.Canvas(str(OUTPUT),pagesize=A4,pageCompression=1)
    page.setTitle("文明 V 海克斯大乱斗 · 玩法与海克斯清单 · Alpha 27")
    page.setAuthor("Hextech Mayhem")
    total=first-1
    contents(page,sections,total)
    rules_page(page,total)
    for tier,cards,pages,start,key in sections:
        section=TIERS[tier][0]+"海克斯"
        for n,rows in enumerate(pages):
            if n==0:
                page.bookmarkPage(key)
                page.addOutlineEntry(section,key)
            txt(page,M,25,section,20,"TCB",TIERS[tier][1])
            txt(page,M,54,f"本档 {len(cards)} 张",9,color=MUTED)
            txt(page,W-M-32,44,"目录 ↑",9,color=TEAL)
            page.linkRect("","index",(W-M-42,H-64,W-M,H-32),relative=0,thickness=0)
            rule(page,72)
            y=84
            for c in rows:
                y=card_block(page,c,y,art)
            footer(page,start+n,total)
            page.showPage()
    page.save()
    print(f"{OUTPUT} ({total} pages)")


if __name__=="__main__":
    main()
