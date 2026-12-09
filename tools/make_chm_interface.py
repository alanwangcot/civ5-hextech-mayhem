"""Paint the BNW UI skin. Every atlas cell is addressed in native pixels by CHMDraft.xml."""
from math import cos, pi, sin
from pathlib import Path
from random import Random

from PIL import Image, ImageDraw


ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui"
BRASS, LIGHT, SHADE, INK = "#a38a58", "#f1d59b", "#61533e", "#101d23"
JADE = "#77cdc7"


def bevel(x, y, w, h, cut):
    return [(x+cut,y),(x+w-1-cut,y),(x+w-1,y+cut),(x+w-1,y+h-1-cut),
            (x+w-1-cut,y+h-1),(x+cut,y+h-1),(x,y+h-1-cut),(x,y+cut)]


def outline(pen, xy, color, width=1):
    pen.line(xy + [xy[0]], fill=color, width=width)


def metal(w, h, top, bottom, spread=2):
    rng = Random(w * 13 + h)
    im = Image.new("RGBA",(w,h))
    pixels = im.load()
    for y in range(h):
        t = y / max(1,h-1)
        line = rng.uniform(-.8,.8)
        for x in range(w):
            n = line + rng.uniform(-spread,spread)
            pixels[x,y] = tuple(max(0,min(255,round((1-t)*a+t*b+n))) for a,b in zip(top,bottom))+(255,)
    return im


def crystal(pen, x, y, radius):
    # Alternating facets catch light in the same direction as the brass bezel.
    def p(a,b): return (round(x+a*radius),round(y+b*radius))
    for points,col in [
        ([p(0,-1),p(-.62,-.25),p(0,.04)],"#c3fff3"),
        ([p(0,-1),p(.62,-.25),p(0,.04)],"#50c8c0"),
        ([p(-.62,-.25),p(0,.04),p(0,1)],"#3b8f91"),
        ([p(.62,-.25),p(0,.04),p(0,1)],"#1e555e")]:
        pen.polygon(points,fill=col)
    outline(pen,[p(0,-1),p(.62,-.25),p(0,1),p(-.62,-.25)],"#93ddcf")


def stud(d,x,y,r=2):
    d.polygon([(x,y-r),(x+r,y),(x,y+r),(x-r,y)],LIGHT)
    d.point((x,y+1),fill=BRASS)


def panel():
    im=metal(838,574,(24,43,46),(10,24,30))
    d=ImageDraw.Draw(im)
    header=metal(828,60,(38,66,68),(17,39,45))
    im.paste(header,(5,5))
    # Gold flutes bend around the title plate and into the outer rails.
    for mirror in (False,True):
        for i in range(4):
            def side(x): return 837-x if mirror else x
            d.line([(side(13+i*5),135-i*8),(side(13+i*5),77+i*2),
                    (side(27+i*5),63+i*2),(side(104-i*4),63+i*2)],
                   fill=("#776746","#665d44","#4e5241","#38473d")[i])
            d.line([(side(14+i*3),558-i*6),(side(14+i*3),542-i*6),
                    (side(30+i*3),526-i*6),(side(68+i*8),526-i*6)],fill=("#665e48","#555642","#424b3d","#39433a")[i])
        for yy in (82,489):
            stud(d,side(9),yy)
    # An asymmetrical engraved astrolabe. The faded lines remain behind the title and status.
    compass_x,compass_y=757,68
    for rr in (30,36,39,59,63,77,80,96,104,108):
        d.arc((compass_x-rr,compass_y-rr,compass_x+rr,compass_y+rr),185,356,fill="#47605c")
    for a in range(190,357,5):
        angle=a*pi/180; inner=77 if a%15==0 else 81
        d.line([(round(compass_x+r*cos(angle)),round(compass_y+r*sin(angle))) for r in (inner,86)],fill="#65776b")
    d.line((87,63,749,63),fill="#6d694f")
    d.line((100,65,739,65),fill="#152d32")
    d.line((84,526,754,526),fill="#445449")
    for r,col in [(24,"#b09661"),(22,"#3a3932"),(19,"#667363"),(16,"#142c32")]:
        outline(d,[(49+round(r*cos(i*pi/4)),34+round(r*sin(i*pi/4))) for i in range(8)],col)
    crystal(d,49,34,14)
    d.line((81,17,81,48),fill="#687260")
    for inset,cut,color in [(0,12,"#382f24"),(1,12,"#c4aa71"),(2,12,"#655d49"),
                            (4,12,"#233b3d"),(6,10,"#69654f")]:
        outline(d,bevel(inset,inset,838-2*inset,574-2*inset,cut),color)
    # Cut all four backing corners, including any engraving beyond the rim.
    mask=Image.new("L",im.size)
    ImageDraw.Draw(mask).polygon(bevel(0,0,838,574,12),fill=255)
    im.putalpha(mask)
    return im


def plate(w,h,mode):
    active=mode=="active"
    # The exit plate is bronze rather than teal: always enabled, and apart from the tabs.
    leave=mode.startswith("close")
    hover=mode in ("hover","close-hover")
    top,bottom=((38,101,98),(17,55,59)) if active else ((39,65,65),(15,34,41))
    if hover: top,bottom=(45,73,71),(24,47,50)
    if leave: top,bottom=((121,94,52),(66,49,28)) if hover else ((93,73,42),(49,37,23))
    im=metal(w,h,top,bottom)
    mask=Image.new("L",im.size)
    ImageDraw.Draw(mask).polygon(bevel(0,0,w,h,7),255)
    im.putalpha(mask)
    d=ImageDraw.Draw(im)
    outline(d,bevel(0,0,w,h,7), LIGHT if active or hover else (BRASS if leave else "#8f8868"))
    outline(d,bevel(2,2,w-4,h-4,6), "#66aba1" if active else ("#7c6741" if leave else "#445857"))
    d.line((13,h-4,w-14,h-4),fill=("#c9c58b" if active else ("#5f4b2c" if leave else "#344546")))
    if active:
        for x in (11,w-12): stud(d,x,h//2,2)
        d.line((w//2-17,h-2,w//2+17,h-2),fill=JADE)
    if leave:
        # A back arrow at the left edge says where the button goes.
        y=h//2
        d.polygon([(12,y),(19,y-6),(19,y+6)],fill=LIGHT)
        d.rectangle((19,y-2,26,y+1),fill=LIGHT)
    return im


def row_style(h,kind):
    edge={"owned":(30,59,63),"player":(31,62,66),"target":(31,58,61)}[kind]
    im=metal(770,h,edge,(16,37,43))
    d=ImageDraw.Draw(im)
    d.line((1,0,756,0,768,12), fill="#6c705b")
    for i in range(3):
        d.line((753+i*5,3,765+i*5,15,765+i*5,22),fill="#465c56")
    seat=246 if kind=="player" else (195 if kind=="owned" else 613)
    d.line((seat,6,seat,h-7),fill="#52665f")
    if kind=="player": d.line((505,10,505,h-11),fill="#384f50")
    if kind=="target":
        outline(d,bevel(8,5,72,74,6),"#6c7e70")
    if kind=="owned":
        outline(d,bevel(7,5,37,37,7),"#738578")
    if kind=="player":
        outline(d,bevel(8,7,40,42,8),"#899077")
    # The row grows for long copy. Fade the decoration into the XML base fill.
    alpha=Image.new("L",im.size,255); ad=ImageDraw.Draw(alpha)
    for yy in range(h-8,h): ad.line((0,yy,769,yy),fill=round((h-1-yy)*255/8))
    im.putalpha(alpha)
    return im


def make_atlas():
    atlas=Image.new("RGBA",(1024,1024))
    for pos,art in [((0,0),panel()),((0,582),plate(186,34,"off")),
                    ((192,582),plate(186,34,"active")),((384,582),plate(186,34,"hover")),
                    ((576,582),plate(150,34,"close")),((732,582),plate(150,34,"close-hover")),((0,622),plate(180,40,"off")),
                    ((184,622),plate(180,40,"hover")),((0,672),row_style(48,"owned")),
                    ((0,724),row_style(68,"player")),((0,798),row_style(84,"target")),
                    ((0,890),plate(146,36,"off")),((150,890),plate(146,36,"hover"))]:
        atlas.paste(art,pos)
    # A narrow open-outline rollover for card interactions, without an opaque veil over the art.
    d=ImageDraw.Draw(atlas)
    for start,sx,sy in [((772,634),1,1),((1023,634),-1,1),((772,1013),1,-1),((1023,1013),-1,-1)]:
        x,y=start
        d.line([(x,y+12*sy),(x,y+5*sy),(x+5*sx,y),(x+25*sx,y)],fill=LIGHT,width=2)
    crystal(d,320,907,7)
    atlas.save(UI / "CHM_Interface.dds")


def card_frames():
    source=Image.open(ROOT/"art/CHM_TierFrames.png").convert("RGBA")
    palettes=[("#60797b","#b1c4bb",(22,38,46),(17,27,38)),("#91723e","#d2be83",(34,35,39),(22,27,37)),
              ("#8175a4","#cfc4f1",(34,34,53),(23,28,42))]
    for i,(edge,highlight,top,bottom) in enumerate(palettes):
        crop=source.crop((round(source.width*i/3),0,round(source.width*(i+1)/3),source.height))
        frame=crop.resize((256,384),Image.Resampling.LANCZOS)
        foot=frame.crop((0,333,256,384)).resize((256,25),Image.Resampling.LANCZOS)
        frame.paste(frame.crop((0,290,256,316)),(0,333))
        frame.paste(foot,(0,359))
        d=ImageDraw.Draw(frame)
        # A softly materialed inset makes the painted frame, square vignette and type a single piece.
        inner=metal(212,316,top,bottom,1.5)
        mask=Image.new("L",inner.size);ImageDraw.Draw(mask).polygon(bevel(0,0,212,316,12),255)
        frame.paste(inner,(22,43),mask)
        outline(d,bevel(22,43,212,316,12),edge)
        outline(d,bevel(60,45,136,136,5),edge)
        d.rectangle((63,48,192,177),outline=highlight)
        # Small gilded flutes and lozenge under the family line, contrasted with clear body text.
        for left in (True,False):
            sx=1 if left else -1; start=26 if left else 229
            for j in range(3):
                d.line([(start,104+j*7),(start+sx*(6+j*4),104+j*7),
                        (start+sx*(14+j*4),112+j*7),(start+sx*30,112+j*7)],fill=edge)
        d.line((41,208,118,208),fill=edge)
        d.line((137,208,214,208),fill=edge)
        d.polygon([(127,205),(131,208),(127,211),(123,208)],fill=highlight)
        padded=Image.new("RGBA",(256,512));padded.paste(frame,(0,0))
        padded.save(UI/f"CHM_Frame{i}.dds")


if __name__=="__main__":
    make_atlas()
    card_frames()
    from make_chm_controls import prism_passes
    prism_passes()
