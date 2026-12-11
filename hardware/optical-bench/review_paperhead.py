"""对比：纸管方案的膜平面 vs 正确位置"""
import math, os
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
S = 2
W, H = 1700, 1220
INK = (26, 27, 30); GRAY = (110, 112, 118); RED = (175, 50, 38)
TEAL = (28, 128, 120); ORG = (210, 120, 28); ACC = (30, 110, 150)
BG = (250, 249, 246)
TF = "/System/Library/Fonts/STHeiti Medium.ttc"
BF = "/System/Library/Fonts/Hiragino Sans GB.ttc"

def F(pt, b=False): return ImageFont.truetype(TF if b else BF, int(pt * S))
def txt(d, x, y, s, pt=18, c=INK, b=False, anchor="la"):
    d.text((x * S, y * S), s, font=F(pt, b), fill=c, anchor=anchor)

def line(d, a, b, c=INK, w=2.4, dash=None):
    p0=(a[0]*S,a[1]*S); p1=(b[0]*S,b[1]*S)
    if not dash:
        d.line([p0,p1], fill=c, width=int(w*S)); return
    L=math.hypot(p1[0]-p0[0],p1[1]-p0[1]); on,off=dash*S,dash*0.8*S; t=0
    while t<L:
        t2=min(t+on,L)
        d.line([(p0[0]+(p1[0]-p0[0])*t/L,p0[1]+(p1[1]-p0[1])*t/L),
                (p0[0]+(p1[0]-p0[0])*t2/L,p0[1]+(p1[1]-p0[1])*t2/L)], fill=c, width=int(w*S))
        t+=on+off

def arrow(d,a,b,c,w=2.4):
    d.line([(a[0]*S,a[1]*S),(b[0]*S,b[1]*S)],fill=c,width=int(w*S))
    ang=math.atan2(b[1]-a[1],b[0]-a[0])
    for s in (0.45,-0.45):
        d.line([(b[0]*S,b[1]*S),((b[0]-8*math.cos(ang+s))*S,(b[1]-8*math.sin(ang+s))*S)],fill=c,width=int(w*S))

def panel(ox, oy, s):
    def P(x,z): return (ox+(x+25)*s, oy-z*s)
    return P

def tube(d,P,height,eye_z,win_r=13,world_open=61.5,film_plane=72.5,lens_z=52.5,ok=False):
    # 管壁 x=0, x=32, 底 z=0
    line(d,P(0,0),P(0,height),INK,3)
    line(d,P(32,0),P(32,height),INK,3)
    line(d,P(0,0),P(32,0),INK,3)
    # 眼窗
    line(d,P(0,eye_z-win_r),P(0,eye_z+win_r),(255,255,255),6)
    line(d,P(0,eye_z-win_r),P(0,eye_z+win_r),(90,150,175),3)
    # W 壁开口
    line(d,P(32,world_open),P(32,height),(255,255,255),6)
    line(d,P(32,world_open),P(32,height),(150,150,150),2,dash=5)
    # 膜
    z0=film_plane; z1=film_plane-32
    line(d,P(0,z0),P(32,z1),TEAL,7)
    line(d,P(0,z0),P(32,z1),(170,230,220),2.5)
    # 透镜
    line(d,P(10,lens_z),P(22,lens_z),(110,180,205),6)
    # 屏
    line(d,P(6,4),P(26,4),(30,34,44),7)
    return

def main():
    img=Image.new("RGB",(W*S,H*S),BG); d=ImageDraw.Draw(img,"RGBA")
    txt(d,60,34,"纸管方案：一个几何要先修",34,INK,True)
    txt(d,62,88,"膜平面写的是 x+z=72.5，但光轴在管中心 x=16，反射点就落在 z=56.5 —— 比眼窗中心低 16mm",18,GRAY)
    d.line([(60,124),(560,124)],fill=INK,width=3)

    # 左：现状
    s=7.4; P1=panel(90,900,s)
    tube(d,P1,75,72.5,film_plane=72.5)
    # 眼
    e=P1(-20,72.5)
    d.ellipse([(e[0]-5)*S,(e[1]-5)*S,(e[0]+5)*S,(e[1]+5)*S],fill=(255,252,245),outline=INK,width=2*S)
    d.ellipse([(e[0]-1.3)*S,(e[1]-1.3)*S,(e[0]+1.3)*S,(e[1]+1.3)*S],fill=INK)
    # 光路
    arrow(d,P1(16,6),P1(16,56.5),ORG,2.6)
    arrow(d,P1(16,56.5),P1(1.5,56.5),ORG,2.6)
    # 红叉
    c=P1(1.5,56.5)
    for dx in (-1,1):
        d.line([(c[0]-9*S,c[1]-9*S),(c[0]+9*S,c[1]+9*S)],fill=RED,width=3*S)
        d.line([(c[0]-9*S,c[1]+9*S),(c[0]+9*S,c[1]-9*S)],fill=RED,width=3*S)
    txt(d,90,150,"现状：反射点被墙挡住",21,RED,True)
    txt(d,90,930,"· 光在 z=56.5 反射，眼窗 59.5–85.5，差 3mm 就开始挡",15,(80,80,86))
    txt(d,90,958,"· 眼盒只剩 ~3mm（作者自己也标了）",15,(80,80,86))
    txt(d,90,986,"· 世界光大多从膜上方绕过 → 叠加区只剩一条窄带",15,(80,80,86))
    txt(d,90,1014,"· 膜几乎贴在透镜上（只高 4mm）",15,(80,80,86))
    # 标注
    txt(d,P1(0,80)[0]-6,P1(0,80)[1]-24,"眼窗 Ø26",14,(90,150,175),True,anchor="rm")
    txt(d,P1(16,46)[0]+10,P1(16,46)[1],"透镜 z=52.5",13,(90,150,175))
    txt(d,P1(20,50)[0]+40,P1(20,50)[1]-46,"膜 x+z=72.5",13,TEAL,True)

    # 右：修正
    P2=panel(920,900,s)
    tube(d,P2,92,72.5,film_plane=88.5)
    e2=P2(-20,72.5)
    d.ellipse([(e2[0]-5)*S,(e2[1]-5)*S,(e2[0]+5)*S,(e2[1]+5)*S],fill=(255,252,245),outline=INK,width=2*S)
    d.ellipse([(e2[0]-1.3)*S,(e2[1]-1.3)*S,(e2[0]+1.3)*S,(e2[1]+1.3)*S],fill=INK)
    arrow(d,P2(16,6),P2(16,72.5),ORG,2.6)
    arrow(d,P2(16,72.5),P2(-19,72.5),ORG,2.6)
    txt(d,900,150,"修正：膜平面抬到 x+z≈88.5",21,(30,120,80),True)
    txt(d,900,930,"· 反射点正好在眼窗中心 z=72.5，眼盒回到 ~10mm",15,(80,80,86))
    txt(d,900,958,"· 世界光穿过膜（W 壁开口 z>61.5 全在膜上）",15,(80,80,86))
    txt(d,900,986,"· 管高从 75 加到 ~92，其它零件不用动",15,(80,80,86))
    txt(d,900,1014,"· 透镜到膜 20mm，膜到眼 20mm，和台架一致",15,(80,80,86))
    txt(d,P2(0,80)[0]-6,P2(0,80)[1]-24,"眼窗 Ø26",14,(90,150,175),True,anchor="rm")
    txt(d,P2(16,46)[0]+10,P2(16,46)[1],"透镜 z=52.5",13,(90,150,175))
    txt(d,P2(20,60)[0]+24,P2(20,60)[1]-20,"膜 x+z=88.5",13,TEAL,True)

    # 底部：借鉴清单
    y=1080
    d.line([(60,y-16),(1640,y-16)],fill=(226,224,218),width=2)
    txt(d,60,y,"值得直接抄的：方形纸管（自支撑/遮光）、滑环+垫片调焦、双环夹透镜、翼片自定位 45°、转印法、F 字样校验镜像。",15,(70,71,76))
    txt(d,60,y+34,"另：0.2mm 卡纸管偏软，翼片托硬片会垂 —— 建议 E/W 两壁各贴第二层，或直接上 0.5mm 卡。",15,(70,71,76))
    img=img.resize((W,H),Image.LANCZOS)
    img.save(os.path.join(OUT,"review-paperhead.png"))
    print("saved")

if __name__=="__main__":
    main()
