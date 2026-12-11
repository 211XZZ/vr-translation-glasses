"""模块在整副眼镜上的位置：正视 + 俯视（带尺寸）"""
import math, os
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out", "renders")
S = 2
W, H = 2000, 2150
INK=(24,25,28); GRAY=(108,110,116); RED=(170,50,38); TEAL=(28,128,120)
ACC=(30,110,150); CARD=(214,190,150); GLASS=(210,220,224); BG=(250,249,246)
TF="/System/Library/Fonts/STHeiti Medium.ttc"; BF="/System/Library/Fonts/Hiragino Sans GB.ttc"

def F(pt,b=False): return ImageFont.truetype(TF if b else BF, int(pt*S))
def txt(d,x,y,s,pt=18,c=INK,b=False,a="la"):
    d.text((x*S,y*S),s,font=F(pt,b),fill=c,anchor=a)
def line(d,a,b,c=INK,w=2,dash=None):
    p0=(a[0]*S,a[1]*S); p1=(b[0]*S,b[1]*S)
    if not dash:
        d.line([p0,p1],fill=c,width=int(w*S)); return
    L=math.hypot(p1[0]-p0[0],p1[1]-p0[1]); on,off=dash*S,dash*0.8*S; t=0
    while t<L:
        t2=min(t+on,L)
        d.line([(p0[0]+(p1[0]-p0[0])*t/L,p0[1]+(p1[1]-p0[1])*t/L),
                (p0[0]+(p1[0]-p0[0])*t2/L,p0[1]+(p1[1]-p0[1])*t2/L)],fill=c,width=int(w*S))
        t+=on+off
def rrect(d,x0,y0,x1,y1,r,c,fill=None,w=2,dash=None):
    x0,x1=sorted((x0,x1)); y0,y1=sorted((y0,y1))
    if dash:
        # 简单虚线矩形
        for a,b in [((x0,y0),(x1,y0)),((x1,y0),(x1,y1)),((x1,y1),(x0,y1)),((x0,y1),(x0,y0))]:
            line(d,a,b,c,w,dash)
        return
    d.rounded_rectangle([x0*S,y0*S,x1*S,y1*S],radius=r*S,outline=c,fill=fill,width=int(w*S))

def rect2(d,a,b,fill=None,outline=None,w=0):
    x0,x1=sorted((a[0],b[0])); y0,y1=sorted((a[1],b[1]))
    d.rectangle([x0*S,y0*S,x1*S,y1*S],fill=fill,outline=outline,width=int(w*S) if w else 0)


def main():
    img=Image.new("RGB",(W*S,H*S),BG); d=ImageDraw.Draw(img,"RGBA")
    txt(d,60,34,"短管模块在眼镜上的位置",38,INK,True)
    txt(d,62,92,"按镜腿 140、镜片 52×40 画；你的眼镜如果尺寸不同，告诉我我改",20,GRAY)
    d.line([(60,128),(520,128)],fill=INK,width=3)

    # ---------- 正视图 ----------
    s=7.2; fx0, fy0 = 90, 730
    def FA(y,z): return (fx0+(105-y)*s, fy0-(z+40)*s)
    txt(d,110,150,"正视（从眼睛方向看）",24,INK,True)
    # 镜片
    for sy in (1,-1):
        a=FA(sy*10,20); b=FA(sy*62,-20)
        rrect(d,a[0],a[1],b[0],b[1],6*S,(150,175,185),fill=(236,244,246),w=2)
    # 镜桥
    a=FA(-10,14); b=FA(10,8)
    rect2(d,a,b,(226,232,236),(150,175,185),2)
    # 镜腿（正视看是一条竖条，在镜片外）
    for sy in (1,-1):
        a=FA(sy*68,-20); b=FA(sy*64,20)
        rect2(d,a,b,(60,62,66))
    # 模块（前端面 32×32）+ 后面 80 长的虚线
    a=FA(70,16); b=FA(102,-16)
    rrect(d,a[0],a[1],b[0],b[1],3*S,(150,148,142),fill=(238,232,218),w=2)
    txt(d,(a[0]+b[0])/2,(a[1]+b[1])/2-6,"模块",18,INK,True,a="mm")
    txt(d,(a[0]+b[0])/2,a[1]-14,"右镜腿",14,(120,90,50),a="mm")
    txt(d,(a[0]+b[0])/2,(a[1]+b[1])/2+16,"32×32",15,GRAY,a="mm")
    # 合光板（45° 投影 21 宽 × 30 高）
    a=FA(34-10.5,-15); b=FA(34+10.5,15)
    rrect(d,a[0],a[1],b[0],b[1],2*S,TEAL,fill=(225,245,240),w=2)
    txt(d,a[0]-6,(a[1]+b[1])/2,"合光板",16,TEAL,True,a="rm")
    # 眼
    e=FA(34,0)
    d.ellipse([(e[0]-5)*S,(e[1]-5)*S,(e[0]+5)*S,(e[1]+5)*S],fill=(248,236,232),outline=(160,70,55),width=2*S)
    txt(d,e[0],e[1]-14,"眼",14,(160,70,55),a="ms")
    # 横向尺寸：镜片外沿 62 → 模块内沿 70
    p1=FA(62,-40); p2=FA(70,-40)
    line(d,(p1[0],p1[1]+40*S),(p2[0],p2[1]+40*S),GRAY,1)
    txt(d,(p1[0]+p2[0])/2,p1[1]+46*S,"8",14,GRAY,a="ma")
    # 模块高度
    p1=FA(102,16); p2=FA(102,-16)
    line(d,(p1[0]+18*S,p1[1]),(p2[0]+18*S,p2[1]),GRAY,1)
    txt(d,p1[0]+24*S,(p1[1]+p2[1])/2,"32",14,GRAY,a="lm")
    txt(d,110,790,"模块在右镜腿外侧：比镜片外沿再往外 8mm，上沿高出镜片 16mm、下沿低 16mm",17,(80,80,86))

    # ---------- 俯视图 ----------
    s2=6.4; tx0, ty0 = 110, 2060
    def TA(x,y): return (tx0+(x+25)*s2, ty0-(y+75)*s2)
    txt(d,110,900,"俯视（从上往下看）",24,INK,True)
    # 镜片（俯视是两条线）
    for sy in (1,-1):
        a=TA(0,sy*10); b=TA(0,sy*62)
        line(d,a,b,(150,175,185),4)
    # 鼻桥
    a=TA(0,-10); b=TA(0,10); line(d,a,b,(150,175,185),4)
    # 镜腿
    for sy in (1,-1):
        a=TA(0,sy*66); b=TA(140,sy*68)
        line(d,a,b,(60,62,66),7)
    # 模块
    a=TA(-20,70); b=TA(60,102)
    rrect(d,a[0],a[1],b[0],b[1],3*S,(150,148,142),fill=(238,232,218),w=2)
    txt(d,(a[0]+b[0])/2,(a[1]+b[1])/2-8,"方管 32×32×80",19,INK,True,a="mm")
    txt(d,(a[0]+b[0])/2,(a[1]+b[1])/2+16,"纸板/3D 打印",14,GRAY,a="mm")
    # 折镜
    a=TA(-8,86); 
    line(d,(a[0]-9*s2,a[1]-9*s2),(a[0]+9*s2,a[1]+9*s2),(60,60,66),6)
    txt(d,a[0]+12*s2,a[1]-8*s2,"折镜 45°",13,INK,True)
    # 合光臂 + 合光板
    a=TA(-8,70); b=TA(-8,34)
    line(d,a,b,(150,148,142),5,dash=3)
    txt(d,a[0]+6*S,(a[1]+b[1])/2,"臂 36",13,(150,148,142),a="lm")
    c=TA(-8,34)
    line(d,(c[0]-10*s2,c[1]-10*s2),(c[0]+10*s2,c[1]+10*s2),TEAL,6)
    txt(d,c[0]-12*s2,c[1]-12*s2,"合光板 45°",15,TEAL,True,a="rm")
    # 眼
    e=TA(20,34)
    d.ellipse([(e[0]-5)*S,(e[1]-5)*S,(e[0]+5)*S,(e[1]+5)*S],fill=(248,236,232),outline=(160,70,55),width=2*S)
    txt(d,e[0]+8*S,e[1]+2*S,"眼",14,(160,70,55))
    # 尺寸：外挂 32
    p1=TA(70,108); p2=TA(102,108)
    line(d,(p1[0],p1[1]-26*S),(p2[0],p2[1]-26*S),GRAY,1)
    txt(d,(p1[0]+p2[0])/2,p1[1]-32*S,"外挂 32",14,GRAY,a="ma")
    # 长度 80
    p1=TA(-20,108); p2=TA(60,108)
    line(d,(p1[0],p1[1]-48*S),(p2[0],p2[1]-48*S),GRAY,1)
    txt(d,(p1[0]+p2[0])/2,p1[1]-54*S,"80（铰链前 20 + 后 60）",14,GRAY,a="ma")
    txt(d,110,2075,"模块贴在右镜腿外侧，从铰链前 20mm 一直到耳前 60mm；合光臂从内侧壁伸出 36mm，落在右眼前 8mm（镜片平面之前）",17,(80,80,86))
    txt(d,110,2105,"正视图里模块上沿比镜片上沿高 16mm —— 这是它最显眼的地方；嫌高可以把管截面压到 30×30，或把屏斜装",17,(80,80,86))

    img=img.resize((W,H),Image.LANCZOS)
    p=os.path.join(OUT,"module-placement.png"); img.save(p); print("saved",p)

if __name__=="__main__":
    main()
