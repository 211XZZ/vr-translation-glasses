"""折叠纸板光学台 — A4 组装图纸 + 1:1 展开图（可打印剪裁）"""

import math
import os

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")

DPI = 300
MM = DPI / 25.4
PW, PH = 2480, 3508

INK = (24, 25, 28)
GRAY = (112, 114, 120)
LIGHT = (198, 199, 202)
CUT = (20, 20, 22)
FOLD = (120, 122, 128)
TAB = (232, 229, 220)
ACC = (30, 110, 150)
RED = (160, 40, 30)
CARD = (214, 190, 150)

TITLE_F = "/System/Library/Fonts/STHeiti Medium.ttc"
BODY_F = "/System/Library/Fonts/Hiragino Sans GB.ttc"


def F(pt, bold=False):
    return ImageFont.truetype(TITLE_F if bold else BODY_F, max(int(round(pt * DPI / 72)), 8))


def txt(d, x, y, s, pt=9, color=INK, bold=False, anchor="la"):
    d.text((x * MM, y * MM), s, font=F(pt, bold), fill=color, anchor=anchor)


def line(d, x0, y0, x1, y1, color=CUT, w=0.45, dash=None):
    p0, p1 = (x0 * MM, y0 * MM), (x1 * MM, y1 * MM)
    px = max(int(round(w * MM)), 1)
    if not dash:
        d.line([p0, p1], fill=color, width=px)
        return
    L = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
    on, off = dash * MM, dash * 0.8 * MM
    t = 0.0
    while t < L:
        t2 = min(t + on, L)
        d.line([(p0[0] + (p1[0] - p0[0]) * t / L, p0[1] + (p1[1] - p0[1]) * t / L),
                (p0[0] + (p1[0] - p0[0]) * t2 / L, p0[1] + (p1[1] - p0[1]) * t2 / L)],
               fill=color, width=px)
        t += on + off


def rect(d, x, y, w, h, outline=CUT, fill=None, lw=0.45):
    d.rectangle([x * MM, y * MM, (x + w) * MM, (y + h) * MM], outline=outline, fill=fill,
                width=max(int(round(lw * MM)), 1))


def hatch(d, x, y, w, h, step=1.6):
    x0, y0, x1, y1 = x * MM, y * MM, (x + w) * MM, (y + h) * MM
    s = -(x1 - x0)
    while s < (y1 - y0) + (x1 - x0):
        p0 = (x0, y0 + s)
        p1 = (x1, y0 + s + (x1 - x0))
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        t0, t1 = 0.0, 1.0
        ok = True
        for p, q in ((-dx, p0[0] - x0), (dx, x1 - p0[0]), (-dy, p0[1] - y0), (dy, y1 - p0[1])):
            if abs(p) < 1e-9:
                if q < 0:
                    ok = False
                    break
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


def arrow(d, p0, p1, color=GRAY, w=0.35, head=2.2):
    d.line([(p0[0] * MM, p0[1] * MM), (p1[0] * MM, p1[1] * MM)], fill=color,
           width=max(int(w * MM), 1))
    ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
    for s in (0.5, -0.5):
        d.line([(p1[0] * MM, p1[1] * MM),
                ((p1[0] - head * math.cos(ang + s)) * MM, (p1[1] - head * math.sin(ang + s)) * MM)],
               fill=color, width=max(int(w * MM), 1))


def dim(d, p0, p1, label, off=0, pt=7.5, color=GRAY):
    """p0/p1 为页面 mm 坐标；off 为法向偏移。"""
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    L = math.hypot(dx, dy) or 1
    nx, ny = -dy / L, dx / L
    a = (p0[0] + nx * off, p0[1] + ny * off)
    b = (p1[0] + nx * off, p1[1] + ny * off)
    line(d, *a, *b, color, 0.3)
    line(d, *p0, *(p0[0] + nx * off, p0[1] + ny * off), color, 0.25)
    line(d, *p1, *(p1[0] + nx * off, p1[1] + ny * off), color, 0.25)
    for p in (a, b):
        d.line([((p[0] - nx * 1.6) * MM, (p[1] - ny * 1.6) * MM),
                ((p[0] + nx * 1.6) * MM, (p[1] + ny * 1.6) * MM)],
               fill=color, width=max(int(0.35 * MM), 1))
    mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    f = F(pt)
    bb = d.textbbox((0, 0), label, font=f)
    tw, th = (bb[2] - bb[0]) / MM, (bb[3] - bb[1]) / MM
    d.rectangle([(mx - tw / 2 - 1.2) * MM, (my - th / 2 - 1) * MM,
                 (mx + tw / 2 + 1.2) * MM, (my + th / 2 + 1) * MM], fill=(252, 251, 248))
    d.text(((mx - tw / 2) * MM, (my - th / 2 - bb[1] / MM) * MM), label, font=f, fill=color)


def vtxt(img, x, y, s, pt=9, color=INK):
    """竖排（旋转 90°）文字：x,y 为左下角（mm）。"""
    f = F(pt, True)
    tmp = Image.new("RGBA", (1400, 200), (0, 0, 0, 0))
    td = ImageDraw.Draw(tmp)
    td.text((0, 0), s, font=f, fill=color)
    bb = td.textbbox((0, 0), s, font=f)
    tmp = tmp.crop((0, 0, bb[2] + 4, bb[3] + 4)).rotate(90, expand=True)
    img.paste(tmp, (int(x * MM), int((y - tmp.size[1] / MM) * MM)), tmp)


def rbox(d, a, b, fill=None, outline=INK, w=2):
    x0, x1 = sorted((a[0], b[0]))
    y0, y1 = sorted((a[1], b[1]))
    d.rectangle([x0 * MM, y0 * MM, x1 * MM, y1 * MM], fill=fill, outline=outline, width=w)


def page(title, sub, n, total=4):
    img = Image.new("RGB", (PW, PH), (252, 251, 248))
    d = ImageDraw.Draw(img)
    d.rectangle([40, 40, PW - 40, PH - 40], outline=(226, 224, 218), width=2)
    txt(d, 15, 13, title, 19, INK, True)
    if sub:
        txt(d, 15, 23, sub, 9, GRAY)
    txt(d, 15, 286, "折叠纸板光学台 · 0.96\" HUD 测试台", 7.2, (150, 150, 154))
    txt(d, 195, 286, f"{n} / {total}", 7.2, (150, 150, 154), anchor="ra")
    return img, d


# ---------------- 光学台几何（mm） ----------------
INNER_W = 50.0
DEPTH = 60.0
HEIGHT = 95.0
EYE_Z = 78.8
FILM_X, FILM_Z = 25.0, 78.8
LENS_X, LENS_Z = 25.0, 58.8
OLED_Z = 10.0
SHELF_Z = 8.0
LENS_SHELF_Z = 58.8


def page1():
    img, d = page("折叠纸板光学台 · 组装图纸",
                  "0.96\" OLED + Ø30 f=50 菲涅尔 + 45° 合光膜 + ESP32-S3 + 5V 电源 · 全部 1:1", 1)
    # 左列：规格
    y = 38
    txt(d, 15, y, "一、手上这几件东西", 12, INK, True)
    rows = [
        ("OLED 0.96\"", "28.7 × 27.8 × ~3", "有效区 21.7×10.9；4 针 VCC/GND/SCL/SDA；3.3V"),
        ("菲涅尔镜", "Ø30，厚 ~2", "f = 15/20/50，本图用 f=50"),
        ("合光膜", "裁 32 × 24", "12×9cm 膜裁一块，镀膜面朝屏"),
        ("ESP32-S3-N16R8", "53.34 × 25.4（含针 57.15）", "双 USB-C；16MB Flash + 8MB PSRAM；CH343"),
        ("5V 电池模块", "Ø20 × 65", "Type-C 充电，1A/2A 输出，带线"),
        ("亚克力板", "裁 50 × 36，2–3mm", "做合光板基底：平、刚、不吸潮，膜才贴得平"),
    ]
    txt(d, 15, y + 6, "元件", 7.5, GRAY, True)
    txt(d, 45, y + 6, "外形 / mm", 7.5, GRAY, True)
    txt(d, 100, y + 6, "关键点", 7.5, GRAY, True)
    line(d, 15, y + 9.5, 195, y + 9.5, LIGHT, 0.35)
    yy = y + 13
    for a, b, c in rows:
        txt(d, 15, yy, a, 8, INK)
        txt(d, 45, yy, b, 8, INK)
        txt(d, 100, yy, c, 7.6, (70, 71, 76))
        line(d, 15, yy + 5.4, 195, yy + 5.4, (238, 236, 231), 0.3)
        yy += 8.4

    # 光学计算
    y2 = 96
    txt(d, 15, 96, "二、光路算给你看（为什么是 48.8 / 20 / 25）", 12, INK, True)
    calc = [
        "① 虚像 2m、f=50：1/50 = 1/d − 1/2000 → d = 48.8mm（屏到镜）。",
        "② 镜到膜留 20mm：让 45° 膜和镜面不打架，同时光束还收得住。",
        "③ 膜到眼 25mm：眼眶到膜的距离，越大视场越大、但结构越深。",
        "④ 放大 41×：21.7mm 的屏 → 2m 处 0.89m 宽，张角约 24°，正好是几米外的字幕条。",
        "⑤ 45° 膜把竖直光折 90° 进眼睛；世界光从膜后窗穿过，形成叠加。",
        "⑥ 膜必须贴在亚克力平板上再装 45°——纸板会吸潮变形，膜一皱就出重影。",
    ]
    for i, st in enumerate(calc):
        txt(d, 15, 103 + i * 5.6, st, 8.2, (58, 59, 64))

    # 三视图缩略（页面下半部给 1:1 剖面）
    txt(d, 15, 146, "三、核心尺寸", 12, INK, True)
    dims = [
        ("台内宽", "50"), ("台深", "60"), ("台高", "95"),
        ("屏→镜", "48.8"), ("镜→膜", "20"), ("膜→眼", "25"),
        ("膜角", "45°"), ("镜孔", "Ø32"), ("眼孔", "Ø26"),
    ]
    for i, (k, v) in enumerate(dims):
        x = 15 + (i % 3) * 30
        yv = 154 + (i // 3) * 8
        txt(d, x, yv, k, 7.6, GRAY)
        txt(d, x + 16, yv, v, 8.4, INK, True)

    # 打印说明
    txt(d, 15, 182, "四、打印与裁切", 12, INK, True)
    items = [
        "A4、缩放 100%；先量下方 100mm 校准线，误差 >1mm 重打。",
        "纸板：2mm 厚灰板/瓦楞（承重）或 300g 卡纸（先试样）。",
        "实线裁、虚线压痕折；圆孔先用刀尖扎中心，再沿圆周切。",
        "P3 是 1:1 零件图；P4 是装配顺序和测试方法。",
    ]
    for i, s in enumerate(items):
        txt(d, 15, 188 + i * 5.4, "· " + s, 8.2, (58, 59, 64))
    # 校准尺
    ry = 216
    line(d, 15, ry, 115, ry, INK, 0.9)
    for i in range(0, 101, 5):
        h = 3.2 if i % 10 == 0 else 1.8
        line(d, 15 + i, ry, 15 + i, ry - h, INK, 0.5)
        if i % 10 == 0:
            txt(d, 15 + i, ry + 1.8, str(i), 6.4, GRAY, anchor="ma")
    txt(d, 118, ry - 1.6, "100 mm 校准线", 8, INK, True)

    # 注意框
    d.rounded_rectangle([15 * MM, 236 * MM, 195 * MM, 272 * MM], radius=4 * MM,
                        fill=(246, 243, 234), outline=(224, 218, 202), width=2)
    txt(d, 19, 240, "这个台子验证什么、不验证什么", 9, (140, 100, 40), True)
    txt(d, 19, 247, "验证：镜片焦距/清晰度、45° 合光角度、字幕大小与亮度、膜的重影。", 8.2, (90, 80, 60))
    txt(d, 19, 253, "不验证：眼镜腿佩戴、重心、鼻托——那些用上一版镜腿纸模。", 8.2, (90, 80, 60))
    txt(d, 19, 259, "台子做成“屏在下方、膜在眼前”的潜望式光路，光轴是标准 90° 折转，", 8.2, (90, 80, 60))
    txt(d, 19, 265, "比硬塞进镜腿更容易调；调好角度再决定眼镜端怎么装。", 8.2, (90, 80, 60))
    return img


def page2():
    img, d = page("光路剖面 + 正视图（1:1）", "侧视是沿 y=0 剖开；所有尺寸 mm；可 1:1 放样比对", 2)
    # 侧视：x 0..60 放 40..100，z 0..95 → y 150..55
    ox, oz = 55, 150

    def S(x, z):
        return (ox + x, oz - z)

    # 底板
    rbox(d, S(-2, 0), S(62, -2), CARD)
    # 眼罩
    rbox(d, S(-2, HEIGHT), S(0, 0), CARD)
    # 后板
    rbox(d, S(60, HEIGHT), S(62, 0), CARD)
    # 后板窗
    rbox(d, S(60, 85), S(62, 55), (252, 251, 248))
    # 搁板
    for z in (SHELF_Z, LENS_SHELF_Z):
        rbox(d, S(7, z), S(43, z - 2), CARD)
    # OLED
    rbox(d, S(10.65, OLED_Z), S(39.35, OLED_Z - 2), (30, 34, 44))
    # 镜
    rbox(d, S(10, LENS_SHELF_Z + 1.5), S(40, LENS_SHELF_Z), (200, 228, 238), (70, 120, 140))
    # 45° 亚克力合光板 + 膜
    p0, p1 = S(12.3, 66.1), S(37.7, 91.5)
    d.line([(p0[0] * MM, p0[1] * MM), (p1[0] * MM, p1[1] * MM)], fill=(150, 200, 220), width=12)
    d.line([(p0[0] * MM, p0[1] * MM), (p1[0] * MM, p1[1] * MM)], fill=(90, 160, 190), width=2)
    # 膜（贴在板朝下的一面，短 32）
    q0, q1 = S(16.0, 88.0), S(34.0, 70.0)
    d.line([(q0[0] * MM, q0[1] * MM), (q1[0] * MM, q1[1] * MM)], fill=(40, 150, 130), width=5)
    # 眼
    ex, ey = S(0, EYE_Z)
    d.ellipse([(ex - 6) * MM, (ey - 6) * MM, (ex + 6) * MM, (ey + 6) * MM],
              outline=(30, 30, 34), width=2)
    d.ellipse([(ex - 1.4) * MM, (ey - 1.4) * MM, (ex + 1.4) * MM, (ey + 1.4) * MM], fill=(30, 30, 34))
    # 光线
    for dx in (-8, 0, 8):
        a = S(LENS_X + dx, OLED_Z + 2)
        b = S(LENS_X + dx, FILM_Z)
        c = S(0, EYE_Z)
        d.line([(a[0] * MM, a[1] * MM), (b[0] * MM, b[1] * MM)], fill=(220, 130, 30), width=3)
        d.line([(b[0] * MM, b[1] * MM), (c[0] * MM, c[1] * MM)], fill=(230, 160, 40), width=3)

    # 标注
    txt(d, 40, S(0, 0)[1] + 6, "侧视（y=0 剖）", 8.5, GRAY)
    dim(d, S(0, OLED_Z), S(0, LENS_SHELF_Z), "48.8", off=-16, pt=8)
    dim(d, S(0, LENS_SHELF_Z), S(0, FILM_Z), "20", off=-16, pt=8)
    dim(d, S(0, 0), S(0, OLED_Z), "10", off=-16, pt=7.5)
    dim(d, S(0, FILM_Z), S(0, HEIGHT), "16.2", off=14, pt=7)
    dim(d, S(-2, 0), S(62, 0), "64（台深 60 + 前后板）", off=10, pt=7.5)
    dim(d, S(0, 0), S(0, HEIGHT), "95", off=-30, pt=8)
    # 45°
    d.arc([(S(FILM_X, FILM_Z)[0] - 12) * MM, (S(FILM_X, FILM_Z)[1] - 12) * MM,
           (S(FILM_X, FILM_Z)[0] + 12) * MM, (S(FILM_X, FILM_Z)[1] + 12) * MM],
          start=250, end=305, fill=(40, 140, 130), width=2)
    txt(d, FILM_X - 6, FILM_Z + 4, "45°", 10, (30, 120, 110), True)

    # 正视图：y -25..25, z 0..95 → x 135..185, y 150..55
    ox2, oz2 = 160, 150

    def FV(y, z):
        return (ox2 + y, oz2 - z)

    rbox(d, FV(-25, HEIGHT), FV(25, 0), CARD)
    # 后窗（虚线示意）
    rbox(d, FV(-17, 85), FV(17, 55), None, (150, 150, 155), 2)
    # 眼孔
    cx, cy = FV(0, EYE_Z)
    d.ellipse([(cx - 13) * MM, (cy - 13) * MM, (cx + 13) * MM, (cy + 13) * MM],
              fill=(252, 251, 248), outline=INK, width=2)
    # 镜
    ly = FV(0, LENS_SHELF_Z)[1]
    d.ellipse([(cx - 15) * MM, (ly - 15) * MM, (cx + 15) * MM, (ly + 15) * MM],
              fill=(220, 238, 244), outline=(70, 120, 140), width=2)
    # 膜窗（正投影 32 宽）
    rbox(d, FV(-16, FILM_Z + 10), FV(16, FILM_Z - 10), None, (40, 140, 130), 2)
    dim(d, FV(-25, 0), FV(25, 0), "50", off=8, pt=7.5)
    dim(d, FV(25, 0), FV(25, HEIGHT), "95", off=10, pt=7.5)
    txt(d, ox2 - 20, 158, "正视（从眼睛方向看）", 8.5, GRAY)

    # 说明
    txt(d, 15, 168, "读图", 10, INK, True)
    notes = [
        "眼在左侧 Ø26 孔外 25mm 处，视线穿过 45° 膜看到后窗外的世界。",
        "屏在底部，屏面朝上；文字的正方向要朝眼睛（近侧），否则像是倒的。",
        "菲涅尔螺纹面朝下（朝屏），平面朝眼睛，能少一圈杂光。",
        "膜先贴 50×36 亚克力板，板再插两侧 45° 槽；镀膜面朝下（朝屏），装反重影变重。",
    ]
    for i, s in enumerate(notes):
        txt(d, 15, 174 + i * 5.4, "· " + s, 8, (58, 59, 64))
    return img


def page3():
    img, d = page("1:1 展开图（裁切 + 折线）", "A4 实际大小打印；实线裁、虚线折、灰面粘；尺寸 mm", 3)
    # A 条带：眼罩 95 + 底板 60 + 后板 95 = 250 × 50（眼罩/后板在底板两侧）
    ax, ay = 20, 32
    W = 50.0
    eye_h, base_h, back_h = 95.0, 60.0, 95.0
    total = eye_h + base_h + back_h
    fy1, fy2 = ay + eye_h, ay + eye_h + base_h
    rect(d, ax, ay, W, total)
    line(d, ax, fy1, ax + W, fy1, FOLD, 0.35, dash=1.4)
    line(d, ax, fy2, ax + W, fy2, FOLD, 0.35, dash=1.4)
    # 眼孔 Ø26（z=78.8，从眼罩段顶端往下量 95-78.8）
    hx, hy = ax + W / 2, ay + (eye_h - EYE_Z)
    d.ellipse([(hx - 13) * MM, (hy - 13) * MM, (hx + 13) * MM, (hy + 13) * MM],
              outline=RED, width=max(int(0.5 * MM), 1))
    # 后窗 34×30（后板段：z=95 在 fy2 处，z=0 在底端）
    wx, wy = ax + W / 2, fy2 + (HEIGHT - 85.0)
    rect(d, wx - 17, wy, 34, 30, outline=RED, lw=0.5)
    vtxt(img, 10, 250, "A  眼罩 + 底板 + 后板（一张）  50 × 250", 8.6, INK)
    dim(d, (ax, ay), (ax, ay + total), "250", off=-9, pt=7)
    txt(d, ax + W / 2, fy1 - 3, "眼罩 95", 7, GRAY, anchor="ma")
    txt(d, ax + W / 2, fy1 + 4, "底板 60（装侧墙）", 7, GRAY, anchor="ma")
    txt(d, ax + W / 2, fy2 + back_h / 2, "后板 95", 7, GRAY, anchor="ma")
    txt(d, hx + 16, hy - 3, "Ø26 眼孔", 7, RED)
    txt(d, wx + 19, wy + 10, "34×30 窗", 7, RED)

    # B/C 侧墙 60×95
    sx0, sy0 = 80, 32
    for i in range(2):
        yy = sy0 + i * 102
        rect(d, sx0, yy, 60, 95)
        txt(d, sx0, yy - 4.5, f"{'B' if i == 0 else 'C'}  侧墙 {i+1}", 9, INK, True)
        # 45° 槽：亚克力板 36 长，2.2 宽
        a = (sx0 + 12.3, yy + (95 - 66.1))
        b = (sx0 + 37.7, yy + (95 - 91.5))
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy)
        px, py = -dy / L * 1.1, dx / L * 1.1
        d.polygon([((a[0] + px) * MM, (a[1] + py) * MM), ((b[0] + px) * MM, (b[1] + py) * MM),
                   ((b[0] - px) * MM, (b[1] - py) * MM), ((a[0] - px) * MM, (a[1] - py) * MM)],
                  fill=(252, 251, 248), outline=RED, width=max(int(0.4 * MM), 1))
        # 搁板胶线
        line(d, sx0 + 7, yy + (95 - SHELF_Z), sx0 + 43, yy + (95 - SHELF_Z), (60, 120, 160), 0.35, dash=1.6)
        line(d, sx0 + 7, yy + (95 - LENS_SHELF_Z), sx0 + 43, yy + (95 - LENS_SHELF_Z), (60, 120, 160), 0.35, dash=1.6)
        txt(d, sx0 + 3, yy + (95 - SHELF_Z) - 4.2, "屏板线 z=8", 6.4, (60, 110, 150))
        txt(d, sx0 + 3, yy + (95 - LENS_SHELF_Z) - 4.2, "镜板线 z=58.8", 6.4, (60, 110, 150))
        txt(d, sx0 + 38, yy + (95 - 84), "45° 槽 2.2", 6.2, RED)

    # D/E 搁板 + F 膜卡
    dx0, dy0 = 145, 32
    rect(d, dx0, dy0, 50, 36)
    rect(d, dx0 + 10, dy0 + 3, 30, 30, outline=RED, lw=0.5)
    txt(d, dx0, dy0 - 5, "D  屏搁板 50×36", 8.6, INK, True)
    txt(d, dx0 + 12, dy0 + 16, "30×30 口", 7, RED)

    rect(d, dx0, dy0 + 48, 50, 36)
    rect(d, dx0 + 9, dy0 + 51, 32, 32, outline=RED, lw=0.5)
    txt(d, dx0, dy0 + 43, "E  镜搁板 50×36", 8.6, INK, True)
    txt(d, dx0 + 10, dy0 + 65, "Ø32 孔", 7, RED)

    rect(d, dx0, dy0 + 96, 50, 36)
    rect(d, dx0 + 9, dy0 + 102, 32, 24, outline=RED, lw=0.5)
    txt(d, dx0, dy0 + 91, "F  亚克力合光板 50×36", 8.4, INK, True)
    txt(d, dx0 + 9, dy0 + 120, "膜 32×24 贴单面", 6.6, RED)

    # 图例
    ly = 262
    line(d, 80, ly, 100, ly, CUT, 0.5)
    txt(d, 103, ly - 2, "裁切线", 7.2)
    line(d, 120, ly, 140, ly, FOLD, 0.35, dash=1.4)
    txt(d, 143, ly - 2, "折线", 7.2)
    line(d, 157, ly, 177, ly, RED, 0.4, dash=2)
    txt(d, 180, ly - 2, "定位线", 7.2)
    return img


def page4():
    img, d = page("装配 + 调试", "从平板到能看字幕，约 40 分钟", 4)
    steps = [
        ("01", "折大件", "A 条带按两道折线折成“眼罩—底—后板”的 U 形；折前先压痕。"),
        ("02", "立侧墙", "B/C 两块侧墙用热熔胶粘在底板两侧，前后与眼罩/后板齐平。"),
        ("03", "装屏板", "D 屏搁板粘在 z=8 的两条蓝线上，开口对准中心；OLED 屏朝上放进开口。"),
        ("04", "装镜板", "E 镜搁板粘在 z=58.8；菲涅尔螺纹面朝下，扣在 Ø32 孔上，三点胶固定。"),
        ("05", "贴膜+装板", "F 亚克力按 50×36 裁、磨边；HUD 膜裁 32×24 贴在板朝屏一面，刮平；板插进两侧 45° 槽，点胶。"),
        ("06", "接线", "OLED 四线（VCC/GND/SCL/SDA）从底板孔穿出，接 ESP32 的 3V3/GPIO4/GPIO5；电池给板子供电。"),
        ("07", "对眼位", "眼睛贴 Ø26 孔，前后微调合光板（±3mm），直到字幕居中、边缘不虚。"),
    ]
    def wrap(t, n=46):
        out, cur = [], ""
        for ch in t:
            cur += ch
            if len(cur) >= n:
                out.append(cur)
                cur = ""
        if cur:
            out.append(cur)
        return out

    y = 38
    for n, k, v in steps:
        txt(d, 15, y, n, 11, ACC, True)
        txt(d, 27, y - 0.5, k, 9.6, INK, True)
        for i, ln in enumerate(wrap(v, 46)):
            txt(d, 45, y + i * 4.3, ln, 8.2, (58, 59, 64))
        y += 11 + (len(wrap(v, 46)) - 1) * 4.3

    # 测试表
    ty = 130
    txt(d, 15, ty, "调试检查表", 11, INK, True)
    checks = [
        ("清晰度", "字幕边缘锐利、无彩边", "前后移 OLED（±2mm）找最佳；不行换 f=50 那片"),
        ("大小", "2m 处字高约 8–10cm", "换屏的显示字号，或改镜-屏距离（48.8 是 2m 虚像）"),
        ("重影", "字旁边有淡影", "膜微转 1–2°；膜背面贴黑绒/AR"),
        ("亮度", "白天也能读", "OLED 对比度调高；背后加黑卡做遮光"),
        ("视场", "字幕不挡视线", "把屏内容放在显示区下半部（3×16 格）"),
        ("角度", "头动时字幕跟着动", "膜卡与眼孔中心对齐；复核 45° 槽"),
    ]
    txt(d, 15, ty + 6, "项目", 7.2, GRAY, True)
    txt(d, 45, ty + 6, "合格标准", 7.2, GRAY, True)
    txt(d, 100, ty + 6, "不达标怎么调", 7.2, GRAY, True)
    line(d, 15, ty + 9.5, 195, ty + 9.5, LIGHT, 0.35)
    yy = ty + 13
    for a, b, c in checks:
        txt(d, 15, yy, a, 7.8, INK)
        txt(d, 45, yy, b, 7.8, (58, 59, 64))
        txt(d, 100, yy, c, 7.4, (80, 81, 86))
        line(d, 15, yy + 5.2, 195, yy + 5.2, (238, 236, 231), 0.3)
        yy += 8.2

    # BOM
    by = 200
    txt(d, 15, by, "材料清单（纸板部分 5 张 + 光学 3 件）", 11, INK, True)
    bom = [
        ("A", "底板+眼罩+后板", "50×250，2mm 纸板", "1"),
        ("B/C", "侧墙", "60×95，2mm 纸板", "2"),
        ("D", "屏搁板", "50×36，2mm 纸板", "1"),
        ("E", "镜搁板", "50×36，2mm 纸板", "1"),
        ("F", "合光板", "50×36，亚克力 2–3mm", "1"),
        ("—", "菲涅尔镜 Ø30 f=50", "淘宝 30mm 系列", "1"),
        ("—", "HUD 合光膜 32×24", "12×9cm 裁，贴 F 上", "1"),
        ("—", "OLED 0.96\" + ESP32-S3 + 5V 电池", "现有件", "各1"),
    ]
    txt(d, 15, by + 6, "件", 7, GRAY, True)
    txt(d, 27, by + 6, "名称", 7, GRAY, True)
    txt(d, 90, by + 6, "规格", 7, GRAY, True)
    txt(d, 150, by + 6, "数量", 7, GRAY, True)
    line(d, 15, by + 9, 195, by + 9, LIGHT, 0.35)
    yy = by + 12.5
    for a, b, c, n in bom:
        txt(d, 15, yy, a, 7.6, INK)
        txt(d, 27, yy, b, 7.6, INK)
        txt(d, 90, yy, c, 7.4, (70, 71, 76))
        txt(d, 150, yy, n, 7.6, INK)
        yy += 7

    # 提示
    d.rounded_rectangle([15 * MM, 258 * MM, 195 * MM, 276 * MM], radius=4 * MM,
                        fill=(246, 243, 234), outline=(224, 218, 202), width=2)
    txt(d, 19, 261, "先别粘死", 8.6, (140, 100, 40), True)
    txt(d, 19, 266, "屏板、镜板先用双面胶定位，戴上对一次眼再上热熔胶；合光板更是最后一步。", 8, (90, 80, 60))
    txt(d, 19, 271, "这张图的所有尺寸都在 make_bench_pdf.py 顶部，改完重跑就出新图。", 8, (90, 80, 60))
    return img


def main():
    pages = [page1(), page2(), page3(), page4()]
    path = os.path.join(OUT, "OpticalBench-A4.pdf")
    pages[0].save(path, "PDF", resolution=DPI, save_all=True, append_images=pages[1:])
    print("saved", path, round(os.path.getsize(path) / 1e6, 2), "MB")


if __name__ == "__main__":
    main()