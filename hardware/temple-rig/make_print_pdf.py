"""生成 A4 1:1 纸模展开图 PDF（可直接打印剪裁）。

页面：
  1  封面 / 打印说明 / 1:1 校准尺 / 零件表
  2  3D 结构图
  3  展开图 A：前舱 + 电池舱
  4  展开图 B：膜框 + 龙骨条 + 装配步骤
"""

import os

from PIL import Image, ImageDraw, ImageFont

from riglib import FONT

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
REN = os.path.join(OUT, "renders")

DPI = 300
MM = DPI / 25.4           # 11.811 px/mm
PW, PH = 2480, 3508       # A4 @300dpi
MARGIN = 42               # ~3.5mm 安全边

INK = (24, 25, 28)
GRAY = (110, 112, 118)
LIGHT = (196, 197, 200)
CUT = (20, 20, 22)
FOLD = (120, 122, 128)
TAB = (232, 229, 220)
ACCENT = (30, 110, 150)

TITLE_F = "/System/Library/Fonts/STHeiti Medium.ttc"
BODY_F = "/System/Library/Fonts/Hiragino Sans GB.ttc"


def F(pt, bold=False):
    return ImageFont.truetype(TITLE_F if bold else BODY_F, max(int(round(pt * DPI / 72)), 8))


def txt(d, x_mm, y_mm, s, pt=9, color=INK, bold=False, anchor="la"):
    d.text((x_mm * MM, y_mm * MM), s, font=F(pt, bold), fill=color, anchor=anchor)


def line(d, x0, y0, x1, y1, color=CUT, w=0.45, dash=None):
    p0 = (x0 * MM, y0 * MM)
    p1 = (x1 * MM, y1 * MM)
    px = max(int(round(w * MM)), 1)
    if not dash:
        d.line([p0, p1], fill=color, width=px)
        return
    import math
    L = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
    on = dash * MM
    off = dash * 0.75 * MM
    t = 0.0
    while t < L:
        a = (p0[0] + (p1[0] - p0[0]) * t / L, p0[1] + (p1[1] - p0[1]) * t / L)
        t2 = min(t + on, L)
        b = (p0[0] + (p1[0] - p0[0]) * t2 / L, p0[1] + (p1[1] - p0[1]) * t2 / L)
        d.line([a, b], fill=color, width=px)
        t += on + off


def rect(d, x, y, w, h, outline=CUT, fill=None, lw=0.45):
    d.rectangle([x * MM, y * MM, (x + w) * MM, (y + h) * MM], outline=outline, fill=fill,
                width=max(int(round(lw * MM)), 1))


def poly(d, pts, outline=CUT, fill=None, lw=0.45):
    p = [(x * MM, y * MM) for x, y in pts]
    d.polygon(p, fill=fill)
    if outline:
        d.line(p + [p[0]], fill=outline, width=max(int(round(lw * MM)), 1))


def hatch(d, x, y, w, h, step=1.6, color=(176, 172, 160)):
    """斜线填充（粘接面）。"""
    px0, py0 = x * MM, y * MM
    px1, py1 = (x + w) * MM, (y + h) * MM
    k = px1 - px0 + py1 - py0
    s = -k
    while s < (py1 - py0) + (px1 - px0):
        # 画 y = x + c 的斜线，裁剪到矩形
        x1, y1 = px0, py0 + s
        x2, y2 = px1, py0 + s + (px1 - px0)
        # Cohen-Sutherland 简化：参数裁剪
        dx, dy = x2 - x1, y2 - y1
        t0, t1 = 0.0, 1.0
        ok = True
        for p, q in ((-dx, x1 - px0), (dx, px1 - x1), (-dy, y1 - py0), (dy, py1 - y1)):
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
            d.line([(x1 + dx * t0, y1 + dy * t0), (x1 + dx * t1, y1 + dy * t1)],
                   fill=color, width=max(int(step * 0.18 * MM), 1))
        s += step * MM


# ---------------------------------------------------------------------------
# 盒子展开图
# ---------------------------------------------------------------------------


def box_net(d, x0, y0, sx, sy, sz, axis="z", window=None, tabs=6.0):
    """在 (x0,y0) 画 1:1 盒展开图，返回 bbox(mm)。

    axis: 筒身方向。'z' → 侧面 [sx,sy,sx,sy] 高 sz，端盖 sx×sy。
    绘制的四个侧面里，第 0 面（宽度 sx）是“内面/屏幕面”。
    """
    if axis == "z":
        ws = [sx, sy, sx, sy]
        h = sz
        cap_w, cap_h = sx, sy
        f0_w = sx
    elif axis == "x":
        ws = [sy, sz, sy, sz]
        h = sx
        cap_w, cap_h = sy, sz
        f0_w = sy
    else:
        raise ValueError(axis)

    total_w = sum(ws)
    # 面
    xs = [x0]
    for w in ws:
        xs.append(xs[-1] + w)
    # 主体
    poly(d, [(x0, y0), (x0 + total_w, y0), (x0 + total_w, y0 + h), (x0, y0 + h)])
    for x in xs[1:-1]:
        line(d, x, y0, x, y0 + h, FOLD, 0.35, dash=1.4)

    # 端盖（贴在第 0 面上下）
    cap_top_y = y0 - cap_h
    cap_bot_y = y0 + h
    for cy in (cap_top_y, cap_bot_y):
        poly(d, [(x0, cy), (x0 + cap_w, cy), (x0 + cap_w, cy + cap_h), (x0, cy + cap_h)])
        line(d, x0, cy if cy > y0 else cy + cap_h, x0 + cap_w,
             cy if cy > y0 else cy + cap_h, FOLD, 0.35, dash=1.4)

    # 端盖侧粘接舌（左右）
    for cy in (cap_top_y, cap_bot_y):
        y1, y2 = cy, cy + cap_h
        # 左舌
        poly(d, [(x0, y1 + 1.5), (x0 - tabs, y1 + 1.5 + 1.5), (x0 - tabs, y2 - 1.5 - 1.5),
                 (x0, y2 - 1.5)], outline=None, fill=TAB)
        poly(d, [(x0, y1 + 1.5), (x0 - tabs, y1 + 3.0), (x0 - tabs, y2 - 3.0),
                 (x0, y2 - 1.5)])
        hatch(d, x0 - tabs, y1 + 2.8, tabs - 1, y2 - y1 - 5.6, step=1.5)
        line(d, x0, y1 + 1.5, x0, y2 - 1.5, FOLD, 0.35, dash=1.4)
        # 右舌
        poly(d, [(x0 + cap_w, y1 + 1.5), (x0 + cap_w + tabs, y1 + 3.0),
                 (x0 + cap_w + tabs, y2 - 3.0), (x0 + cap_w, y2 - 1.5)])
        hatch(d, x0 + cap_w + 0.8, y1 + 2.8, tabs - 1.2, y2 - y1 - 5.6, step=1.5)
        line(d, x0 + cap_w, y1 + 1.5, x0 + cap_w, y2 - 1.5, FOLD, 0.35, dash=1.4)

    # 筒身末端粘接舌
    poly(d, [(x0 + total_w, y0 + 1.5), (x0 + total_w + tabs, y0 + 3.0),
             (x0 + total_w + tabs, y0 + h - 3.0), (x0 + total_w, y0 + h - 1.5)])
    hatch(d, x0 + total_w + 0.8, y0 + 2.8, tabs - 1.2, h - 5.6, step=1.5)
    line(d, x0 + total_w, y0 + 1.5, x0 + total_w, y0 + h - 1.5, FOLD, 0.35, dash=1.4)

    # 屏幕窗
    if window:
        ww, wh = window
        cx = x0 + f0_w / 2
        cy = y0 + h / 2
        rect(d, cx - ww / 2, cy - wh / 2, ww, wh, outline=(160, 40, 30), lw=0.5)
        txt(d, cx, cy - wh / 2 - 2.2, f"屏窗 {ww:g}×{wh:g}", 7, (160, 40, 30), anchor="ms")

    x1 = x0 + total_w + tabs
    y1 = min(cap_top_y, y0) - 1
    y2 = max(cap_bot_y + cap_h, y0 + h) + 1
    return (x0 - tabs, y1, x1, y2)


# ---------------------------------------------------------------------------
# 页面
# ---------------------------------------------------------------------------


def page_shell(title, sub, num, total=4):
    img = Image.new("RGB", (PW, PH), (252, 251, 248))
    d = ImageDraw.Draw(img)
    # 页边框
    d.rectangle([MARGIN, MARGIN, PW - MARGIN, PH - MARGIN], outline=(224, 222, 216), width=2)
    txt(d, 15, 14, title, 20, INK, True)
    if sub:
        txt(d, 15, 24, sub, 9.5, GRAY)
    # 页脚
    txt(d, 15, 285, "Verta 眼镜腿调试架 · 1:1 纸模", 7.5, (150, 150, 154))
    txt(d, 195, 285, f"{num} / {total}", 7.5, (150, 150, 154), anchor="ra")
    return img, d


def page1():
    img, d = page_shell("Verta 眼镜腿调试架 · 1:1 纸模展开图",
                        "按 A4 实际大小打印（不要“适合页面”），卡纸 200–300g；实线裁、虚线折、灰面粘", 1)
    # 打印说明
    y = 40
    txt(d, 15, y, "打印设置", 11, INK, True)
    lines = [
        "纸张：A4；缩放：100% / 实际大小；不要勾选“适应边框”。",
        "用尺量下面这条 100mm 校准线，误差 >1mm 就重新打印。",
        "纸模只验证尺寸、开孔位置和佩戴干涉，不承重。",
    ]
    for i, s in enumerate(lines):
        txt(d, 15, y + 6 + i * 5.2, "· " + s, 8.6, (60, 61, 66))

    # 校准尺
    ry = 62
    line(d, 15, ry, 115, ry, INK, 0.9)
    for i in range(0, 101, 5):
        h = 3.2 if i % 10 == 0 else 1.8
        line(d, 15 + i, ry, 15 + i, ry - h, INK, 0.5)
        if i % 10 == 0:
            txt(d, 15 + i, ry + 1.8, str(i), 6.5, GRAY, anchor="ma")
    txt(d, 118, ry - 1.6, "100 mm 校准线", 8, INK, True)

    # 零件表
    ty = 78
    txt(d, 15, ty, "零件表（成品尺寸，单位 mm）", 11, INK, True)
    rows = [
        ("A", "前舱（OLED）", "28 × 13 × 29", "卡纸 0.3", "P3", "开屏窗 21.7×10.9"),
        ("B", "电池舱", "46 × 14 × 18", "卡纸 0.3", "P3", "—"),
        ("C", "膜框", "44 × 34，窗 30×22", "卡纸 0.3", "P4", "折 45° 脚"),
        ("D", "龙骨条", "148 × 9", "2mm 塑料/泡棉", "P4", "扎带槽 ×3"),
    ]
    colx = [15, 24, 62, 100, 132, 146]
    head = ["件号", "名称", "成品尺寸", "材料", "页", "备注"]
    for i, h in enumerate(head):
        txt(d, colx[i], ty + 6, h, 7.5, GRAY, True)
    line(d, 15, ty + 10.5, 195, ty + 10.5, LIGHT, 0.4)
    for r, row in enumerate(rows):
        yy = ty + 14 + r * 7
        for i, cell in enumerate(row):
            txt(d, colx[i], yy, cell, 7.8, INK)
        line(d, 15, yy + 5.6, 195, yy + 5.6, (235, 233, 228), 0.3)

    # 图例
    ly = 120
    txt(d, 15, ly, "线型说明", 11, INK, True)
    line(d, 15, ly + 7, 45, ly + 7, CUT, 0.5)
    txt(d, 48, ly + 4.5, "裁切线（实线，美工刀 + 钢尺）", 8)
    line(d, 15, ly + 14, 45, ly + 14, FOLD, 0.35, dash=1.4)
    txt(d, 48, ly + 11.5, "折线（虚线，先用没水的笔压痕再折）", 8)
    d.rectangle([15 * MM, (ly + 18) * MM, 45 * MM, (ly + 24) * MM], fill=TAB)
    hatch(d, 15, ly + 18, 30, 6, step=1.5)
    txt(d, 48, ly + 18.5, "粘接面（灰色斜线，涂胶/双面胶）", 8)

    # 纸模流程
    sy = 152
    txt(d, 15, sy, "做纸模的顺序", 11, INK, True)
    steps = [
        "1  先裁 A 前舱：沿实线裁外轮廓，屏窗用刀尖沿框线慢慢划透，别一刀切歪。",
        "2  折：所有虚线都先用圆珠笔/没水的笔 + 钢尺压一道痕，再折，边缘才直。",
        "3  粘：先粘筒身（侧壁成筒），再粘两端盖；灰面涂胶，压 30 秒。",
        "4  套到眼镜腿上：胶带临时固定，闭眼摸一摸眉骨、耳顶、太阳穴有没有顶到。",
        "5  记录要改的尺寸（长了/厚了/挡视线），回 3D 改参数，重出这张图。",
    ]
    for i, s in enumerate(steps):
        txt(d, 15, sy + 6 + i * 6.4, s, 8.4, (52, 53, 58))

    # 提示框
    bx, by, bw, bh = 15, 232, 180, 34
    d.rounded_rectangle([bx * MM, by * MM, (bx + bw) * MM, (by + bh) * MM], radius=4 * MM,
                        fill=(246, 243, 234), outline=(224, 218, 202), width=2)
    txt(d, bx + 4, by + 4, "注意", 9, (140, 100, 40), True)
    txt(d, bx + 4, by + 10.5, "纸模按成品外轮廓画，卡纸厚度 0.3mm，比 3D 打印件薄；", 8.2, (90, 80, 60))
    txt(d, bx + 4, by + 16.5, "装到眼镜上时，纸模与镜腿之间会有 2mm 左右缝隙，属正常。", 8.2, (90, 80, 60))
    txt(d, bx + 4, by + 22.5, "真正的打印件要把配合面留 0.2mm 间隙、M2 孔做 2.2mm。", 8.2, (90, 80, 60))
    return img


def page2():
    img, d = page_shell("3D 结构 / 装配位置", "右镜腿 · 单位 mm · 附加 72g / 全重 84g", 2)
    hero = Image.open(os.path.join(REN, "hero_print.png")).convert("RGB")
    w_mm = 178
    h_mm = w_mm * hero.size[1] / hero.size[0]
    hero = hero.resize((int(w_mm * MM), int(h_mm * MM)), Image.LANCZOS)
    img.paste(hero, (int(16 * MM), int(38 * MM)))
    d.rectangle([16 * MM, 38 * MM, (16 + w_mm) * MM, (38 + h_mm) * MM],
                outline=(226, 224, 218), width=2)
    txt(d, 16, 38 + h_mm + 3, "A 屏舱 / B 主控 / C 电池 / D 龙骨 + 扎带；前舱屏朝内，电池在耳后配重", 8, GRAY)

    # 关键尺寸表
    ty = 160
    txt(d, 15, ty, "关键尺寸", 11, INK, True)
    rows = [
        ("总长（含前舱）", "210 mm"),
        ("前舱 A", "28 × 13 × 29 · 屏窗 21.7×10.9"),
        ("主控 B", "63 × 25.5 × 3.8（拆排针）"),
        ("电池 C", "46 × 18 × 14 · 30 g"),
        ("屏到合光膜", "48.7 mm"),
        ("耳顶支点", "x = 126 mm"),
        ("附加重量 / 全重", "72 g / 84 g"),
    ]
    for i, (k, v) in enumerate(rows):
        yy = ty + 7 + i * 6.6
        txt(d, 15, yy, k, 8, GRAY)
        txt(d, 52, yy, v, 8, INK)

    # 侧视缩略
    side = Image.open(os.path.join(REN, "side.png")).convert("RGB")
    sw = 80
    sh = sw * side.size[1] / side.size[0]
    side = side.resize((int(sw * MM), int(sh * MM)), Image.LANCZOS)
    img.paste(side, (int(112 * MM), int(ty * MM)))
    d.rectangle([112 * MM, ty * MM, (112 + sw) * MM, (ty + sh) * MM],
                outline=(226, 224, 218), width=2)
    txt(d, 112, ty + sh + 2, "侧视：长度分配与重心", 7.5, GRAY)

    txt(d, 15, 228, "纸模重点验证三件事：", 9, INK, True)
    for i, t in enumerate(["① 前舱会不会顶到眉骨 / 镜片外缘；",
                           "② 电池舱压不压耳后，低头会不会掉；",
                           "③ 210mm 总长能不能放进你的眼镜盒。"]):
        txt(d, 15, 234 + i * 5.6, t, 8.2, (58, 59, 64))
    return img


def check_bbox(name, bb, lo=(14, 30), hi=(196, 278)):
    ok = bb[0] >= lo[0] and bb[1] >= lo[1] and bb[2] <= hi[0] and bb[3] <= hi[1]
    print(f"  {name}: x {bb[0]:.0f}..{bb[2]:.0f}  y {bb[1]:.0f}..{bb[3]:.0f}  {'OK' if ok else 'OUT OF PAGE'}")
    return ok


def page3():
    img, d = page_shell("展开图 A：前舱 + 电池舱", "1:1 · 单位 mm · 实线裁 / 虚线折 / 灰面粘", 3)
    # A 前舱 28 x 13 x 29（筒身沿 Z：侧面 28,13,28,13，高 29）
    ax, ay = 45, 55
    bb = box_net(d, ax, ay, 28, 13, 29, axis="z", window=(21.74, 10.86))
    check_bbox("A 前舱", bb)
    txt(d, ax - 6, 28, "A  前舱", 12, INK, True)
    txt(d, ax - 6, 34, "28 × 13 × 29 · 内面开 21.7×10.9 屏窗（屏朝内）", 7.8, GRAY)
    txt(d, ax + 14, ay + 46, "内面（开窗面）朝头部，屏贴在内侧", 7.6, ACCENT, anchor="ma")

    # B 电池舱 46 x 14 x 18（筒身沿 X：侧面 14,18,14,18，高 46）
    bx, by = 118, 148
    bb2 = box_net(d, bx, by, 46, 14, 18, axis="x")
    check_bbox("B 电池舱", bb2)
    txt(d, bx - 6, 116, "B  电池舱", 12, INK, True)
    txt(d, bx - 6, 122, "46 × 14 × 18", 7.8, GRAY)

    # 尺寸标注
    line(d, ax, ay + 52, ax + 82, ay + 52, GRAY, 0.35)
    txt(d, ax + 41, ay + 53.5, "82（展开周长）", 7, GRAY, anchor="ma")
    line(d, ax - 8, ay, ax - 8, ay + 29, GRAY, 0.35)
    txt(d, ax - 9, ay + 14.5, "29", 7, GRAY, anchor="rm")

    txt(d, 15, 240, "说明：A 的四个侧面依次是 28 / 13 / 28 / 13，端盖 28×13；B 依次 14 / 18 / 14 / 18，端盖 14×18。",
        8, (70, 70, 75))
    txt(d, 15, 246, "端盖先折 90° 再粘；屏窗四角可先用刀尖扎孔定位，再沿线切。", 8, (70, 70, 75))
    return img


def page4():
    img, d = page_shell("展开图 B：膜框 + 龙骨条", "1:1 · 单位 mm · 膜框只验证尺寸，角度现场调", 4)
    # 膜框 44x34，窗 30x22
    fx, fy = 40, 60
    rect(d, fx, fy, 44, 34)
    rect(d, fx + 7, fy + 6, 30, 22, outline=(160, 40, 30), lw=0.5)
    txt(d, fx + 22, fy + 15, "膜 30×22", 7.6, (160, 40, 30), anchor="mm")
    # 折脚 45°
    poly(d, [(fx + 5, fy + 34), (fx + 39, fy + 34), (fx + 39, fy + 44), (fx + 5, fy + 44)])
    hatch(d, fx + 5, fy + 34, 34, 10, step=1.6)
    line(d, fx + 5, fy + 34, fx + 39, fy + 34, FOLD, 0.35, dash=1.4)
    txt(d, fx + 22, fy + 38, "折脚：贴到镜腿上", 7, (90, 85, 70), anchor="mm")
    txt(d, fx - 2, fy - 10, "C  膜框", 12, INK, True)
    txt(d, fx - 2, fy - 4, "44 × 34，窗 30 × 22，下折脚 10", 8, GRAY)

    # 龙骨条 148x9
    sx, sy = 30, 140
    rect(d, sx, sy, 148, 9)
    for x in (34, 76, 104):
        # 扎带槽 3x2（龙骨起点在镜腿 x=2）
        rect(d, sx + x - 1.5, sy + 3.5, 3, 2, outline=(160, 40, 30), lw=0.45)
    txt(d, sx + 2, sy - 13, "D  龙骨条", 12, INK, True)
    txt(d, sx + 2, sy - 7, "148 × 9（2mm 塑料/泡棉）· 扎带槽 3×2，位置 x=36 / 78 / 106（相对镜腿前端）", 7.8, GRAY)

    # 装配步骤
    ty = 175
    txt(d, 15, ty, "装配步骤", 12, INK, True)
    steps = [
        ("1", "裁", "把 A/B/C/D 四块沿实线裁下；A 的屏窗、D 的三个槽一起挖掉。"),
        ("2", "折", "所有虚线压痕后折；端盖折 90°，粘接舌朝内。"),
        ("3", "粘", "先成筒再封盖；A 的内面（开窗那面）朝头部，屏贴在里面。"),
        ("4", "装", "D 条贴在镜腿外侧，用扎带在 36/78/106 三点固定；A、B 贴在 D 上。"),
        ("5", "调", "C 膜框先假组：折脚贴镜腿，转到像进眼睛再固定（角度现场定）。"),
        ("6", "记", "把干涉/尺寸问题记下来，回 3D 改参数，重新导这张 PDF。"),
    ]
    for i, (n, k, v) in enumerate(steps):
        yy = ty + 8 + i * 10
        txt(d, 15, yy, n, 10, ACCENT, True)
        txt(d, 22, yy, k, 9.5, INK, True)
        txt(d, 30, yy + 0.3, v, 8.2, (58, 59, 64))

    # 底部提示
    d.rounded_rectangle([15 * MM, 250 * MM, 195 * MM, 272 * MM], radius=4 * MM,
                        fill=(246, 243, 234), outline=(224, 218, 202), width=2)
    txt(d, 19, 253, "打印后先做两件事", 9, (140, 100, 40), True)
    txt(d, 19, 259, "① 量 100mm 校准线；② 把纸模套到眼镜腿上，看前舱会不会顶到眉骨/镜片。",
        8.2, (90, 80, 60))
    txt(d, 19, 265, "纸模通过了，再把 build.py 里的尺寸定下来去打印尼龙/树脂件。", 8.2, (90, 80, 60))
    return img


def main():
    pages = [page1(), page2(), page3(), page4()]
    path = os.path.join(OUT, "Verta-A4-paper-template.pdf")
    pages[0].save(path, "PDF", resolution=DPI, save_all=True, append_images=pages[1:])
    print("saved", path, os.path.getsize(path) / 1e6, "MB")


if __name__ == "__main__":
    main()