"""HUD 合光膜：贴法 + 角度校核图（纯 2D，PIL）。"""

import math
import os

import numpy as np
from PIL import Image, ImageDraw

from riglib import FONT

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out", "renders")

S = 2  # 超采样
W, H = 1800, 1050
INK = (28, 29, 32)
GRAY = (110, 111, 116)
RED = (190, 58, 42)
GREEN = (28, 120, 92)
AMBER = (198, 126, 30)
TEAL = (30, 130, 150)
BG = (247, 245, 240)

# 世界坐标（mm）
E = np.array([24.0, 34.0])
C = np.array([6.0, 40.0])
P50 = np.array([-37.5, 61.8])
P45 = np.array([-9.4, 86.3])


def sx(x):
    return 100 + (x + 55) * 9.0


def sy(y):
    return 980 - (y - 25) * 9.0


def P(p):
    return (sx(p[0]) * S, sy(p[1]) * S)


def line(d, a, b, fill, width=2, dash=None):
    if dash:
        x0, y0 = a
        x1, y1 = b
        L = math.hypot(x1 - x0, y1 - y0)
        n = max(int(L // (dash * 2)), 1)
        for i in range(n + 1):
            t0 = i * 2 * dash / L
            t1 = min((i * 2 + 1) * dash / L, 1)
            d.line([(x0 + (x1 - x0) * t0, y0 + (y1 - y0) * t0),
                    (x0 + (x1 - x0) * t1, y0 + (y1 - y0) * t1)],
                   fill=fill, width=width)
    else:
        d.line([a, b], fill=fill, width=width)


def txt(d, xy, s, size=20, color=INK, bold=False, anchor="la"):
    f = FONT.get(size * S, bold=bold)
    d.text((xy[0] * S, xy[1] * S), s, font=f, fill=color, anchor=anchor)


def chip(d, xy, s, color=INK, size=17):
    """带白底的文字标签（xy 为左上角，输出坐标）。"""
    f = FONT.get(size * S, bold=True)
    b = d.textbbox((0, 0), s, font=f)
    w, h = (b[2] - b[0]) / S, (b[3] - b[1]) / S
    x, y = xy
    d.rounded_rectangle([x * S - 8 * S, y * S - 6 * S, (x + w) * S + 8 * S, (y + h) * S + 6 * S],
                        radius=7 * S, fill=(255, 255, 253, 245),
                        outline=(210, 208, 202), width=S)
    d.text((x * S, y * S - b[1]), s, font=f, fill=color)


def arrow(d, a, b, fill, width=3, head=12):
    d.line([a, b], fill=fill, width=width)
    ang = math.atan2(b[1] - a[1], b[0] - a[0])
    for sgn in (1, -1):
        d.line([b, (b[0] - head * math.cos(ang - sgn * 0.45),
                    b[1] - head * math.sin(ang - sgn * 0.45))], fill=fill, width=width)


def main():
    img = Image.new("RGB", (W * S, H * S), BG)
    d = ImageDraw.Draw(img, "RGBA")

    # 标题
    txt(d, (60, 36), "HUD 合光膜：怎么贴、多少度", 40, INK, True)
    txt(d, (62, 96), "膜先贴平板，再装可调框；角度按“屏—膜—眼”角平分线现场定，别一次贴死", 20, GRAY)
    d.line([(60, 136), (360, 136)], fill=INK, width=3)

    # ---------------- 俯视图 ----------------
    # 头部 / 镜腿 / 镜片
    line(d, (P(np.array([-55, 30]))[0], sy(30) * S), (P(np.array([28, 30]))[0], sy(30) * S),
         (150, 150, 155), 2, dash=8)
    txt(d, (sx(-55), sy(27)), "头部一侧（鼻侧）", 15, GRAY)
    line(d, (P(np.array([-55, 70]))[0], sy(70) * S), (P(np.array([28, 70]))[0], sy(70) * S),
         (70, 70, 76), 6)
    txt(d, (sx(6), sy(70) + 18), "镜腿外表面 y=70", 15, GRAY)
    # 镜片平面 x≈-1.6
    line(d, (sx(-1.6) * S, sy(19) * S), (sx(-1.6) * S, sy(61) * S), (180, 190, 200), 3, dash=7)
    txt(d, (sx(-3), sy(24) - 20), "镜片平面", 14, (150, 160, 170))

    # 膜 45°
    u = np.array([math.cos(math.radians(-45)), math.sin(math.radians(-45))])
    a, b = C + u * 15, C - u * 15
    line(d, P(a), P(b), TEAL, 9)
    line(d, P(a), P(b), (120, 210, 220), 3)
    txt(d, (sx(-8), sy(54)), "45° 合光膜", 19, TEAL, True)

    # 眼
    ex, ey = P(E)
    d.ellipse([ex - 6 * 9 * S, ey - 6 * 9 * S, ex + 6 * 9 * S, ey + 6 * 9 * S],
              fill=(255, 252, 245), outline=INK, width=2 * S)
    d.ellipse([ex - 6.5 * S, ey - 6.5 * S, ex + 6.5 * S, ey + 6.5 * S], fill=INK)
    txt(d, (sx(24) + 8, sy(34) - 26), "眼位", 18, INK, True)

    # 入射/出射
    din = (C - P50) / np.linalg.norm(C - P50)
    line(d, P(P50), P(C), RED, 4)
    # 反射（错）
    n = np.array([1, 1]) / math.sqrt(2)
    r = din - 2 * (din @ n) * n
    line(d, P(C), P(C + r * 28), RED, 4, dash=6)
    txt(d, (sx(-10) + 30, sy(26) + 8), "按 45° 反射：跑到太阳穴", 17, RED)

    # 正确的 45° 入射方向
    ideal = np.array([0.316, -0.949])
    line(d, P(C), P(C - ideal * 48.8), GREEN, 4)
    # 眼方向
    line(d, P(C), P(E), (120, 120, 126), 2, dash=5)

    # 屏（现在）
    sp = P(P50)
    d.rounded_rectangle([sp[0] - 6 * 9 * S, sp[1] - 2.2 * 9 * S, sp[0] + 6 * 9 * S, sp[1] + 2.2 * 9 * S],
                        radius=3 * S, fill=(40, 42, 48), outline=(90, 60, 60), width=S)
    chip(d, (sx(-55) + 4, sy(62) - 34), "屏（现在：f=50，前伸 51mm）", RED, 17)

    # 屏（侧挂 45° 成立）
    sq = P(P45)
    d.rounded_rectangle([sq[0] - 5 * 9 * S, sq[1] - 2.2 * 9 * S, sq[0] + 5 * 9 * S, sq[1] + 2.2 * 9 * S],
                        radius=3 * S, fill=(236, 244, 240), outline=GREEN, width=2 * S)
    chip(d, (sx(-24), sy(86) - 30), "屏外移 16mm：45° 才成立", GREEN, 17)

    # 尺寸
    txt(d, (sx(-37.5) + 26, sy(62) + 4), "48.7", 16, GRAY)
    txt(d, (sx(-6), sy(40) + 12), "45°", 20, TEAL, True)

    # 图例
    lx, ly = 640, 250
    txt(d, (lx, ly - 34), "俯视", 18, GRAY, True)
    txt(d, (lx, ly), "红线：现在的屏位 + 45° 膜 → 反射偏出 ~39°，进不了眼睛", 16, RED)
    txt(d, (lx, ly + 26), "绿线：同样的 45° 膜，屏要外移到 y≈86（比镜腿外 16mm）", 16, GREEN)
    txt(d, (lx, ly + 52), "灰虚线：眼—膜视线；膜法线是它的 45° 分角线", 16, GRAY)
    txt(d, (lx, ly + 78), "换 f=35：屏退回镜腿面 y=70，膜 ≈52°，前舱不伸出", 16, AMBER)

    # ---------------- 贴膜步骤 ----------------
    x0 = 1230
    d.line([(x0 - 40, 210), (x0 - 40, 960)], fill=(214, 212, 206), width=2)
    txt(d, (x0, 220), "贴膜 7 步", 30, INK, True)
    steps = [
        ("01", "载体", "2mm PC/亚克力平板，比膜大 3mm；不要直接贴弧面镜片"),
        ("02", "裁膜", "镀膜面朝下，新刀片+钢尺一刀划透；留 2mm 余量，切口涂黑"),
        ("03", "清洁", "平板 IPA+无尘布，再过除尘滚轮；戴手套、关风扇"),
        ("04", "干贴", "揭 15mm 背纸→先定一条边→绒布刮板从中心向两边推"),
        ("05", "排气", "小气泡 24h 自消；大气泡从边缘扎孔再压，别扎中间"),
        ("06", "封边", "黑胶带/记号笔封四边，防漏光和边缘反光"),
        ("07", "装框", "偏航 ±10°、俯仰 ±5°、上下 ±5mm；假组调好再锁死"),
    ]
    y = 286
    for num, k, v in steps:
        txt(d, (x0, y), num, 22, TEAL, True)
        txt(d, (x0 + 44, y - 2), k, 21, INK, True)
        # 自动换行（每行 ~20 个汉字）
        s = v
        lines = []
        while s:
            lines.append(s[:19])
            s = s[19:]
        for i, ln in enumerate(lines):
            txt(d, (x0 + 44, y + 34 + i * 28), ln, 16, GRAY)
        y += 46 + 28 * (len(lines) - 1) + 22

    # 底部
    txt(d, (60, 1000), "先假组：用美纹纸把膜和平板粘在框上，戴上看像，角度对了再裁、再贴死。", 17, (140, 140, 145))

    img = img.resize((W, H), Image.LANCZOS)
    path = os.path.join(OUT, "film-mount.png")
    img.save(path)
    print("saved", path)


if __name__ == "__main__":
    main()
