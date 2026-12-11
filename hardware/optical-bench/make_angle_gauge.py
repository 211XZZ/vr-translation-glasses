"""45°/90° 角度卡 + 距离刻度 · A4 1:1"""
import math, os
from PIL import Image, ImageDraw, ImageFont
HERE=os.path.dirname(os.path.abspath(__file__)); OUT=os.path.join(HERE,"out")
DPI=300; MM=DPI/25.4; PW,PH=2480,3508
INK=(24,25,28); GRAY=(110,112,118); RED=(165,45,35); TEAL=(28,128,120); ACC=(30,110,150)
TF="/System/Library/Fonts/STHeiti Medium.ttc"; BF="/System/Library/Fonts/Hiragino Sans GB.ttc"
def F(pt,b=False): return ImageFont.truetype(TF if b else BF, max(int(pt*DPI/72),8))
def txt(d,x,y,s,pt=9,c=INK,b=False,a="la"):
    d.text((x*MM,y*MM),s,font=F(pt,b),fill=c,anchor=a)
def line(d,x0,y0,x1,y1,c=INK,w=0.5,dash=None):
    p0=(x0*MM,y0*MM); p1=(x1*MM,y1*MM); px=max(int(w*MM),1)
    if not dash: d.line([p0,p1],fill=c,width=px); return
    L=math.hypot(p1[0]-p0[0],p1[1]-p0[1]); on,off=dash*MM,dash*0.8*MM; t=0
    while t<L:
        t2=min(t+on,L)
        d.line([(p0[0]+(p1[0]-p0[0])*t/L,p0[1]+(p1[1]-p0[1])*t/L),
                (p0[0]+(p1[0]-p0[0])*t2/L,p0[1]+(p1[1]-p0[1])*t2/L)],fill=c,width=px)
        t+=on+off
img=Image.new("RGB",(PW,PH),(252,251,248)); d=ImageDraw.Draw(img)
d.rectangle([40,40,PW-40,PH-40],outline=(226,224,218),width=2)
txt(d,15,12,"角度卡 · 45° / 90° / 距离刻度",20,INK,True)
txt(d,15,22,"A4 实际大小打印（100%），沿实线剪下；先量下面 50mm 校准线",9.5,GRAY)

# 50mm 校准
line(d,15,32,65,32,INK,0.8)
for i in range(0,51,5):
    line(d,15+i,32,15+i,29.5 if i%10 else 27.5,INK,0.5)
    if i%10==0: txt(d,15+i,33.5,str(i),6.2,GRAY,a="ma")
txt(d,68,30.5,"50 mm 校准线",8,GRAY)

# 45° 三角（直角边 60）
ox,oy=30,70
line(d,ox,oy,ox+60,oy,INK,0.6)          # 水平直角边
line(d,ox,oy,ox,oy+60,INK,0.6)          # 垂直直角边
line(d,ox,oy+60,ox+60,oy,INK,0.6)       # 斜边
txt(d,ox+2,oy-6,"45° 卡（斜边贴镜面/膜，直角边对光轴）",8.4,INK,True)
txt(d,ox+30,oy+8,"剪下来，斜边卡在镜面上",7.6,GRAY,a="ma")
txt(d,ox+30,oy+16,"直角边贴管壁/光轴",7.6,GRAY,a="ma")
txt(d,ox+34,oy+30,"45°",14,TEAL,True)

# 90° 角尺（L 形）
sx,sy=120,70
line(d,sx,sy,sx+60,sy,INK,0.6)
line(d,sx,sy,sx,sy+60,INK,0.6)
line(d,sx+9,sy+9,sx+9,sy,INK,0.4)
line(d,sx+9,sy+9,sx,sy+9,INK,0.4)
txt(d,sx,sy-6,"90° 角尺（查方管四个角）",8.4,INK,True)
txt(d,sx+30,sy+40,"90°",14,ACC,True,a="ma")

# 距离刻度条（0..60，标 20/28/48.8）
rx,ry=30,160
line(d,rx,ry,rx+62,ry,INK,0.6)
for i in range(0,61,2):
    h=3.2 if i%10==0 else (2.2 if i%5==0 else 1.4)
    line(d,rx+i,ry,rx+i,ry-h,INK,0.4)
    if i%10==0: txt(d,rx+i,ry+1.5,str(i),5.8,GRAY,a="ma")
for v,lab in ((20,"膜→眼 20"),(28,"透镜→膜 28"),(48.8,"屏→镜 48.8")):
    line(d,rx+v,ry,rx+v,ry+7,RED,0.7)
    txt(d,rx+v,ry+8.5,lab,6.4,RED,a="ma")
txt(d,rx,ry-8,"距离刻度条（mm）：剪下来贴到管壁上量",8.4,INK,True)
txt(d,110,180,"用法：把 0 对准管前端或屏面，直接读三个关键距离。",7.6,GRAY)

# 怎么用
y=205
txt(d,15,y,"怎么用（三步）",12,INK,True); y+=7
steps=["1  先用 90° 角尺查方管：四个角都贴平，管才是方的；歪一个角，光路就偏 2–3°。",
       "2  把 45° 卡的斜边贴在折镜/合光板表面，另一条直角边贴管壁或光轴：能贴平 = 45°；有缝 = 角度偏了，缝越大偏得越多。",
       "3  距离刻度条贴在管壁上：0 对屏面，读 48.8（菲涅尔）、20/28（膜）。差 1mm 虚像就从 2m 变成 1.7m。"]
for s in steps:
    txt(d,15,y,s,8.4,(58,59,64)); y+=6

# 拍照检查
y+=3
txt(d,15,y,"想让我看角度，拍这三张（手机就行）",12,INK,True); y+=7
shots=["① 正侧面：手机和光轴一样高，镜头垂直于光路平面，画面里带一把尺；",
       "② 正上方：从管子正上方往下拍，看屏和透镜是不是平行；",
       "③ 正面：对着管子前端拍，看折镜是不是 45°、有没有歪。"]
for s in shots:
    txt(d,15,y,s,8.4,(58,59,64)); y+=6
txt(d,15,y+2,"别用斜 45° 的俯拍照量角度——透视会把 45° 看成 30° 或 60°。",8.6,RED,True)

d.rounded_rectangle([15*MM,250*MM,195*MM,272*MM],radius=3*MM,fill=(246,243,234),outline=(224,218,202),width=2)
txt(d,19,254,"判断标准（肉眼版）",9,(140,100,40),True)
txt(d,19,260,"· 屏面和透镜面必须平行：从正上方看，屏是一条线、透镜也是一条线 → 平行；两者交叉 → 歪了。",8,(90,80,60))
txt(d,19,266,"· 折镜把光拐 90°：管子轴线、折镜面、出光方向三者应成 45°/45°；肉眼看不准就用上面的卡。",8,(90,80,60))
img.save(os.path.join(OUT,"AngleGauge-A4.pdf"),"PDF",resolution=DPI)
print("saved")
