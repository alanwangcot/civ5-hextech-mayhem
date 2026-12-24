"""Render the shipped XML and its atlas crops on a neutral surface, outside the game."""
from functools import lru_cache
import os
from pathlib import Path
import re
from xml.etree import ElementTree as ET

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui"
from make_chm_interface import metal


@lru_cache(maxsize=None)
def texture(name):
    return Image.open(UI / name).convert("RGBA")


@lru_cache(maxsize=None)
def font(size):
    return ImageFont.truetype(str(Path(os.environ["WINDIR"]) / "Fonts/msjh.ttc"),size)


def pair(data):
    return tuple(map(int,data.split(",")))


def anchored(rect,size,anchor,offset):
    x,y,w,h=rect
    dx,dy=offset
    ax,ay=anchor.split(",")
    left={"L":x+dx,"C":x+(w-size[0])//2+dx,"R":x+w-size[0]-dx}[ax]
    top={"T":y+dy,"C":y+(h-size[1])//2+dy,"B":y+h-size[1]-dy}[ay]
    return left,top


def layout_image(dest,node,rect,override=None):
    name,offset=override or (node.get("Texture"),pair(node.get("TextureOffset","0,0")))
    w,h=pair(node.get("Size"))
    x,y=anchored(rect,(w,h),node.get("Anchor","L,T"),pair(node.get("Offset","0,0")))
    sx,sy=offset
    dest.alpha_composite(texture(name).crop((sx,sy,sx+w,sy+h)),(x,y))


def layout_text(dest,node,rect,value,offset=None):
    if not value: return 0
    face=font(int(node.get("Font","TwCenMT18")[7:]))
    wrap=int(node.get("WrapWidth",1000))
    lines=[]
    for part in value.split("[NEWLINE]"):
        line=""
        for token in re.findall(r"[\u3400-\u9fff]|\d+(?:%|％)?|[A-Za-z]+|.",part):
            if line and face.getlength(line+token)>wrap:
                lines.append(line.rstrip());line=""
            line+=token
        lines.append(line.rstrip())
    width=max(round(face.getlength(line)) for line in lines)
    height=face.size+(len(lines)-1)*(face.size+1)
    x,y=anchored(rect,(width,height),node.get("Anchor","L,T"),offset or pair(node.get("Offset","0,0")))
    color=node.get("Color0","238,225,194,255")
    brush=ImageDraw.Draw(dest)
    for i,line in enumerate(lines):
        brush.text((x,y+i*(face.size+1)),line,fill=tuple(map(int,color.split(","))),font=face,anchor="lt",
                   stroke_width=1,stroke_fill=(17,25,28,205))
    return height


def main():
    xml=ET.parse(UI/"CHMDraft.xml")
    panel=xml.find(".//Box[@ID='Shade']/Box")
    card=xml.find(".//Instance[@Name='CHMCard']/Box")
    static={n.get("ID"):n for n in panel.iter() if n.get("ID")}
    cv={n.get("ID"):n for n in card.iter() if n.get("ID")}
    strings={r.get("Tag"):r.findtext("Text") for file in (ROOT/"Hextech Mayhem - Localization.xml",UI/"CHM_UI_Text.xml")
             for r in ET.parse(file).find("Language_ZH_HANT_HK")}
    def val(key): return strings["TXT_KEY_CHM_"+key]
    w,h=1046,752
    im=metal(w,h,(20,37,42),(11,21,28),1)
    outer=(0,0,w,h)
    panel_width,panel_height=pair(panel.get("Size"))
    px,py=(w-panel_width)//2,108
    bounds=(px,py,panel_width,panel_height)
    launcher=xml.find(".//Button[@ID='Launcher']")
    lw,lh=pair(launcher.get("Size"))
    lx,ly=anchored(outer,(lw,lh),launcher.get("Anchor"),pair(launcher.get("Offset")))
    launch_rect=(lx,ly,lw,lh)
    for elem in launcher.findall("Image"):
        if elem.get("Hidden")!="1": layout_image(im,elem,launch_rect)
    layout_text(im,launcher.find("Label"),launch_rect,val("UI_LAUNCHER"))
    layout_image(im,panel.find("Image"),bounds)
    layout_text(im,static["Header"],bounds,val("UI_PICKS"))
    subhead=val("UI_TURN").replace("{1_Turn}","110")+"     "+val("TIER_PRISMATIC")+"     "+val("UI_ROUND").replace("{1_Round}","6")
    layout_text(im,static["Subhead"],bounds,subhead)
    origin=anchored(bounds,(804,432),static["Cards"].get("Anchor"),pair(static["Cards"].get("Offset")))
    for slot,(num,family) in enumerate([(4,6),(12,3),(27,14)]):
        cr=(origin[0]+slot*(256+int(static["Cards"].get("Padding"))),origin[1],256,432)
        area=(cr[0],cr[1],256,384)
        layout_image(im,cv["Frame"],area,("CHM_Frame2.dds",(0,0)))
        cell=(num-1)%15
        landscape=UI/"CHM_Landscapes.dds"
        # Use the same illustrated landscape slot as the card renderer once it is available.
        art=("CHM_Landscapes.dds",(256,128)) if num==4 and landscape.exists() else (
            f"CHM_P{1+(num-1)//15}.dds",(cell%5*128,cell//5*128))
        layout_image(im,cv["Art"],area,art)
        layout_text(im,cv["Family"],area,val("UI_F"+str(family)))
        card_id=f"P{num:02}"
        title_height=layout_text(im,cv["Name"],area,val(card_id+"_NAME"))
        layout_text(im,cv["Help"],area,val(card_id+"_HELP_LATE"),(0,max(239,215+title_height)))
        sw,sh=pair(cv["Shuffle"].get("Size"))
        sx,sy=anchored(cr,(sw,sh),cv["Shuffle"].get("Anchor"),(0,0))
        chip=(sx,sy,sw,sh)
        layout_image(im,cv["Shuffle"].find("Image"),chip)
        layout_image(im,cv["RefreshIcon"],chip)
    tabs=panel.findall("Stack")[-1]
    children=tabs.findall("Button")
    sizes=[pair(x.get("Size")) for x in children]; gap=int(tabs.get("Padding"))
    width=sum(size[0] for size in sizes)+gap*(len(children)-1)
    tx,ty=anchored(bounds,(width,sizes[0][1]),tabs.get("Anchor"),pair(tabs.get("Offset")))
    for i,(tab,size,key) in enumerate(zip(children,sizes,["DRAFT","OWNED","UI_LEDGER_TAB","UI_ODDS"])):
        tab_rect=(tx,ty,*size)
        layout_image(im,tab.find("Image"),tab_rect)
        if i==0:
            mark=tab.find("Box[@ID='DraftActive']")
            mw,mh=pair(mark.get("Size"))
            x,y=anchored(tab_rect,(mw,mh),mark.get("Anchor"),pair(mark.get("Offset")))
            im.paste(tuple(map(int,mark.get("Color").split(","))), (x,y,x+mw,y+mh))
        layout_text(im,tab.find("Label"),tab_rect,val(key))
        tx+=size[0]+gap
    # This caption is outside both game controls and is never shipped as game UI.
    caption="素材排版预览  ·  非游戏截图"
    d=ImageDraw.Draw(im)
    d.text((w//2,713),caption,font=font(17),fill="#a2b9b4",anchor="mm")
    im.convert("RGB").save(ROOT/"art/CHM_Interface_Preview.png")


if __name__=="__main__":
    main()
