"""Deterministic, local Rust-inspired motion assets; no network or private data."""
from functools import lru_cache
from math import cos, sin, tau, pi
from PIL import Image, ImageColor, ImageDraw, ImageFilter

BG = "#151412"
STEEL = "#36312B"
EDGE = "#776B59"
PANEL = "#24211D"
RED = "#CD412B"
GREEN = "#84CC16"
AMBER = "#D6A251"
WHITE = "#F4F1EA"
FRAMES = 24
MODELS = ("gate", "radio", "alarm", "identity", "radar", "room", "terminal", "contracts", "camp", "rules")


def kind_for(model, head, lines=(), instrument=None):
    h = str(head).upper()
    first = str(lines[0]).upper() if lines else ""
    if model == 0 and ("НАБОР ЗАКРЫТ" in h or first == "НАБОР ЗАКРЫТ"):
        return "gate_closed"
    if instrument or "ПОДДЕРЖК" in h or "ТИКЕТ" in h or "ОБРАЩЕН" in h:
        return "support"
    if "СЕЙФ" in h or "КОДОВ" in h:
        return "vault"
    if "ТОП" in h or "РЕЙТИНГ" in h or "СТАТИСТИК" in h or "АКТИВНОСТЬ" in h:
        return "chart"
    if "БУНКЕР FM" in h or "МУЗЫК" in h:
        return "music"
    if "ТУРНИР" in h or "КУБОК" in h:
        return "cup"
    if "АНТИРЕЙД" in h or "АТАКА НА МЕЙН" in h:
        return "alarm"
    if "КАЛЬКУЛЯТОР" in h:
        return "blueprint"
    if "ГОСТЕВАЯ" in h or "КПП" in h:
        return "gate"
    if "МОДЕРАЦ" in h or "НАКАЗАН" in h:
        return "shield"
    if "ЖУРНАЛ" in h or "ИСТОРИЯ" in h or "АРХИВ" in h:
        return "journal"
    if "УРОВЕНЬ" in h or "ОФОРМЛЕНИЕ" in h or "СКРАП" in h:
        return "medal"
    if "КОНТРАКТ" in h:
        return "contracts"
    if "КОМНАТ" in h or "ГОЛОС" in h:
        return "room"
    return MODELS[model % len(MODELS)]


def accent(kind):
    return GREEN if kind in ("gate", "radar", "room") else AMBER if kind in ("contracts", "chart", "cup", "camp", "medal") else RED


def _cinematic_backdrop(im, d, kind, j):
    """Give every icon a compact, cinematic poster treatment.

    The motion language is intentionally BUNKER-owned. It uses a dark steel
    surface, a warm signal colour and an animated light sweep. The result stays
    readable in Discord's small attachment preview while feeling more current
    than a flat grid card.
    """
    warm = Image.new("RGBA", im.size, (0, 0, 0, 0))
    glow = ImageDraw.Draw(warm)
    c = ImageColor.getrgb(accent(kind))
    sweep = int(36 + (j / FRAMES) * 295)
    glow.polygon(((sweep - 92, 0), (sweep - 52, 0), (sweep + 114, 350),
                  (sweep + 74, 350)), fill=(*c, 28))
    glow.line((28, 62, 324, 25), fill=(*c, 82), width=2)
    glow.line((24, 306, 326, 274), fill=(255, 255, 255, 30), width=1)
    warm = warm.filter(ImageFilter.GaussianBlur(10))
    im.paste(warm, (0, 0), warm)
    d = ImageDraw.Draw(im)
    # A thin upper rail and a moving scan beam make the frame feel alive even
    # when Discord has reduced the GIF preview size.
    d.line((27, 29, 323, 29), fill=EDGE, width=1)
    d.line((27, 31, 92, 31), fill=accent(kind), width=2)
    scan = 48 + (j * 11) % 254
    d.line((38, scan, 312, scan), fill="#ffffff18", width=1)
    d.line((42, scan + 1, 84, scan + 1), fill=accent(kind), width=2)
    return d


def draw_frame(kind, j, winter=False):
    a = tau*j/FRAMES
    pulse = (1-cos(a))/2
    im = Image.new("RGB", (350,350), BG)
    d = ImageDraw.Draw(im)
    c = accent(kind)
    d.rounded_rectangle((14,14,335,335), radius=3, fill=PANEL, outline=EDGE, width=2)
    for y in range(26,330,22):
        d.line((25,y,324,y),fill=STEEL)
    for x in range(26,330,22):
        d.line((x,25,x,324),fill=STEEL)
    d.rectangle((36,36,314,314),fill=BG,outline=STEEL,width=2)
    d = _cinematic_backdrop(im, d, kind, j)
    for x,y in ((24,24),(326,24),(24,326),(326,326)):
        d.ellipse((x-3,y-3,x+3,y+3),fill=EDGE)
    def rect(b,fill=STEEL,outline=EDGE,width=2):
        d.rectangle(b,fill=fill,outline=outline,width=width)
    def line(p,fill=c,width=3):
        d.line(p,fill=fill,width=width)
    def circle(x,y,r,fill=None,outline=EDGE,width=2):
        d.ellipse((x-r,y-r,x+r,y+r),fill=fill,outline=outline,width=width)
    def dot(x,y,r=4,fill=c):
        circle(x,y,r,fill,fill,1)
    def text_status(ok):
        # A visible status lamp; actual status is also printed in the card text.
        rect((151,48,199,62),BG,EDGE)
        d.rectangle((156,52,194,58),fill=GREEN if ok else RED)

    if kind in ("gate","gate_closed"):
        rect((64,73,286,277),STEEL)
        rect((76,86,274,264),"#10110E",EDGE)
        closed=kind=="gate_closed"
        gap=0 if closed else int(18+66*pulse)
        for left,right in ((79,175-gap),(175+gap,271)):
            if right>left:
                rect((left,88,right,262),"#4B443B",EDGE)
                for y in range(103,262,24):
                    line((left+3,y,right-3,y),"#24211D",2)
                line((right if left<175 else left,90,right if left<175 else left,260),RED if closed else GREEN,4)
        if closed:
            rect((152,164,198,202),"#29221B",RED,3)
            d.arc((160,142,190,181),180,360,fill=RED,width=5)
            dot(175,183,4,RED)
        else:
            line((145,181,166,200,209,147),GREEN,7)
        text_status(not closed)
    elif kind=="radar":
        circle(175,175,114,"#182017",EDGE)
        for r in (28,55,82,110):circle(175,175,r,None,"#47543B")
        line((65,175,285,175),"#47543B",1);line((175,65,175,285),"#47543B",1)
        d.pieslice((65,65,285,285),j*360/FRAMES-65,j*360/FRAMES,fill="#293A21")
        line((175,175,175+110*cos(a),175+110*sin(a)),GREEN,3)
        for x,y,k in ((133,113,0),(235,145,5),(120,230,9),(208,244,15)):
            dot(x,y,3+int(2*(1+sin(a+k))),GREEN if sin(a+k)>-.3 else "#49602E")
    elif kind=="alarm":
        for r in (75,94,113):circle(175,169,r,None,"#773329" if sin(a+r/40)>.1 else STEEL,3)
        rect((104,221,246,247),STEEL);rect((116,247,234,261),PANEL)
        d.rounded_rectangle((122,102,228,221),radius=40,fill="#70281F",outline=RED,width=4)
        x=175+int(34*cos(a));d.rounded_rectangle((x-10,116,x+10,207),radius=8,fill="#FF9D78")
        for k in range(6):
            t=a+k*tau/6;line((175+105*cos(t),169+105*sin(t),175+125*cos(t),169+125*sin(t)),RED,4)
    elif kind in ("terminal","support","journal","music"):
        rect((62,84,288,247),STEEL);rect((74,96,276,220),"#111910",EDGE)
        if kind in ("support","music"):
            if kind=="support":
                d.arc((101,109,249,245),190,350,fill=EDGE,width=5)
            for k in range(18):
                h=7+int(47*abs(sin(a+k*.75)))
                rect((84+k*10,166-h,90+k*10,166+h),c,c,1)
        else:
            for k in range(8):
                length=50+(k*43+j*7)%130
                line((88,110+k*13,88+length,110+k*13),GREEN if k==j%8 else "#45613B",3)
            y=99+(j*5)%117;line((76,y,274,y),c,2)
        dot(263,233,4,GREEN if pulse>.2 else EDGE)
        line((91,233,147,233),EDGE,3)
        rect((100,256,250,265),STEEL)
    elif kind=="identity":
        rect((65,100,285,248),STEEL);rect((76,112,148,207),PANEL)
        circle(112,139,17,EDGE,EDGE);d.polygon(((82,197),(87,174),(112,159),(137,174),(142,197)),fill=EDGE)
        for k in range(4):line((163,118+k*18,265-k%2*20,118+k*18),WHITE,3)
        rect((163,196,267,208),BG);d.rectangle((165,198,165+int(98*pulse),206),fill=c)
        line((77,225,270,225),EDGE,2);line((66,112+int(117*pulse),284,112+int(117*pulse)),RED,3)
    elif kind in ("contracts","rules"):
        rect((93,71,257,280),STEEL);rect((107,84,243,264),"#C1AF8D",EDGE)
        rect((145,58,205,96),"#4B443B")
        for k in range(5):
            y=116+k*30;rect((120,y,137,y+17),"#C1AF8D","#675D4E",1)
            line((150,y+5,226-(k%2)*18,y+5),"#675D4E",3)
            if k<=int(pulse*5):line((121,y+8,128,y+15,141,y-3),"#537229",3)
        if kind=="rules":circle(219,240,20,None,RED,4);line((207,240,216,248,231,231),RED,3)
    elif kind=="chart":
        line((75,85,75,270,280,270),EDGE,2)
        for k,h in enumerate((48,78,64,126,108,165)):
            x=91+30*k;hh=int(h*(.55+.45*pulse));rect((x,267-hh,x+17,267),RED if k==5 else "#5A5144",EDGE,1)
        pts=[(91,204),(122,180),(152,190),(183,138),(213,153),(263,84)]
        line(pts,AMBER,4);dot(*pts[int(j/4)%6],5,AMBER)
    elif kind=="vault":
        rect((65,66,285,286),STEEL);rect((79,80,271,272),PANEL)
        circle(171,175,71,"#353027",EDGE,4);circle(171,175,52,None,EDGE,2)
        for k in range(6):
            t=a+k*tau/6;line((171,175,171+56*cos(t),175+56*sin(t)),EDGE,7)
        circle(171,175,14,STEEL,EDGE,3);rect((244,120,258,158),BG);dot(251,131,4,GREEN if pulse>.6 else RED)
    elif kind in ("radio","room"):
        line((175,85,125,275,225,275,175,85),EDGE,5)
        line((143,210,207,210,151,170,199,170),EDGE,3)
        dot(175,85,7,c)
        for k in range(4):
            r=20+((j*4+k*24)%96)
            for start in (125,305):d.arc((175-r,85-r,175+r,85+r),start,start+90,fill=c,width=3)
        if kind=="room":
            rect((86,246,115,275),PANEL);rect((235,246,264,275),PANEL)
    elif kind=="camp":
        d.rectangle((57,80,293,268),fill="#3C2C20")
        circle(228,125+int(20*pulse),34,"#CF8E53","#CF8E53")
        d.polygon(((57,223),(110,146),(172,223),(218,170),(293,223),(293,268),(57,268)),fill="#24211D")
        rect((95,196,164,267),STEEL);rect((111,220,133,267),BG)
        d.polygon(((181,266),(190,229-int(9*pulse)),(203,250),(211,219-int(8*pulse)),(224,266)),fill=AMBER)
        line((174,269,231,269),EDGE,4)
    elif kind in ("cup","medal","shield"):
        if kind=="cup":
            d.arc((78,92,157,184),70,280,fill=EDGE,width=9);d.arc((193,92,272,184),260,470,fill=EDGE,width=9)
            d.polygon(((113,82),(237,82),(220,164),(195,192),(155,192),(130,164)),fill=AMBER,outline=EDGE)
            rect((166,189,184,239),EDGE);rect((125,239,225,260),STEEL)
        else:
            d.polygon(((175,66),(263,100),(250,214),(175,280),(100,214),(87,100)),fill=STEEL,outline=EDGE,width=4)
            circle(175,170,49,None,c,4);line((146,170,169,194,211,144),c,7)
        y=85+int(157*pulse);line((103,y,247,y),WHITE,2)
    elif kind=="blueprint":
        rect((82,88,268,262),"#1E2825",EDGE)
        for y in range(100,256,30):line((90,y,260,y),"#668076",1)
        for x in range(90,261,34):line((x,99,x,251),"#668076",1)
        rect((111,134,239,229),None,c,3);line((111,134,239,229),c,2)
        line((101,115,249,115),WHITE,2);dot(101+int(148*pulse),115,4,WHITE)
    # Put the light sweep above the symbol as a restrained translucent layer.
    # This is the visual signature of the new motion language, while the
    # low alpha keeps every status mark legible underneath it.
    sweep = Image.new("RGBA", im.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(sweep)
    rgb = ImageColor.getrgb(c)
    beam = int(20 + (j / FRAMES) * 350)
    sd.polygon(((beam - 42, 34), (beam - 17, 34), (beam + 72, 314),
                (beam + 47, 314)), fill=(*rgb, 23))
    im.paste(sweep, (0, 0), sweep)
    d = ImageDraw.Draw(im)
    scan = 50 + (j * 13) % 252
    d.line((38, scan, 312, scan), fill="#96a8b5", width=1)
    # A quiet, non-flashing progress strip makes each loop visible at small sizes.
    for k in range(FRAMES):
        x=42+k*11;d.rectangle((x,296,x+7,300),fill=c if k<=j else STEEL)
    if winter:
        # Snow stays on the outer frame so the functional symbol remains clear.
        for k in range(16):
            x = 25 + (k * 67 + j * 5) % 300
            y = 35 + (k * 43 + j * 9) % 270
            r = 1 if k % 3 else 2
            d.ellipse((x-r, y-r, x+r, y+r), fill="#d9f3ff")
        d.line((24, 20, 326, 20), fill="#d9f3ff", width=1)
    return im


@lru_cache(maxsize=6)
def frames(kind, winter=False):
    return tuple(draw_frame(kind,j,winter) for j in range(FRAMES))
