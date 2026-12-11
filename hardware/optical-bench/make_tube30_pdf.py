"""镜腿短管 30×30 版 · A4 图纸（P1 光路1:1+零件；P2 1:1展开图）"""
import math, os
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
DPI = 300; MM = DPI / 25.4; PW, PH = 2480, 3508
INK=(24,25,28); GRAY=(110,112,118); LIGHT=(202,203,206); CUT=(20,20,22)
FOLD=(120,122,128); RED=(165,45,35); TEAL=(28,128,120); ACC=(30,110,150)
TF="/System/Library/Fonts/STHeiti Medium.ttc"; BF="/System/Library/Fonts/Hiragino Sans GB.ttc"

def F(pt,b=False): return ImageFont.truetype(TF if b else BF, max(int(pt*DPI/72),8))
def txt(d,x,y,s,pt=9,c=INK,b=False,a="la"):
    d.text((x*MM,y*MM),s,font=F(pt,b),fill=c,anchor=a)
def line(d,x0,y0,x1,y1,c=CUT,w=0.45,dash=None):
    p0=(x0*MM,y0*MM); p1=(x1*MM,y1*MM); px=max(int(w*MM),1)
    if not dash:
        d.line([p0,p1],fill=c,width=px); return
    L=math.hypot(p1[0]-p0[0],p1[1]-p0[1]); on,off=dash*MM,dash*0.8*MM; t=0.0
    while t<L:
        t2=min(t+on,L)
        d.line([(p0[0]+(p1[0]-p0[0])*t/L,p0[1]+(p1[1]-p0[1])*t/L),
                (p0[0]+(p1[0]-p0[0])*t2/L,p0[1]+(p1[1]-p0[1])*t2/L)],fill=c,width=px)
        t+=on+off
def pl(d,a,b,c=CUT,w=0.45,dash=None): line(d,a[0],a[1],b[0],b[1],c,w,dash)
def rect(d,x,y,w,h,o=CUT,lw=0.45):
    d.rectangle([x*MM,y*MM,(x+w)*MM,(y+h)*MM],outline=o,width=max(int(lw*MM),1))
def hatching(d,x,y,w,h,step=1.6):
    x0,y0,x1,y1=x*MM,y*MM,(x+w)*MM,(y+h)*MM; s=-(x1-x0)
    while s<(y1-y0)+(x1-x0):
        p0=(x0,y0+s); p1=(x1,y0+s+(x1-x0)); dx,dy=p1[0]-p0[0],p1[1]-p0[1]
        t0,t1=0.0,1.0; ok=True
        for p,q in ((-dx,p0[0]-x0),(dx,x1-p0[0]),(-dy,p0[1]-y0),(dy,y1-p0[1])):
            if abs(p)<1e-9:
                if q<0: ok=False; break
            else:
                r=q/p
                if p<0: t0=max(t0,r)
                else: t1=min(t1,r)
        if ok and t1>t0:
            d.line([(p0[0]+dx*t0,p0[1]+dy*t0),(p0[0]+dx*t1,p0[1]+dy*t1)],fill=(178,174,162),
                   width=max(int(step*0.18*MM),1))
        s+=step*MM
def page(t,s,n,total=2):
    img=Image.new("RGB",(PW,PH),(252,251,248)); d=ImageDraw.Draw(img)
    d.rectangle([40,40,PW-40,PH-40],outline=(226,224,218),width=2)
    txt(d,15,13,t,19,INK,True); txt(d,15,23,s,9,GRAY)
    txt(d,15,286,'镜腿短管 30×30 · 0.96" HUD',7.2,(150,150,154))
    txt(d,195,286,f"{n} / {total}",7.2,(150,150,154),a="ra")
    return img,d

E=(20,34); C=(-8,34); M=(-8,85); L=(11.2,85); S=(60,85)
TUBE=(-20,60,70,100)   # x0,x1,y0,y1（30 宽）

def page1():
    img,d=page("镜腿短管 30×30 · 俯视光路 1:1",
               "管截面 30×30（外），比 32×32 版窄 2、矮 2；屏 28.7 刚好塞下，镜片裁到 29.4",1)
    ox,oy=30,152
    def P(x,y): return (ox+(x+20), oy-(y-28))
    a,b=P(-20,70),P(60,66)
    d.rectangle([a[0]*MM,a[1]*MM,b[0]*MM,b[1]*MM],fill=(58,58,62))
    txt(d,P(30,64)[0],P(0,64)[1]+4,"镜腿",6.5,(140,140,145),a="ma")
    a,b=P(TUBE[0],TUBE[3]),P(TUBE[1],TUBE[2])
    d.rectangle([a[0]*MM,a[1]*MM,b[0]*MM,b[1]*MM],fill=(246,243,235),
                outline=(150,148,142),width=int(2*MM))
    txt(d,P(20,98)[0],P(0,98)[1]-6,"方管 30×30×80",7,GRAY,a="ma")
    pl(d,P(60,72),P(60,96),(28,32,42),1.8)
    txt(d,P(60,98)[0]+3,P(0,98)[1]+8,"OLED",6.5,INK,True)
    pl(d,P(11.2,70),P(11.2,98),(120,185,205),1.6)
    txt(d,P(11.2,68)[0]-4,P(0,68)[1]+12,"菲涅尔",6.2,(40,110,145),a="ma")
    pl(d,P(-15.5,94),P(-0.5,71),(60,60,66),2.2)
    pl(d,P(-15.5,94),P(-0.5,71),(150,200,220),0.8)
    txt(d,P(-8,98)[0],P(0,98)[1]-5.5,"折镜 45°",6.4,INK,True,a="ma")
    pl(d,P(-16.5,42.5),P(0.5,25.5),TEAL,2.2)
    pl(d,P(-16.5,42.5),P(0.5,25.5),(170,230,220),0.8)
    txt(d,P(-8,44)[0],P(0,44)[1]-5,"合光膜 45°",6.6,TEAL,True,a="ma")
    pl(d,P(-8,68),P(-8,38),(150,148,142),1.6,dash=1.2)
    txt(d,P(-9.5,48)[0],P(0,48)[1],"臂 36",5.8,(150,148,142))
    e=P(*E)
    d.ellipse([(e[0]-3.2)*MM,(e[1]-3.2)*MM,(e[0]+3.2)*MM,(e[1]+3.2)*MM],fill=(255,252,245),outline=INK,width=2)
    d.ellipse([(e[0]-0.9)*MM,(e[1]-0.9)*MM,(e[0]+0.9)*MM,(e[1]+0.9)*MM],fill=INK)
    txt(d,e[0]+4,e[1]+1,"眼",7,INK,True)
    for (x0,y0,x1,y1) in [(60,85,12,85),(12,85,-7,85),(-8,83,-8,40),(-6,34,17,34)]:
        d.line([P(x0,y0)[0]*MM,P(x0,y0)[1]*MM,P(x1,y1)[0]*MM,P(x1,y1)[1]*MM],fill=(215,125,30),width=2)
    txt(d,P(36,90)[0],P(0,90)[1],"48.8",6.6,GRAY,a="ma")
    txt(d,P(-2,74)[0],P(0,74)[1],"52",6.4,GRAY)
    txt(d,P(6,31)[0],P(0,31)[1]-4,"28",6.4,GRAY,a="ma")

    x0=128
    txt(d,x0,40,"零件表",11,INK,True)
    rows=[("T","方管","30×30×80，含折镜座"),("F","前盖","30×30"),("R","后盖+屏卡","30×30，开 28×28 窗"),
          ("W","45° 楔","30×30，粘折镜"),("A","合光臂","36×20，端头剪 45°"),
          ("C","合光板","34×28 亚克力+膜 30×22"),("S","鞍座","60×26，两条扎带槽")]
    yy=47
    for k,n,v in rows:
        txt(d,x0,yy,k,7,ACC,True); txt(d,x0+14,yy,n,7.4,INK); txt(d,x0+44,yy,v,6.8,(70,71,76)); yy+=6.4
    txt(d,x0,96,"关键数",11,INK,True)
    kn=[("屏→镜","48.8"),("镜→折镜","19.2"),("折镜→膜","51"),("膜→眼","28"),("管截面","30×30"),("管长","80"),("视场","24.5°×12.4°")]
    yy=103
    for k,v in kn:
        txt(d,x0,yy,k,6.8,GRAY); txt(d,x0+26,yy,v,7.2,INK,True); yy+=6

    txt(d,15,168,"装配（约 50 分钟）",11,INK,True)
    steps=["1 裁管条 120×80，折成 30 方管（内 29.6），粘接片贴内面；内壁开 8×8 出光窗。",
           "2 45° 楔粘在 x=−8，折镜 30×30 贴楔面（镜面朝后）；楔角要准，差 2° 就偏。",
           "3 菲涅尔裁到 29.4（只去边圈，别动纹路），x=11.2 处三点胶固定在管内。",
           "4 屏卡贴后盖内面，OLED 屏朝前；屏卡与后盖间垫片调 48.8；焊线从缺口出。",
           "5 前后盖封口；合光臂从出光窗伸出，端头 45° 斜面粘合光板。",
           "6 鞍座包住镜腿，方管粘在鞍座上；两条扎带固定。",
           "7 通电显示大字 F，眼在合光板后 28 看，微调臂长/倾角直到字居中。"]
    y=175
    for s in steps:
        txt(d,15,y,s,7.8,(58,59,64)); y+=6.2

    d.rounded_rectangle([15*MM,228*MM,195*MM,276*MM],radius=3*MM,fill=(246,243,234),
                        outline=(224,218,202),width=2)
    txt(d,19,232,"30×30 换来了什么、代价是什么",9,(140,100,40),True)
    txt(d,19,238,"矮 2mm：上沿从 +16 变 +15（眼高为 0），正面看只低一点点；窄 2mm 更贴身。",7.8,(90,80,60))
    txt(d,19,244,"代价：镜片 Ø30 塞不进 29.6 内腔，必须裁到 29.4；屏 28.7 只剩 0.45 边，装配要小心。",7.8,(90,80,60))
    txt(d,19,250,"折镜只能 30×30（对角 42 刚好），边缘会有轻微渐晕；要满视场就用 32 版。",7.8,(90,80,60))
    txt(d,19,256,"真正压高度不是靠缩管：把屏斜装 10–15°，或换 0.71\" 屏，才能把上沿压到 +10 以内。",7.8,(90,80,60))
    txt(d,19,262,"先纸管试光路：激光笔从屏位打进，看两次反射是否落在眼位；再装屏。",7.8,(90,80,60))
    txt(d,19,268,"管内涂黑、管口和臂加遮光；调焦垫片 ±2mm 对应虚像 1.5–3m。",7.8,(90,80,60))
    return img

def page2():
    img,d=page("1:1 展开图（裁切 + 折线）","A4 实际大小；实线裁、虚线折、灰面粘；尺寸 mm",2)
    ax,ay,tw,th=15,34,120,80
    rect(d,ax,ay,tw,th)
    for i in (30,60,90): line(d,ax+i,ay,ax+i,ay+th,FOLD,0.35,dash=1.4)
    wx,wy=ax+90+11,ay+12
    rect(d,wx,wy,8,8,o=RED,lw=0.5)
    txt(d,wx+9,wy+1,"8×8 出光窗",6.4,RED)
    d.rectangle([(ax+tw)*MM,(ay+2)*MM,(ax+tw+8)*MM,(ay+th-2)*MM],fill=(232,229,220),outline=CUT,width=2)
    hatching(d,ax+tw+0.8,ay+3,7.2,th-6,1.5)
    txt(d,ax,ay-6,"T  方管条  120 × 80（4×30，粘接片 8）",8.4,INK,True)
    txt(d,ax,ay+th+3,"自左向右：顶壁 / 外壁 / 底壁 / 内壁（内壁开窗）",6.6,GRAY)

    cx,cy=150,34
    rect(d,cx,cy,30,30); txt(d,cx,cy-5,"F 前盖 30×30",7.6,INK,True)
    rect(d,cx,cy+38,30,30); rect(d,cx+1,cy+39,28,28,o=RED,lw=0.5)
    txt(d,cx,cy+33,"R 后盖 30×30",7.6,INK,True); txt(d,cx+1,cy+61,"28×28 屏窗",6.2,RED)

    wx0,wy0=20,132
    rect(d,wx0,wy0,30,30); line(d,wx0,wy0,wx0+30,wy0+30,FOLD,0.35,dash=1.4)
    line(d,wx0,wy0+30,wx0+30,wy0,FOLD,0.35,dash=1.4)
    txt(d,wx0,wy0-5,"W 45° 楔 30×30",7.4,INK,True); txt(d,wx0,wy0+33,"折成三角柱，斜面朝后",6.2,GRAY)

    ax2,ay2=62,132
    rect(d,ax2,ay2,36,20); line(d,ax2+26,ay2,ax2+36,ay2+10,FOLD,0.35,dash=1.4)
    txt(d,ax2,ay2-5,"A 合光臂 36×20",7.4,INK,True); txt(d,ax2,ay2+23,"右端剪 45°，粘合光板",6.2,GRAY)
    rect(d,ax2+42,ay2,34,28); rect(d,ax2+48,ay2+3,30,22,o=RED,lw=0.5)
    txt(d,ax2+42,ay2-5,"C 合光板 34×28",7.4,INK,True); txt(d,ax2+48,ay2+12,"膜 30×22",6.2,RED)

    sx0,sy0=15,200
    rect(d,sx0,sy0,60,26)
    line(d,sx0,sy0+8.5,sx0+60,sy0+8.5,FOLD,0.35,dash=1.4)
    line(d,sx0,sy0+17.5,sx0+60,sy0+17.5,FOLD,0.35,dash=1.4)
    for xx in (sx0+12,sx0+42): rect(d,xx,sy0+3,6,3,o=RED,lw=0.5)
    txt(d,sx0,sy0-5,"S 鞍座 60×26（包住镜腿）",7.4,INK,True)
    txt(d,sx0,sy0+29,"两条 6×3 扎带槽",6.2,RED)

    y=246
    line(d,15,y,35,y,CUT,0.5); txt(d,38,y-2,"裁切线",7)
    line(d,60,y,80,y,FOLD,0.35,dash=1.4); txt(d,83,y-2,"折线",7)
    line(d,105,y,125,y,RED,0.45); txt(d,128,y-2,"定位/开孔",7)
    txt(d,15,256,"管条 120 = 4×30；粘接片 8 贴内面，成管内宽 29.6（0.2 卡纸）。",7.6,(70,71,76))
    txt(d,15,262,"内壁出光窗：距前缘 11mm、距底边 12mm，8×8；开好先用折镜比光斑。",7.6,(70,71,76))
    txt(d,15,268,"菲涅尔裁到 29.4：只去外圈飞边，不要切到纹路；裁完用卡尺量。",7.6,(70,71,76))
    return img

def main():
    pages=[page1(),page2()]
    path=os.path.join(OUT,"TempleTube30-A4.pdf")
    pages[0].save(path,"PDF",resolution=DPI,save_all=True,append_images=pages[1:])
    print("saved",path,round(os.path.getsize(path)/1e6,2),"MB")

if __name__=="__main__":
    main()
