"""镜腿短管（两折）A4 图纸：P1 光路 1:1 + 零件表；P2 1:1 展开图"""
import math, os
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
DPI = 300
MM = DPI / 25.4
PW, PH = 2480, 3508
INK = (24, 25, 28); GRAY = (110, 112, 118); LIGHT = (202, 203, 206)
CUT = (20, 20, 22); FOLD = (120, 122, 128); RED = (165, 45, 35)
TEAL = (28, 128, 120); ACC = (30, 110, 150)
TF = "/System/Library/Fonts/STHeiti Medium.ttc"
BF = "/System/Library/Fonts/Hiragino Sans GB.ttc"


def F(pt, b=False):
    return ImageFont.truetype(TF if b else BF, max(int(pt * DPI / 72), 8))


def txt(d, x, y, s, pt=9, c=INK, b=False, a="la"):
    d.text((x * MM, y * MM), s, font=F(pt, b), fill=c, anchor=a)


def line(d, x0, y0, x1, y1, c=CUT, w=0.45, dash=None):
    p0 = (x0 * MM, y0 * MM); p1 = (x1 * MM, y1 * MM)
    px = max(int(w * MM), 1)
    if not dash:
        d.line([p0, p1], fill=c, width=px)
        return
    L = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
    on, off = dash * MM, dash * 0.8 * MM
    t = 0.0
    while t < L:
        t2 = min(t + on, L)
        d.line([(p0[0] + (p1[0] - p0[0]) * t / L, p0[1] + (p1[1] - p0[1]) * t / L),
                (p0[0] + (p1[0] - p0[0]) * t2 / L, p0[1] + (p1[1] - p0[1]) * t2 / L)],
               fill=c, width=px)
        t += on + off


def pl(d, a, b, c=CUT, w=0.45, dash=None):
    line(d, a[0], a[1], b[0], b[1], c, w, dash)


def rect(d, x, y, w, h, o=CUT, lw=0.45):
    d.rectangle([x * MM, y * MM, (x + w) * MM, (y + h) * MM], outline=o, width=max(int(lw * MM), 1))


def hatch(d, x, y, w, h, step=1.6):
    x0, y0, x1, y1 = x * MM, y * MM, (x + w) * MM, (y + h) * MM
    s = -(x1 - x0)
    while s < (y1 - y0) + (x1 - x0):
        p0 = (x0, y0 + s); p1 = (x1, y0 + s + (x1 - x0))
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        t0, t1 = 0.0, 1.0
        ok = True
        for p, q in ((-dx, p0[0] - x0), (dx, x1 - p0[0]), (-dy, p0[1] - y0), (dy, y1 - p0[1])):
            if abs(p) < 1e-9:
                if q < 0:
                    ok = False; break
            else:
                r = q / p
                if p < 0:
                    t0 = max(t0, r)
                else:
                    t1 = min(t1, r)
        if ok and t1 > t0:
            d.line([(p0[0] + dx * t0, p0[1] + dy * t0), (p0[0] + dx * t1, p0[1] + dy * t1)],
                   fill=(178, 174, 162), width=max(int(step * 0.18 * MM), 1))
        s += step * MM


def page(t, s, n, total=2):
    img = Image.new("RGB", (PW, PH), (252, 251, 248))
    d = ImageDraw.Draw(img)
    d.rectangle([40, 40, PW - 40, PH - 40], outline=(226, 224, 218), width=2)
    txt(d, 15, 13, t, 19, INK, True)
    txt(d, 15, 23, s, 9, GRAY)
    txt(d, 15, 286, '镜腿短管（两折）· 0.96" HUD', 7.2, (150, 150, 154))
    txt(d, 195, 286, f"{n} / {total}", 7.2, (150, 150, 154), a="ra")
    return img, d


# ---------------- 几何（mm） ----------------
E = (20, 34)        # 眼
C = (-8, 34)        # 合光膜中心
M = (-8, 86)        # 前折镜中心
L = (11.2, 86)      # 菲涅尔
S = (60, 86)        # 屏中心
TUBE = (-20, 60, 70, 102)   # x0,x1,y0,y1
Z0, Z1 = 18, 50


def P1(x, y):
    return (30 + (x + 20), 152 - (y - 28))


def page1():
    img, d = page("镜腿短管（两折）· 俯视光路 1:1",
                  "横管挂在镜腿外侧，管内一次 90° 折转，前面 45° 合光臂再把光送回眼睛", 1)
    ox, oy = 30, 152

    def P(x, y):
        return (ox + (x + 20), oy - (y - 28))

    # 镜腿
    a, b = P(-20, 70), P(60, 66)
    d.rectangle([a[0] * MM, a[1] * MM, b[0] * MM, b[1] * MM], fill=(58, 58, 62))
    txt(d, P(30, 64)[0], P(0, 64)[1] + 4, "镜腿（原镜架）", 6.5, (140, 140, 145), a="ma")
    # 管
    a, b = P(TUBE[0], TUBE[3]), P(TUBE[1], TUBE[2])
    d.rectangle([a[0] * MM, a[1] * MM, b[0] * MM, b[1] * MM], fill=(246, 243, 235),
                outline=(150, 148, 142), width=int(2 * MM))
    txt(d, P(20, 100)[0], P(0, 100)[1] - 6, "方管 32×32×80（纸板）", 7, GRAY, a="ma")
    # 屏
    pl(d, P(60, 74), P(60, 98), (28, 32, 42), 1.8)
    txt(d, P(60, 100)[0] + 3, P(0, 100)[1] + 8, "OLED", 6.5, INK, True)
    # 镜
    pl(d, P(11.2, 72), P(11.2, 100), (120, 185, 205), 1.6)
    txt(d, P(11.2, 70)[0] - 4, P(0, 70)[1] + 12, "菲涅尔", 6.2, (40, 110, 145), a="ma")
    # 折镜
    pl(d, P(-15.5, 97.5), P(-0.5, 74.5), (60, 60, 66), 2.2)
    pl(d, P(-15.5, 97.5), P(-0.5, 74.5), (150, 200, 220), 0.8)
    txt(d, P(-8, 100)[0], P(0, 100)[1] - 5.5, "折镜 45°", 6.4, INK, True, a="ma")
    # 合光膜
    pl(d, P(-16.5, 42.5), P(0.5, 25.5), TEAL, 2.2)
    pl(d, P(-16.5, 42.5), P(0.5, 25.5), (170, 230, 220), 0.8)
    txt(d, P(-8, 44)[0], P(0, 44)[1] - 5, "合光膜 45°", 6.6, TEAL, True, a="ma")
    # 臂
    pl(d, P(-8, 68), P(-8, 38), (150, 148, 142), 1.6, dash=1.2)
    txt(d, P(-9.5, 48)[0], P(0, 48)[1], "臂 36", 5.8, (150, 148, 142))
    # 眼
    e = P(*E)
    d.ellipse([(e[0] - 3.2) * MM, (e[1] - 3.2) * MM, (e[0] + 3.2) * MM, (e[1] + 3.2) * MM],
              fill=(255, 252, 245), outline=INK, width=2)
    d.ellipse([(e[0] - 0.9) * MM, (e[1] - 0.9) * MM, (e[0] + 0.9) * MM, (e[1] + 0.9) * MM], fill=INK)
    txt(d, e[0] + 4, e[1] + 1, "眼", 7, INK, True)
    # 光路
    for (x0, y0, x1, y1) in [(60, 86, 12, 86), (12, 86, -7, 86), (-8, 84, -8, 40), (-6, 34, 17, 34)]:
        d.line([P(x0, y0)[0] * MM, P(x0, y0)[1] * MM, P(x1, y1)[0] * MM, P(x1, y1)[1] * MM],
               fill=(215, 125, 30), width=2)
    # 尺寸
    txt(d, P(36, 92)[0], P(0, 92)[1], "48.8", 6.6, GRAY, a="ma")
    txt(d, P(-2, 74)[0], P(0, 74)[1], "52", 6.4, GRAY)
    txt(d, P(6, 31)[0], P(0, 31)[1] - 4, "28", 6.4, GRAY, a="ma")

    # 右侧：零件表
    x0 = 128
    txt(d, x0, 40, "零件表", 11, INK, True)
    rows = [
        ("T", "方管", "32×32×80，含前折镜座"),
        ("F", "前盖", "32×32"),
        ("R", "后盖 + 屏卡", "32×32，开 28×28 窗"),
        ("K1/K2", "镜环 ×2", "32×32，Ø30 孔"),
        ("W", "45° 楔", "折 3 角，粘折镜"),
        ("A", "合光臂", "36×20，端头剪 45°"),
        ("C", "合光板", "34×28 亚克力 + 膜 30×22"),
        ("S", "鞍座", "60×30，两条扎带槽"),
    ]
    yy = 47
    for k, n, v in rows:
        txt(d, x0, yy, k, 7, ACC, True)
        txt(d, x0 + 14, yy, n, 7.4, INK)
        txt(d, x0 + 44, yy, v, 6.8, (70, 71, 76))
        yy += 6.4

    txt(d, x0, 112, "关键数", 11, INK, True)
    kn = [("屏→镜", "48.8"), ("镜→折镜", "19.2"), ("折镜→膜", "52"), ("膜→眼", "28"),
          ("管截面", "32×32"), ("管长", "80"), ("视场", "24.5°×12.4°")]
    yy = 119
    for k, v in kn:
        txt(d, x0, yy, k, 6.8, GRAY)
        txt(d, x0 + 26, yy, v, 7.2, INK, True)
        yy += 6

    # 装配步骤
    txt(d, 15, 168, "装配（约 50 分钟）", 11, INK, True)
    steps = [
        "1 裁管条 128×80，折成 32 方管，粘接片贴内面；内侧壁按图开 8×8 出光窗。",
        "2 45° 楔粘在 x=−8 处，折镜（24×24 镜子或镀膜亚克力）贴在楔面上，镜面朝后。",
        "3 镜环 K1 粘在 x=11.2，放菲涅尔（螺纹朝屏），K2 压上。",
        "4 屏卡贴在后盖内面，OLED 屏朝前，焊线从后盖缺口出；垫片夹在屏卡和后盖之间调 48.8。",
        "5 前盖、后盖封口；合光臂从出光窗伸出，端头 45° 斜面粘合光板。",
        "6 鞍座夹住镜腿，方管粘在鞍座上；两条扎带固定。",
        "7 通电显示大字 F，眼睛在合光板后 28mm 看，调臂长/倾角直到字居中。",
    ]
    y = 175
    for s in steps:
        txt(d, 15, y, s, 7.8, (58, 59, 64))
        y += 6.2

    # 提示
    d.rounded_rectangle([15 * MM, 225 * MM, 195 * MM, 268 * MM], radius=3 * MM,
                        fill=(246, 243, 234), outline=(224, 218, 202), width=2)
    txt(d, 19, 229, "为什么横着放", 9, (140, 100, 40), True)
    txt(d, 19, 235, "竖管要 80–90 高，夹在镜腿上会顶到眉骨/脸颊；横管沿镜腿走，重心贴着镜腿。", 7.8, (90, 80, 60))
    txt(d, 19, 241, "代价：管比照片那副大（0.96\" 屏 + 32 方管），且外挂 32mm；正式版要换小屏/定制板。", 7.8, (90, 80, 60))
    txt(d, 19, 247, "两折是必须的：单片膜要 48.8mm 横向空间，等于太阳穴挂个盒子。", 7.8, (90, 80, 60))
    txt(d, 19, 253, "先拿纸管试光路：激光笔从屏位打进，看两次反射是否落在眼位；再装屏。", 7.8, (90, 80, 60))
    txt(d, 19, 259, "管内壁涂黑/贴黑纸，合光臂和管口加遮光，不然重影明显。", 7.8, (90, 80, 60))
    txt(d, 19, 265, "调焦：屏卡与后盖之间垫 0.5/1mm 垫片，±2mm 对应虚像 1.5–3m；先垫到 48.8。", 7.8, (90, 80, 60))
    return img


def page2():
    img, d = page("1:1 展开图（裁切 + 折线）", "A4 实际大小；实线裁、虚线折、灰面粘；尺寸 mm", 2)
    # 管条 128×80
    ax, ay, tw, th = 15, 34, 128, 80
    rect(d, ax, ay, tw, th)
    for i in (32, 64, 96):
        line(d, ax + i, ay, ax + i, ay + th, FOLD, 0.35, dash=1.4)
    # 出光窗（内侧壁，x=-8 → 12..20；z 30..38 → 面板内 12..20）
    wx, wy = ax + 96 + 12, ay + 12
    rect(d, wx, wy, 8, 8, o=RED, lw=0.5)
    txt(d, wx + 9, wy + 1, "8×8 出光窗", 6.4, RED)
    # 粘接片
    d.rectangle([(ax + tw) * MM, (ay + 2) * MM, (ax + tw + 8) * MM, (ay + th - 2) * MM],
                fill=(232, 229, 220), outline=CUT, width=2)
    hatch(d, ax + tw + 0.8, ay + 3, 8 - 0.8, th - 6, 1.5)
    txt(d, ax, ay - 6, "T  方管条  128 × 80（折 4 面，粘接片 8）", 8.4, INK, True)
    txt(d, ax, ay + th + 3, "自左向右：顶壁 / 外壁 / 底壁 / 内壁（内壁开窗）", 6.6, GRAY)

    # 前盖 / 后盖
    cx, cy = 152, 34
    rect(d, cx, cy, 32, 32)
    txt(d, cx, cy - 5, "F 前盖 32×32", 7.6, INK, True)
    rect(d, cx, cy + 40, 32, 32)
    rect(d, cx + 2, cy + 42, 28, 28, o=RED, lw=0.5)
    txt(d, cx, cy + 35, "R 后盖 32×32", 7.6, INK, True)
    txt(d, cx + 2, cy + 66, "28×28 屏窗", 6.2, RED)

    # 镜环
    for i, lab in enumerate(("K1", "K2")):
        rx, ry = 152, 112 + i * 40
        rect(d, rx, ry, 32, 32)
        cx0, cy0 = (rx + 16) * MM, (ry + 16) * MM
        d.ellipse([cx0 - 15 * MM, cy0 - 15 * MM, cx0 + 15 * MM, cy0 + 15 * MM], outline=RED, width=2)
        txt(d, rx, ry - 5, f"{lab} 镜环 32×32", 7.4, INK, True)
    txt(d, 152, 216, "Ø30 孔（圆规画）", 6.2, RED)

    # 45° 楔
    wx0, wy0 = 20, 130
    rect(d, wx0, wy0, 30, 30)
    line(d, wx0, wy0, wx0 + 30, wy0 + 30, FOLD, 0.35, dash=1.4)
    line(d, wx0, wy0 + 30, wx0 + 30, wy0, FOLD, 0.35, dash=1.4)
    txt(d, wx0, wy0 - 5, "W 45° 楔 30×30", 7.4, INK, True)
    txt(d, wx0, wy0 + 33, "折成三角柱，斜面朝后", 6.2, GRAY)

    # 合光臂 + 合光板
    ax2, ay2 = 62, 130
    rect(d, ax2, ay2, 36, 20)
    line(d, ax2 + 26, ay2, ax2 + 36, ay2 + 10, FOLD, 0.35, dash=1.4)
    txt(d, ax2, ay2 - 5, "A 合光臂 36×20", 7.4, INK, True)
    txt(d, ax2, ay2 + 23, "右端剪 45°，粘合光板", 6.2, GRAY)
    rect(d, ax2 + 42, ay2, 34, 28)
    rect(d, ax2 + 48, ay2 + 3, 30, 22, o=RED, lw=0.5)
    txt(d, ax2 + 42, ay2 - 5, "C 合光板 34×28", 7.4, INK, True)
    txt(d, ax2 + 48, ay2 + 12, "膜 30×22", 6.2, RED)

    # 鞍座
    sx0, sy0 = 15, 205
    rect(d, sx0, sy0, 60, 30)
    line(d, sx0, sy0 + 10, sx0 + 60, sy0 + 10, FOLD, 0.35, dash=1.4)
    line(d, sx0, sy0 + 20, sx0 + 60, sy0 + 20, FOLD, 0.35, dash=1.4)
    for xx in (sx0 + 12, sx0 + 42):
        rect(d, xx, sy0 + 4, 6, 3, o=RED, lw=0.5)
    txt(d, sx0, sy0 - 5, "S 鞍座 60×30（包住镜腿）", 7.4, INK, True)
    txt(d, sx0, sy0 + 33, "两条 6×3 扎带槽", 6.2, RED)

    # 图例
    y = 252
    line(d, 15, y, 35, y, CUT, 0.5); txt(d, 38, y - 2, "裁切线", 7)
    line(d, 60, y, 80, y, FOLD, 0.35, dash=1.4); txt(d, 83, y - 2, "折线", 7)
    line(d, 105, y, 125, y, RED, 0.45); txt(d, 128, y - 2, "定位/开孔", 7)
    txt(d, 15, 262, "管条长 128 = 4×32；粘接片 8mm 贴在 S1 内面，成管后内宽约 31.6（0.2 卡纸）。", 7.6, (70, 71, 76))
    txt(d, 15, 268, "出光窗开在内壁距前缘 12mm、距底边 12mm 处；开好后先用折镜比一下光斑。", 7.6, (70, 71, 76))
    txt(d, 15, 274, "45° 楔是三棱柱：沿两条对角线折，斜面就是折镜的 45° 面。", 7.6, (70, 71, 76))
    return img


def main():
    pages = [page1(), page2()]
    path = os.path.join(OUT, "TempleTube-A4.pdf")
    pages[0].save(path, "PDF", resolution=DPI, save_all=True, append_images=pages[1:])
    print("saved", path, round(os.path.getsize(path) / 1e6, 2), "MB")


if __name__ == "__main__":
    main()
