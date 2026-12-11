"""小白装配卡 · 1 页 A4"""
import os
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
DPI = 300; MM = DPI / 25.4; PW, PH = 2480, 3508
INK=(24,25,28); GRAY=(105,107,113); ACC=(30,110,150); RED=(165,45,35)
TF="/System/Library/Fonts/STHeiti Medium.ttc"; BF="/System/Library/Fonts/Hiragino Sans GB.ttc"

def F(pt,b=False): return ImageFont.truetype(TF if b else BF, max(int(pt*DPI/72),8))
def txt(d,x,y,s,pt=9,c=INK,b=False,a="la"):
    d.text((x*MM,y*MM),s,font=F(pt,b),fill=c,anchor=a)
def box(d,x,y,w,h,c=(150,150,155),lw=0.4):
    d.rectangle([x*MM,y*MM,(x+w)*MM,(y+h)*MM],outline=c,width=max(int(lw*MM),1))

img=Image.new("RGB",(PW,PH),(252,251,248)); d=ImageDraw.Draw(img)
d.rectangle([40,40,PW-40,PH-40],outline=(226,224,218),width=2)
txt(d,15,12,"短管 v4 · 小白装配卡",20,INK,True)
txt(d,15,22,"照着做，每步做完打个勾；没打勾之前不要往下走",9.5,GRAY)

# 准备
y=34
txt(d,15,y,"一、先准备这些",12,INK,True); y+=6
prep=["打印好的 3 页 A4（打印时选 100% / 实际大小，先量 50mm 校准线）",
      "0.2mm 卡纸 2 张、普通打印纸（做垫片）、双面胶、黑胶带、黑记号笔",
      "美工刀 + 新刀片、钢尺、切割垫、胶棒、白乳胶（或热熔胶）、牙签",
      "卡尺（没有就用钢尺）、铅笔；菲涅尔 Ø30 f=50、0.96\" OLED、镜面贴纸、亚克力 28×32×2、HUD 膜 28×20"]
for s in prep:
    box(d,15,y-3.2,3.4,3.4); txt(d,21,y,s,8.4,(58,59,64)); y+=5.2

# 步骤
y+=3
txt(d,15,y,"二、十步装完（每步都别跳）",12,INK,True); y+=7
steps=[
 ("1","量","用卡尺量三样：透镜多厚、10 张打印纸多厚、OLED 模块多厚。写在纸上。"),
 ("2","转印","把打印页用胶棒整片贴到卡纸上，晾干；沿实线用刀+钢尺切（同一刀划 2–3 遍），虚线用刀背压痕。"),
 ("3","试尺寸","先裁前盖 F，塞进折好的管里：能滑动、不晃 → 尺寸对；卡住或掉出来 → 重裁。"),
 ("4","折管","沿压痕折成方管，印刷面朝里；粘接片贴在内面。先别封口。"),
 ("5","装镜片","K1 环贴内壁孔，放透镜（纹面朝屏），K2 压边。检查：从管口看进去，透镜居中、四周不漏缝。"),
 ("6","装折镜","楔条折成三角柱，镜面贴纸贴斜面（镜面朝外），塞进管前端，对 X=1~31 那条线。"),
 ("7","装屏","OLED 贴在垫片叠上（先 10 张），屏朝前、针脚朝上，从后口推到 X=53.5；线从后盖缺口穿出。"),
 ("8","封口","前后盖点胶封住，缺口用黑胶带补上。胶别碰透镜和膜。"),
 ("9","装臂和膜","两片臂板贴管顶/管底外侧；合光板（膜朝光束）粘在斜边；接缝点胶，别碰膜面。"),
 ("10","上镜腿","鞍座包住镜腿，管粘在鞍座上，两条扎带拉紧。"),
]
for n,k,v in steps:
    box(d,15,y-3.6,4,4); txt(d,21.5,y,k,9,ACC,True); txt(d,31,y,v,8.3,(58,59,64)); y+=7.4

# 自检
y+=2
txt(d,15,y,"三、装完先做这 6 个检查",12,INK,True); y+=7
checks=["通电显示一个大字 F，能看清 → 光路通。","眼在膜后 28mm，能看到完整 F → 眼位对。",
        "字模糊 → 加减垫片（一张 0.1mm），别动别的。","字反了或倒了 → 只改软件里的旋转/镜像，别拆管。",
        "边缘发暗 → 正常（眼盒只有 3.5mm），用中间 81 列、下半屏。","有重影 → 膜微调 1–2°，四边贴黑胶带。"]
for s in checks:
    box(d,15,y-3.2,3.4,3.4); txt(d,21,y,s,8.3,(58,59,64)); y+=5.2

# 常见错误
y+=2
txt(d,15,y,"四、新手最容易犯的 6 个错",12,INK,True); y+=7
errs=["折镜贴成 “\\” 了（应该 “/”，把光拐向头那一侧）。","拿半透膜当折镜（要全反射镜面，不然屏很暗）。",
      "透镜纹面朝眼了（应该朝屏；装完可以翻面比一次）。","胶水碰到膜面或透镜（擦不掉，只能换件）。",
      "垫片数错（10 张≈2m，少一张变远、多一张变近）。","先粘死再试（一定先假组，对了再上胶）。"]
for i,s in enumerate(errs):
    txt(d,15,y,f"{i+1}.",8.2,RED,True); txt(d,20,y,s,8.3,(58,59,64)); y+=5.2

# 底部
d.rounded_rectangle([15*MM,268*MM,195*MM,283*MM],radius=3*MM,fill=(246,243,234),
                    outline=(224,218,202),width=2)
txt(d,19,271,"一句话原则：所有尺寸都靠“量 + 垫 + 试”补，不要相信纸上的绝对数；胶是最后一步。",8.6,(120,85,40),True)
txt(d,19,277,"卡住了就拍照发我，告诉我是哪一步、哪个件、差多少毫米。",8.2,(90,80,60))

img.save(os.path.join(OUT,"Checklist-A4.pdf"),"PDF",resolution=DPI)
print("saved checklist")
