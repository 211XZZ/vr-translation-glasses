"""眼镜腿版两次折转模块 — 俯视光路示意图"""
import math, os
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out", "renders")
S = 2
W, H = 1800, 1080
INK = (26, 27, 30); GRAY = (112, 114, 120); ACC = (30, 110, 150)
RED = (170, 55, 40); TEAL = (28, 128, 120); ORG = (215, 125, 30)
BG = (250, 249, 246)
TF = "/System/Library/Fonts/STHeiti Medium.ttc"
BF = "/System/Library/Fonts/Hiragino Sans GB.ttc"

def F(pt, b=False):
    return ImageFont.truetype(TF if b else BF, int(pt * S))

def txt(d, x, y, s, pt=20, c=INK, b=False, anchor="la"):
    d.text((x * S, y * S), s, font=F(pt, b), fill=c, anchor=anchor)

def line(d, a, b, c=INK, w=3, dash=None):
    p0 = (a[0] * S, a[1] * S); p1 = (b[0] * S, b[1] * S)
    if not dash:
        d.line([p0, p1], fill=c, width=w * S); return
    L = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
    on, off = dash * S, dash * 0.8 * S
    t = 0
    while t < L:
        t2 = min(t + on, L)
        d.line([(p0[0] + (p1[0] - p0[0]) * t / L, p0[1] + (p1[1] - p0[1]) * t / L),
                (p0[0] + (p1[0] - p0[0]) * t2 / L, p0[1] + (p1[1] - p0[1]) * t2 / L)],
               fill=c, width=w * S)
        t += on + off

def arrow(d, a, b, c, w=3):
    d.line([(a[0] * S, a[1] * S), (b[0] * S, b[1] * S)], fill=c, width=w * S)
    ang = math.atan2(b[1] - a[1], b[0] - a[0])
    for s in (0.45, -0.45):
        d.line([(b[0] * S, b[1] * S),
                ((b[0] - 10 * math.cos(ang + s)) * S, (b[1] - 10 * math.sin(ang + s)) * S)],
               fill=c, width=w * S)

def chip(d, x, y, s, c=INK, pt=17):
    f = F(pt, True)
    bb = d.textbbox((0, 0), s, font=f)
    w, h = (bb[2] - bb[0]) / S, (bb[3] - bb[1]) / S
    d.rounded_rectangle([(x - 8) * S, (y - 6) * S, (x + w + 8) * S, (y + h + 8) * S],
                        radius=8 * S, fill=(255, 255, 253), outline=(210, 208, 202), width=S)
    d.text((x * S, (y - bb[1] / S) * S), s, font=f, fill=c)

def main():
    img = Image.new("RGB", (W * S, H * S), BG)
    d = ImageDraw.Draw(img, "RGBA")
    txt(d, 60, 34, "眼镜腿版：两次折转的模块", 36, INK, True)
    txt(d, 62, 90, "屏在模块尾 → 前折镜把光转向内侧 → 合光膜把光送回眼睛；48.8mm 光路藏在 78mm 的镜腿里", 19, GRAY)
    d.line([(60, 126), (520, 126)], fill=INK, width=3)

    s = 10.0; ox = 60; xmin = -5; oy = 900
    def P(x, y): return (ox + (x - xmin) * s, oy - (y - 25) * s)

    # 镜腿
    d.rectangle([P(-5, 70)[0] * S, P(0, 70)[1] * S, P(85, 66)[0] * S, P(0, 66)[1] * S],
                fill=(52, 52, 56))
    txt(d, P(79, 63)[0], P(0, 63)[1] - 2, "镜腿（原镜架）", 15, (150, 150, 155))
    # 模块壳
    a, b = P(0, 82), P(78, 58)
    d.rounded_rectangle([a[0] * S, a[1] * S, b[0] * S, b[1] * S], radius=10 * S,
                        fill=(243, 240, 232, 235), outline=(150, 148, 142), width=2 * S)
    txt(d, P(38, 80)[0], P(0, 80)[1] - 8, "3D 打印模块壳（约 78 × 24 × 30）", 15, GRAY, anchor="ma")
    # 屏
    d.rectangle([P(68, 82)[0] * S, P(0, 82)[1] * S, P(72, 58)[0] * S, P(0, 58)[1] * S],
                fill=(20, 26, 36), outline=(80, 80, 88), width=2 * S)
    txt(d, P(70, 84)[0], P(0, 84)[1] - 6, "OLED 屏（朝前）", 15, INK, True, anchor="ma")
    # 菲涅尔
    line(d, P(21.2, 62), P(21.2, 78), (120, 185, 205), 8)
    line(d, P(21.2, 62), P(21.2, 78), (60, 140, 175), 3)
    txt(d, P(21.2, 60)[0], P(0, 60)[1] + 8, "菲涅尔 f=50", 15, (40, 110, 145), anchor="ma")
    # 折镜 M1
    line(d, P(4.3, 64.3), P(15.7, 75.7), (60, 60, 66), 9)
    line(d, P(4.3, 64.3), P(15.7, 75.7), (150, 200, 220), 3)
    txt(d, P(10, 78)[0], P(0, 78)[1] - 10, "折叠镜 45°", 15, INK, True, anchor="ma")
    # 合光膜
    line(d, P(4.3, 45.7), P(15.7, 34.3), TEAL, 9)
    line(d, P(4.3, 45.7), P(15.7, 34.3), (170, 230, 220), 3)
    txt(d, P(10, 31)[0], P(0, 31)[1] - 4, "合光膜 45°（在眼前）", 15, TEAL, True, anchor="ma")
    # 眼
    e = P(25, 34)
    d.ellipse([(e[0] - 7) * S, (e[1] - 7) * S, (e[0] + 7) * S, (e[1] + 7) * S],
              fill=(255, 252, 245), outline=INK, width=2 * S)
    d.ellipse([(e[0] - 1.6) * S, (e[1] - 1.6) * S, (e[0] + 1.6) * S, (e[1] + 1.6) * S], fill=INK)
    txt(d, e[0] + 12, e[1] + 4, "眼", 17, INK, True)

    # 合光膜支架
    line(d, P(10, 58), P(10, 45.7), (150, 148, 142), 4, dash=2)
    txt(d, P(10, 52)[0] + 8, P(0, 52)[1], "支架", 13, (150, 148, 142))
    # 光路
    arrow(d, P(70, 70), P(12, 70), ORG, 3)
    arrow(d, P(10, 68), P(10, 42), ORG, 3)
    arrow(d, P(12, 40), P(23, 35), ORG, 3)

    # 尺寸
    def dimv(x, y0, y1, t):
        a0, b0 = P(x, y0), P(x, y1)
        line(d, a0, b0, GRAY, 1)
        txt(d, a0[0] - 8, (a0[1] + b0[1]) / 2, t, 14, GRAY, anchor="rm")
    def dimh(y, x0, x1, t, dy=14):
        a0, b0 = P(x0, y), P(x1, y)
        line(d, a0, b0, GRAY, 1)
        txt(d, (a0[0] + b0[0]) / 2, a0[1] + dy, t, 14, GRAY, anchor="ma")
    dimh(93, 0, 78, "78（模块长）", -8)
    dimv(-2, 66, 70, "镜腿")
    dimh(50, 10, 25, "15", 16)
    dimh(88, 21.2, 70, "48.8（屏→镜）", -4)

    # 右侧说明
    x0 = 1180
    d.line([(x0 - 40, 180), (x0 - 40, 980)], fill=(222, 220, 214), width=2)
    txt(d, x0, 190, "为什么这样折", 22, INK, True)
    notes = [
        ("①", "屏在模块尾、朝前", "光沿镜腿往前走 60mm，不占厚度"),
        ("②", "前折镜 45°", "把光从“往前”转成“往内”，90°"),
        ("③", "合光膜 45°", "再把光转 90° 送回眼睛，同时透世界光"),
        ("④", "菲涅尔在屏前 48.8", "虚像 2m，眼睛不累"),
    ]
    y = 232
    for n, k, v in notes:
        txt(d, x0, y, n, 18, ACC, True)
        txt(d, x0 + 30, y - 1, k, 17, INK, True)
        txt(d, x0 + 30, y + 24, v, 14, (74, 75, 80))
        y += 66

    d.rounded_rectangle([x0 * S, 520 * S, (x0 + 540) * S, 700 * S], radius=10 * S,
                        fill=(246, 243, 234), outline=(224, 218, 202), width=2 * S)
    txt(d, x0 + 18, 534, "和照片里那副的差别", 18, (140, 100, 40), True)
    txt(d, x0 + 18, 566, "它用 0.49\" 屏 + Pro Micro + 小锂电，模块 ~55mm；", 15, (90, 80, 60))
    txt(d, x0 + 18, 592, "我们 0.96\"（28.7 宽）+ ESP32（53×25）+ Ø20 电池，", 15, (90, 80, 60))
    txt(d, x0 + 18, 618, "模块 78mm 长、30mm 高，电池还得放耳后。", 15, (90, 80, 60))
    txt(d, x0 + 18, 650, "重量 72g，戴之前务必加头带。", 15, (150, 60, 45))

    txt(d, x0, 730, "能塞进 78mm 吗？", 20, INK, True)
    txt(d, x0, 762, "能：60 + 30 + 16 = 106mm 光路，两次 90° 折转后只占 78mm 长度；", 15, (70, 71, 76))
    txt(d, x0, 788, "镜片 21.2mm 处，模块前段只放折镜和膜，后段放屏和板。", 15, (70, 71, 76))
    txt(d, x0, 826, "不能：想只贴一片膜、还挂在镜腿外侧——那片膜必须和眼睛同 x，", 15, (150, 60, 45))
    txt(d, x0, 852, "屏就得横向伸出 48.8mm，等于挂个盒子在太阳穴。", 15, (150, 60, 45))

    txt(d, 60, 1010, "下一步：把这块模块做成纸板/亚克力夹子，先夹在眼镜腿上试戴；光路可先用激光笔对。", 14, (140, 140, 145))
    img = img.resize((W, H), Image.LANCZOS)
    path = os.path.join(OUT, "module-twofold.png")
    img.save(path)
    print("saved", path)

if __name__ == "__main__":
    main()
