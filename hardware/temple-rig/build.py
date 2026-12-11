"""Verta 眼镜腿调试架 — 参数化 3D 结构布局

运行：
    python build.py            # 出全部图 + OBJ + viewer 数据
    python build.py --quick    # 只出 hero / side

所有尺寸单位 mm。右镜腿、右手坐标系：
    +X 脑后  +Y 右侧（外）  +Z 上
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from riglib import (Camera, FONT, Mesh, Renderer, box, cyl, dashed_line, dim_line,
                    export_obj, label, merge, nrm, prism, rbox, rounded_rect,
                    screen_texture, sweep_rect, tube, rot_z)

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
REN = os.path.join(OUT, "renders")
os.makedirs(REN, exist_ok=True)

# ---------------------------------------------------------------------------
# 关键尺寸（改这里就能重排）
# ---------------------------------------------------------------------------

TEMPLE_Y = 68.2          # 镜腿中心线 Y
TEMPLE_Y_IN = 66.4       # 内表面（贴头一侧）
TEMPLE_Y_OUT = 70.0      # 外表面（挂载基准面）
TEMPLE_Z_TOP = 5.2
TEMPLE_Z_BOT = -2.8

SPINE_Y0, SPINE_Y1 = 70.0, 72.6
SPINE_Z0, SPINE_Z1 = -3.4, 5.6
SPINE_X0, SPINE_X1 = 2.0, 150.0

# OLED 前舱
POD_X0, POD_X1 = -51.5, -23.5
POD_CX = (POD_X0 + POD_X1) / 2
POD_Y0, POD_Y1 = 62.5, 75.5
POD_Z0, POD_Z1 = -13.0, 16.0
OLED_W, OLED_H = 21.74, 10.86       # 有效显示区
OLED_PCB = 27.0

# ESP32-S3-DevKitC-1（拆掉排针）
PCB_X0, PCB_X1 = 8.0, 71.0
PCB_Z0, PCB_Z1 = -7.75, 17.75
PCB_Y = 73.4                        # PCB 中心面

# 电池 5V 软包 46 × 18 × 14
BATT_X0, BATT_X1 = 112.0, 158.0
BATT_Z0, BATT_Z1 = -9.0, 9.0
BATT_Y0, BATT_Y1 = 69.0, 83.0

# 光学参考
EYE = np.array([24.0, 34.0, 0.0])
COMB = np.array([6.0, 40.0, 0.0])
LENS_X = -1.6

COL = dict(
    acetate=(0.115, 0.115, 0.13),
    metal=(0.60, 0.62, 0.66),
    shell=(0.855, 0.840, 0.805),
    shell_d=(0.70, 0.69, 0.66),
    pcb=(0.075, 0.115, 0.10),
    pcb_dark=(0.05, 0.06, 0.07),
    shield=(0.70, 0.72, 0.75),
    screen=(0.035, 0.05, 0.065),
    batt=(0.20, 0.25, 0.31),
    label_bg=(0.93, 0.93, 0.91),
    cable=(0.075, 0.075, 0.085),
    red=(0.62, 0.11, 0.11),
    glass=(0.55, 0.74, 0.86),
    combiner=(0.45, 0.85, 0.80),
    hook=(26, 26, 28),
    foam=(0.18, 0.18, 0.19),
    gold=(0.78, 0.62, 0.30),
)


# ---------------------------------------------------------------------------
# 场景
# ---------------------------------------------------------------------------


def build_scene():
    """返回 parts 列表：dict(name, mesh, color, alpha, mass, group, explode, label)"""
    P = []

    def add(name, mesh, color, mass=0.0, group="", explode=(0, 0, 0),
            alpha=1.0, tag="", show=True):
        mesh.color = np.array(color, float)
        mesh.alpha = alpha
        P.append(dict(name=name, mesh=mesh, color=np.array(color), mass=mass,
                      group=group, explode=np.array(explode, float), alpha=alpha,
                      tag=tag, show=show))

    # --- 镜腿本体 -------------------------------------------------------
    path = np.array([[0, TEMPLE_Y, 1.2], [12, TEMPLE_Y, 1.2], [40, TEMPLE_Y, 1.1],
                     [80, TEMPLE_Y, 1.0], [110, TEMPLE_Y, 0.9], [138, TEMPLE_Y, 0.8]])
    hh = np.array([4.0, 4.0, 3.95, 3.7, 3.4, 3.0])
    th = np.array([3.6, 3.6, 3.5, 3.3, 3.0, 2.7])
    add("镜腿", sweep_rect(path, hh, th / 2, name="temple"), COL["acetate"],
        mass=9.5, group="glass", tag="glass")

    # 铰链
    hinge = box(8.0, 7.0, 9.6, c=(-3.0, 66.7, 0.6), name="hinge")
    add("铰链", hinge, COL["metal"], mass=2.0, group="glass", tag="glass")
    barrel = cyl(2.2, 9.4, axis="z", seg=20, c=(-0.5, 65.6, 0.6), name="barrel")
    add("铰链轴", barrel, (0.45, 0.47, 0.50), mass=0.6, group="glass", tag="glass")

    # 镜片（参考，半透明）
    lens_poly = rounded_rect(42, 46, 9, seg=7)
    lens = prism(lens_poly, 0.7, axis="x", c=(LENS_X, 40.0, 0.5), name="lens")
    add("镜片(参考)", lens, COL["glass"], mass=0.0, group="ghost", alpha=0.16,
        tag="ghost", show=False)

    # 合光膜 45°
    comb_poly = rounded_rect(31, 22, 3, seg=5)
    comb = prism(comb_poly, 0.25, axis="y", c=(0, 0, 0), name="combiner")
    comb = comb.xform(rot_z(math.radians(-45)), (COMB[0], COMB[1], COMB[2]))
    add("合光膜(参考)", comb, COL["combiner"], mass=0.0, group="ghost",
        alpha=0.22, tag="ghost", show=False)

    # 眼位
    eye = rbox(15, 15, 15, e=0.85, nu=30, nv=16, c=tuple(EYE), name="eye")
    add("眼位(参考)", eye, (0.55, 0.62, 0.70), mass=0.0, group="ghost", alpha=0.30,
        tag="ghost", show=False)

    # --- 前舱：OLED ------------------------------------------------------
    pod = rbox(POD_X1 - POD_X0, POD_Y1 - POD_Y0, POD_Z1 - POD_Z0, e=0.22, nu=52, nv=26,
               c=((POD_X0 + POD_X1) / 2, (POD_Y0 + POD_Y1) / 2, (POD_Z0 + POD_Z1) / 2),
               name="pod")
    add("前舱壳", pod, COL["shell"], mass=4.0, group="pod", explode=(-10, 34, 8),
        tag="A")
    # 前面板散热槽 / 装饰
    for i in range(3):
        z = 8.0 + i * 2.2
        add(f"前舱槽{i}", box(0.6, 9.0, 0.9, c=(POD_X0 + 0.8, 69.0, z)), COL["shell_d"],
            mass=0.0, group="pod", explode=(-10, 34, 8))

    # 屏幕玻璃 + 有效区
    glass = box(24.6, 0.8, 15.2, c=(POD_CX, 62.30, 1.6), name="oled_glass")
    add("OLED 盖板", glass, (0.07, 0.075, 0.085), mass=1.0, group="pod",
        explode=(-10, 30, 8), tag="A")
    scr = box(OLED_W, 0.35, OLED_H, c=(POD_CX, 61.82, 1.6), name="screen")
    add("OLED 屏幕", scr, COL["screen"], mass=0.0, group="pod", explode=(-10, 29, 8),
        tag="A")

    # 内部模块（爆炸图可见）
    oled_pcb = box(OLED_PCB, 1.2, OLED_PCB, c=(POD_CX, 63.6, 1.6), name="oled_pcb")
    add("OLED 模块", oled_pcb, COL["pcb_dark"], mass=4.0, group="pod",
        explode=(-10, 22, 8), tag="A")

    # 前舱与铰链的连接臂
    add("前舱支臂", box(30.5, 4.4, 9.0, c=(-14.75, 68.0, 2.0)), COL["shell"],
        mass=2.6, group="pod", explode=(-10, 18, 4), tag="A")
    for sx in (-26.0, -3.0):
        add(f"M2×8 {sx:.0f}", cyl(0.9, 9.0, axis="z", seg=12, c=(sx, 68.0, 3.0)),
            COL["metal"], mass=0.2, group="pod", explode=(-10, 18, 4))

    # --- 龙骨 ------------------------------------------------------------
    spine = box(SPINE_X1 - SPINE_X0, SPINE_Y1 - SPINE_Y0, SPINE_Z1 - SPINE_Z0,
                c=((SPINE_X0 + SPINE_X1) / 2, (SPINE_Y0 + SPINE_Y1) / 2,
                   (SPINE_Z0 + SPINE_Z1) / 2), name="spine")
    add("龙骨", spine, COL["shell"], mass=6.0, group="spine", tag="D")
    # 龙骨减重槽（视觉细节）
    for x in (24, 44, 120):
        add(f"减重槽{x}", box(10.0, 0.8, 4.0, c=(x, 72.62, 1.0)), COL["shell_d"],
            mass=0.0, group="spine")
    # 贴合泡棉
    add("泡棉", box(140.0, 0.8, 8.0, c=(74.0, 69.55, 1.1)), COL["foam"],
        mass=1.0, group="spine")

    # --- 主控笼 ----------------------------------------------------------
    for z in (PCB_Z1 - 0.8, PCB_Z0 + 0.8):
        add(f"笼轨{z:.0f}", box(67.0, 3.2, 2.4, c=((PCB_X0 + PCB_X1) / 2, 74.2, z)),
            COL["shell"], mass=0.8, group="cage")
    for x in (PCB_X0 + 2, PCB_X1 - 2):
        add(f"笼柱{x:.0f}", box(3.0, 3.2, 25.5, c=(x, 74.2, 5.0)), COL["shell"],
            mass=0.4, group="cage")

    # PCB
    pcb = box(PCB_X1 - PCB_X0, 1.6, PCB_Z1 - PCB_Z0,
              c=((PCB_X0 + PCB_X1) / 2, PCB_Y, 5.0), name="pcb")
    add("ESP32-S3", pcb, COL["pcb"], mass=7.5, group="mcu", explode=(0, 40, 22), tag="B")
    # 屏蔽罩
    add("屏蔽罩", box(21.0, 2.0, 15.0, c=(31.0, 75.2, 5.2)), COL["shield"], mass=1.5,
        group="mcu", explode=(0, 44, 22))
    # 模组天线区
    add("天线", box(11.0, 0.35, 11.0, c=(64.5, 74.28, 8.0)), (0.11, 0.11, 0.12),
        mass=0.0, group="mcu", explode=(0, 40, 22))
    # USB-C（朝前）
    add("USB-C", box(5.2, 3.2, 3.8, c=(9.6, 73.2, 2.0)), COL["shield"], mass=1.0,
        group="mcu", explode=(0, 40, 22))
    for i, x in enumerate((17.0, 20.0)):
        add(f"按键{i}", box(2.2, 1.4, 2.2, c=(x, 74.6, 5.0)), (0.12, 0.12, 0.13),
            mass=0.1, group="mcu", explode=(0, 42, 22))
    # 电源/电池接口（后端）
    add("电池座", box(6.0, 4.0, 5.0, c=(68.0, 73.2, -5.2)), (0.88, 0.88, 0.86),
        mass=0.4, group="mcu", explode=(0, 40, 22))
    add("I2C 座", box(5.0, 4.0, 3.0, c=(12.0, 73.2, -6.4)), (0.88, 0.88, 0.86),
        mass=0.3, group="mcu", explode=(0, 40, 22))

    # --- 电池 ------------------------------------------------------------
    batt = rbox(BATT_X1 - BATT_X0, BATT_Y1 - BATT_Y0, BATT_Z1 - BATT_Z0, e=0.28,
                nu=60, nv=30, c=((BATT_X0 + BATT_X1) / 2, (BATT_Y0 + BATT_Y1) / 2,
                                 (BATT_Z0 + BATT_Z1) / 2), name="battery")
    add("5V 电池", batt, COL["batt"], mass=30.0, group="batt", explode=(12, 40, -6),
        tag="C")
    add("电池标签", box(26.0, 0.3, 9.0, c=(134.0, 82.85, 1.2)), COL["label_bg"],
        mass=0.0, group="batt", explode=(12, 46, -6))
    add("电量灯", cyl(1.1, 0.6, axis="y", seg=14, c=(150.0, 82.7, 4.5)),
        (0.35, 0.95, 0.55), mass=0.0, group="batt", explode=(12, 46, -6))
    add("充电口", box(6.0, 2.4, 1.6, c=(113.0, 82.4, -4.0)), (0.06, 0.06, 0.07),
        mass=0.0, group="batt", explode=(12, 46, -6))

    # 电池托（U 型）
    add("电池托底", box(46.0, 13.0, 2.2, c=(135.0, 76.0, -10.0)), COL["shell"],
        mass=2.0, group="batt", explode=(12, 30, -10))
    add("电池托前壁", box(2.2, 13.0, 16.0, c=(111.6, 76.0, 0.0)), COL["shell"],
        mass=1.2, group="batt", explode=(12, 30, -10))
    add("电池托后壁", box(2.2, 13.0, 16.0, c=(158.4, 76.0, 0.0)), COL["shell"],
        mass=1.2, group="batt", explode=(12, 30, -10))

    # 耳钩（软胶）
    hook_path = np.array([[151.0, 69.0, -7.0], [155.0, 68.4, -12.0], [157.0, 67.8, -18.0],
                          [156.0, 67.2, -24.0]], float)
    add("耳钩", sweep_rect(hook_path, [3.0, 2.8, 2.4, 1.8], [1.5, 1.4, 1.2, 1.0]),
        COL["hook"], mass=2.0, group="batt")

    # --- 线束 ------------------------------------------------------------
    # OLED 排线：前舱 → 龙骨下缘 → 主控前端
    ribbon_pts = np.array([[-5.0, 69.0, -7.2], [-1.0, 69.6, -4.8], [6.0, 70.8, -4.6],
                           [14.0, 71.8, -5.2], [17.0, 72.4, -6.2]], float)
    for i in range(4):
        off = (i - 1.5) * 1.15
        pts = ribbon_pts + np.array([0, off * 0.55, off * 0.35])
        add(f"排线{i}", tube(pts, 0.42, seg=6), (0.16, 0.16, 0.18), mass=0.05,
            group="cable", tag="E")
    # 电源线：电池 → 主控后端
    pwr = np.array([[112.0, 74.0, -7.0], [104.0, 72.6, -5.6], [92.0, 71.6, -4.6],
                    [80.0, 71.6, -4.6], [72.0, 72.4, -5.4]], float)
    add("电源线 +", tube(pwr + np.array([0, 0.8, 0.5]), 0.62, seg=7), COL["red"],
        mass=0.3, group="cable", tag="E")
    add("电源线 -", tube(pwr - np.array([0, 0.8, -0.5]), 0.62, seg=7), (0.08, 0.08, 0.09),
        mass=0.3, group="cable", tag="E")
    # 电源开关
    add("电源开关", box(9.0, 5.0, 6.0, c=(103.0, 71.5, 1.0)), (26, 26, 28),
        mass=0.8, group="cable", tag="E")

    # --- 扎带 ------------------------------------------------------------
    def tie(x, y0, y1, z0, z1, w=3.0, t=1.1):
        m = []
        m.append(box(w, y1 - y0, t, c=(x, (y0 + y1) / 2, z1)))
        m.append(box(w, t, z1 - z0, c=(x, y0, (z0 + z1) / 2)))
        m.append(box(w, t, z1 - z0, c=(x, y1, (z0 + z1) / 2)))
        m.append(box(w, y1 - y0, t, c=(x, (y0 + y1) / 2, z0)))
        return merge(m)

    for x, (y0, y1, z0, z1) in [(36, (65.9, 73.1, -5.2, 6.2)), (78, (65.9, 73.1, -5.2, 6.2)),
                                (106, (65.9, 73.1, -5.2, 6.2))]:
        add(f"扎带{x}", tie(x, y0, y1, z0, z1), COL["hook"], mass=0.2, group="tie",
            tag="D")
        add(f"扎带扣{x}", box(4.4, 2.2, 4.0, c=(x, 73.4, 2.2)), COL["hook"],
            mass=0.2, group="tie")
    add("电池绑带", tie(132, 68.2, 83.8, -11.2, 10.4, w=5.0, t=1.4), COL["hook"],
        mass=0.4, group="tie", tag="C")

    # 理线夹
    add("理线夹", box(5.0, 6.0, 4.0, c=(90.0, 71.2, -5.0)), COL["shell"],
        mass=0.3, group="cable")
    return P


# ---------------------------------------------------------------------------
# 质量 / 重心
# ---------------------------------------------------------------------------


def mass_table(parts):
    rows = {}
    for p in parts:
        g = p["group"]
        if g in ("ghost",):
            continue
        rows.setdefault(g, [0.0, np.zeros(3)])
        m = p["mass"]
        rows[g][0] += m
        rows[g][1] += m * p["mesh"].center()
    total = sum(v[0] for v in rows.values())
    cg = sum(v[1] for v in rows.values()) / max(total, 1e-9)
    return rows, total, cg


# ---------------------------------------------------------------------------
# 渲染工具
# ---------------------------------------------------------------------------


def scene_parts(parts, explode=0.0, hide=("ghost",), hide_names=()):
    out = []
    for p in parts:
        if p["group"] in hide or p["name"] in hide_names or not p.get("show", True):
            continue
        m = p["mesh"]
        if explode:
            m = m.translate(p["explode"] * explode)
        out.append((m, p))
    return out


def fit_camera(cam, meshes, W, H, margin=0.86):
    pts = np.vstack([m.V for m in meshes])
    if cam.ortho:
        for _ in range(4):
            sx, sy, _ = cam.project(pts, W, H)
            ext = max(sy.max() - sy.min(), (sx.max() - sx.min()) * H / W)
            cam.ortho_h = cam.ortho_h * ext / (H * margin)
    else:
        d0 = np.linalg.norm(cam.eye - cam.target)
        for _ in range(7):
            sx, sy, _ = cam.project(pts, W, H)
            ext = max((sy.max() - sy.min()) / H, (sx.max() - sx.min()) / W)
            f = ext / margin
            f = min(max(f, 0.6), 2.2)
            d = np.linalg.norm(cam.eye - cam.target)
            cam.eye = cam.target + (cam.eye - cam.target) * f
            if abs(f - 1) < 0.004:
                break
    return cam


def render(parts, cam, W, H, ss=2, outline=True, ghost=True, bg=None, fit=None):
    meshes = [m for m, p in parts]
    if fit is not None:
        fit_camera(cam, meshes, W * ss, H * ss, fit)
    kw = dict(bg_top=(0.982, 0.977, 0.965), bg_bot=(0.905, 0.897, 0.878))
    R = Renderer(cam, W, H, ss=ss, **kw)
    opaque = [(m, i) for i, (m, p) in enumerate(parts) if m.alpha >= 0.999]
    trans = [(m, i) for i, (m, p) in enumerate(parts) if m.alpha < 0.999]
    R.add(opaque)
    if outline:
        R.outlines([(m, i) for i, (m, p) in enumerate(parts)])
    if trans:
        R.add(trans, alpha_pass=True)
    return R


def save(R, name):
    path = os.path.join(REN, name)
    R.image().save(path)
    print("  ->", os.path.relpath(path, HERE))


def proj(cam, p, W, H, ss):
    sx, sy, z = cam.project(np.asarray(p, float).reshape(1, 3), W * ss, H * ss)
    return (float(sx[0]), float(sy[0])), float(z[0])


def model_bbox_id(R, ss):
    ids = R.idbuf
    ys, xs = np.where(ids >= 0)
    if len(xs) == 0:
        return (0, 0, R.W, R.H)
    return (xs.min() / ss, ys.min() / ss, xs.max() / ss, ys.max() / ss)


def auto_label(draw, R, W, H, ss, anchor_w, title, sub="", occupied=None,
               prefer="right", margin=18, size=21, accent=None):
    """把标签放在不压模型、不压其他标签的位置。anchor_w 为世界坐标。"""
    (ax, ay), z = proj(cam=R.cam, p=anchor_w, W=W, H=H, ss=ss)
    ax, ay = ax / ss, ay / ss
    f1 = FONT.get(int(size * ss), bold=True)
    f2 = FONT.get(int(size * 0.78 * ss))
    b1 = draw.textbbox((0, 0), title, font=f1)
    w1, h1 = b1[2] - b1[0], b1[3] - b1[1]
    w2 = draw.textbbox((0, 0), sub, font=f2)[2] if sub else 0
    bw = max(w1, w2) / ss + 48
    bh = (h1 + (h1 * 0.78 + 6 if sub else 0)) / ss + 36
    occupied = occupied if occupied is not None else []
    # 候选位置：围绕锚点的若干方位
    cands = []
    for dist in (70, 105, 140, 175, 210):
        for ang in (0, -25, 25, -50, 50, -75, 75, 180):
            a = math.radians(ang + (0 if prefer == "right" else 180))
            dirx, diry = math.cos(a), math.sin(a)
            for corner in (0, 1):
                x = ax + dirx * dist - (bw if dirx < 0 else 0)
                y = ay + diry * dist - (bh if diry < 0 else 0)
                cands.append((x, y))
    best, best_score = None, 1e18
    ids = R.idbuf[::ss, ::ss]
    for (x, y) in cands:
        x = min(max(x, margin), max(margin, W - bw - margin))
        y = min(max(y, margin), max(margin, H - bh - margin))
        box_r = (x, y, x + bw, y + bh)
        # 压模型比例
        x0, y0 = int(x), int(y)
        x1, y1 = int(x + bw), int(y + bh)
        sub_ids = ids[max(0, y0):y1, max(0, x0):x1]
        cov = float((sub_ids >= 0).mean()) if sub_ids.size else 1.0
        ov = 0.0
        for o in occupied:
            ix = max(0, min(box_r[2], o[2]) - max(box_r[0], o[0]))
            iy = max(0, min(box_r[3], o[3]) - max(box_r[1], o[1]))
            ov += ix * iy
        dist = math.hypot(x + bw / 2 - ax, y + bh / 2 - ay)
        score = cov * 900 + ov * 3.0 + dist * 0.55
        if score < best_score:
            best_score, best = score, box_r
    x, y, _, _ = best
    label(draw, (x * ss, y * ss), title, sub, anchor=(ax * ss, ay * ss), size=size,
          ss=ss, accent=accent)
    occupied.append(best)
    return best


# ---------------------------------------------------------------------------
# 图纸辅助
# ---------------------------------------------------------------------------

INK = (86, 88, 94)
INK_D = (32, 33, 36)


def bbox_px(R, ss):
    ys, xs = np.where(R.idbuf >= 0)
    if len(xs) == 0:
        return (0, 0, R.W / ss, R.H / ss)
    return (xs.min() / ss, ys.min() / ss, xs.max() / ss, ys.max() / ss)


def compose(parts, cam, W, H, ss=2, margin=0.84, center_y=0.45, hide=("ghost",),
            explode=0.0, hide_names=()):
    pp = scene_parts(parts, explode=explode, hide=hide, hide_names=hide_names)
    meshes = [m for m, _ in pp]
    fit_camera(cam, meshes, W * ss, H * ss, margin)
    if not cam.ortho:
        # 透视：把模型包围盒移到画面中心（保持朝向）
        pts = np.vstack([m.V for m in meshes])
        for _ in range(2):
            sx, sy, z = cam.project(pts, W * ss, H * ss)
            f = (H * ss / 2) / math.tan(math.radians(cam.fov) / 2)
            zm = float(np.median(z))
            dx = (sx.min() + sx.max()) / 2 - W * ss / 2
            dy = (sy.min() + sy.max()) / 2 - H * ss / 2
            off = cam.R[0] * (dx * zm / f) + cam.R[1] * (-dy * zm / f)
            cam.eye = cam.eye + off
            cam.target = cam.target + off
        fit_camera(cam, meshes, W * ss, H * ss, margin)
    if cam.ortho:
        pts = np.vstack([m.V for m in meshes])
        s = (H * ss) / cam.ortho_h
        sx, sy, _ = cam.project(pts, W * ss, H * ss)
        cam.shift[0] += ((sx.min() + sx.max()) / 2 - W * ss / 2) / s
        cam.shift[1] += (center_y * H * ss - (sy.min() + sy.max()) / 2) / s
    R = render(pp, cam, W, H, ss=ss, fit=None)
    img = R.image_full().convert("RGBA")
    d = ImageDraw.Draw(img, "RGBA")
    return R, img, d


def title_block(d, W, title, sub, ss, foot=""):
    f1 = FONT.get(40 * ss, bold=True)
    f2 = FONT.get(19 * ss)
    d.text((52 * ss, 38 * ss), title, font=f1, fill=INK_D)
    d.text((54 * ss, 96 * ss), sub, font=f2, fill=(112, 113, 118))
    d.line([(52 * ss, 132 * ss), (52 * ss + 150 * ss, 132 * ss)], fill=INK_D,
           width=3 * ss)
    if foot:
        f3 = FONT.get(16 * ss)
        d.text((52 * ss, 900 * ss), foot, font=f3, fill=(140, 140, 145))


def text_box(d, x, y, text, size, ss, fill=(255, 255, 255, 242), color=INK_D, bold=False,
             pad=5):
    f = FONT.get(size * ss, bold=bold)
    b = d.textbbox((0, 0), text, font=f)
    tw, th = b[2] - b[0], b[3] - b[1]
    d.rectangle([x - tw / 2 - pad * ss, y - th / 2 - pad * ss,
                 x + tw / 2 + pad * ss, y + th / 2 + pad * ss], fill=fill)
    d.text((x - tw / 2, y - th / 2 - b[1]), text, font=f, fill=color)


def finish(img, clean, R, name):
    a = np.array(img.convert("RGB")).astype(int)
    b = np.array(clean.convert("RGB")).astype(int)
    diff = (np.abs(a - b).sum(2) > 6)
    model = R.idbuf >= 0
    ov = (diff & model).sum() / max(model.sum(), 1)
    # 边框溢出检查（暗像素）
    edge = np.concatenate([a[:3].reshape(-1, 3), a[-3:].reshape(-1, 3),
                           a[:, :3].reshape(-1, 3), a[:, -3:].reshape(-1, 3)])
    dark = (edge.mean(1) < 180).sum()
    print(f"  [{name}] model={int(model.sum())}px  ann_over_model={ov*100:.1f}%  border_dark={dark}")
    out = img.convert("RGB")
    if R.ss > 1:
        out = out.resize((R.out_w, R.out_h), Image.LANCZOS)
    return out


def dim_h(d, cam, xs, y_px, labels, W, H, ss, y_world=70.0, z_world=0.0,
          ext_top=None, size=17):
    pts = [proj(cam, (x, y_world, z_world), W, H, ss)[0] for x in xs]
    sxs = [p[0] for p in pts]
    yy = y_px * ss
    for sx in sxs:
        top = (ext_top if ext_top is not None else y_px - 20) * ss
        d.line([(sx, top), (sx, yy + 7 * ss)], fill=INK, width=ss)
    d.line([(min(sxs), yy), (max(sxs), yy)], fill=INK, width=ss)
    for sx in sxs:
        d.line([(sx - 5 * ss, yy - 5 * ss), (sx + 5 * ss, yy + 5 * ss)], fill=INK,
               width=ss)
    for i, lab in enumerate(labels):
        if not lab:
            continue
        mx = (sxs[i] + sxs[i + 1]) / 2
        text_box(d, mx, yy - 12 * ss, lab, size, ss)


def dim_v(d, p0, p1, label, off, ss, size=17, side=1):
    """p0/p1 已经投影到屏幕（超采样坐标）。off 为垂直于线的偏移（像素，超采样）。"""
    x0, y0 = p0
    x1, y1 = p1
    d.line([(x0, y0), (x0 + off, y0)], fill=INK, width=ss)
    d.line([(x1, y1), (x1 + off, y1)], fill=INK, width=ss)
    xa, xb = x0 + off, x1 + off
    d.line([(xa, y0), (xb, y1)], fill=INK, width=ss)
    for (px, py) in ((xa, y0), (xb, y1)):
        d.line([(px - 5 * ss, py + 5 * ss), (px + 5 * ss, py - 5 * ss)], fill=INK, width=ss)
    text_box(d, xa + 14 * ss * side, (y0 + y1) / 2, label, size, ss)


def cg_marker(d, R, parts, W, H, ss, y0, y1):
    _, tot, cg = mass_table(parts)
    (x, _), _ = proj(R.cam, (cg[0], 70, 0), W, H, ss)
    y1 = min(y1, R.H / ss - 6)
    d.line([(x, y0 * ss), (x, y1 * ss)], fill=(188, 62, 44, 205), width=2 * ss)
    for yy in range(int(y0 * ss), int(y1 * ss), 11 * ss):
        d.line([(x - 5 * ss, yy), (x + 5 * ss, yy)], fill=(188, 62, 44, 120), width=ss)
    text_box(d, x + 70 * ss, y0 * ss + 12 * ss, f"CG  x={cg[0]:.0f}", 16, ss,
             fill=(255, 246, 243, 240), color=(150, 44, 30), bold=True)
    return cg


def h_table(d, x, y, rows, ss, title="高度预算", size=17):
    f1 = FONT.get(size * ss, bold=True)
    f2 = FONT.get(size * ss)
    d.text((x * ss, y * ss), title, font=f1, fill=INK_D)
    yy = y + 30
    for k, v in rows:
        d.text((x * ss, yy * ss), k, font=f2, fill=(96, 97, 102))
        b = d.textbbox((0, 0), v, font=f2)
        d.text(((x + 150) * ss - (b[2] - b[0]), yy * ss), v, font=f2, fill=INK_D)
        yy += 26
    d.line([(x * ss, (yy + 2) * ss), ((x + 150) * ss, (yy + 2) * ss)],
           fill=(200, 200, 204), width=ss)


# ---------------------------------------------------------------------------
# 六个视角
# ---------------------------------------------------------------------------


def view_hero(parts, W=1500, H=960):
    cam = Camera(eye=(-215, 265, 150), target=(52, 70, 2), fov=30)
    R, img, d = compose(parts, cam, W, H, ss=2, margin=0.64)
    clean = img.copy()
    occ = []
    auto_label(d, R, W, H, 2, (POD_CX, 62.0, 2.0), "A · OLED 前舱",
               "0.96\" 128×64 · 屏朝内", occ, prefer="left", size=20)
    auto_label(d, R, W, H, 2, (39.5, 75.0, 6.0), "B · ESP32-S3",
               "DevKitC-1 63×25.5", occ, prefer="right", size=20)
    auto_label(d, R, W, H, 2, (136.0, 81.0, 3.0), "C · 5V 电池",
               "46×18×14 · 30g 配重", occ, prefer="right", size=20)
    auto_label(d, R, W, H, 2, (78.0, 72.6, 5.0), "D · 龙骨 + 扎带",
               "2.6mm 打印件，免打孔", occ, prefer="right", size=18)
    rows, tot, _ = mass_table(parts)
    rig = tot - rows.get("glass", (0,))[0]
    title_block(d, W, "镜腿三段式结构布局",
                f"Verta 调试架 v1 · 右镜腿 · 单位 mm · 附加 {rig:.0f}g / 全重 {tot:.0f}g", 2,
                "A 屏在前 · B 主控居中 · C 电池在耳后配重 · D 龙骨用 4 条扎带固定")
    return finish(img, clean, R, "hero")


def view_side(parts, W=1600, H=900):
    cam = Camera(eye=(60, 420, 0), target=(60, 68, 0), up=(0, 0, 1), ortho=True)
    R, img, d = compose(parts, cam, W, H, ss=2, margin=0.78, center_y=0.46)
    clean = img.copy()
    b = bbox_px(R, 2)
    ys = 0.46 * H
    dim_h(d, R.cam, [POD_X0, POD_X1, 8, 71, 112, 158], b[3] + 54,
          ["28", "32", "63", "41", "46"], W, H, 2, ext_top=b[3] + 6)
    dim_h(d, R.cam, [POD_X0, 158], b[3] + 108, ["210"], W, H, 2, ext_top=b[3] + 6)
    # 屏面到合光膜（光路折叠后）的参考
    cg_marker(d, R, parts, W, H, 2, b[1] - 26, b[3] + 4)
    # 耳顶支点
    (ex, ez), _ = proj(cam, (126, 70, -2.6), W, H, 2)
    d.ellipse([ex - 5 * 2, ez - 5 * 2, ex + 5 * 2, ez + 5 * 2], fill=(40, 40, 45))
    text_box(d, ex + 6 * 2, ez + 30, "耳顶支点 x=126", 15, 2)
    # 前后方向
    f = FONT.get(19 * 2, bold=True)
    d.text((b[0] * 2 + 10, (b[1] - 44) * 2), "后", font=f, fill=(120, 120, 126))
    d.text((b[2] * 2 - 30, (b[1] - 44) * 2), "前", font=f, fill=(120, 120, 126))
    rows, tot, cg = mass_table(parts)
    rig = tot - rows.get("glass", (0,))[0]
    h_table(d, 1180, 62, [("前舱 OLED", "29.0"), ("主控", "25.5"), ("电池", "18.0"),
                          ("含耳钩总高", "42.0"), ("附加质量", f"{rig:.0f} g")], 2)
    title_block(d, W, "侧视 / 长度分配", "电池 46 · 空 41 · 主控 63 · 空 32 · 屏 28 = 210mm（图左→右）",
                2, "所有部件贴着镜腿外表面，用同一根龙骨串起来")
    return finish(img, clean, R, "side")


def view_top(parts, W=1600, H=760):
    cam = Camera(eye=(60, 68, 420), target=(60, 68, 0), up=(0, 1, 0), ortho=True)
    R, img, d = compose(parts, cam, W, H, ss=2, margin=0.80, center_y=0.52)
    clean = img.copy()
    b = bbox_px(R, 2)
    for (x, y0, y1, lab, off) in [(POD_CX, 62.5, 75.5, "13", -46),
                                  (39.5, 70.0, 76.4, "6.4", 34),
                                  (135, 69.0, 83.0, "14", 44)]:
        a, _ = proj(cam, (x, y0, 0), W, H, 2)
        c, _ = proj(cam, (x, y1, 0), W, H, 2)
        dim_v(d, a, c, lab, off * 2, 2, size=16)
    (hx, hy), _ = proj(cam, (20, 52, 0), W, H, 2)
    text_box(d, hx, hy + 26, "头部一侧", 16, 2)
    text_box(d, hx, hy + 66, "屏幕朝内", 15, 2, color=(150, 70, 40))
    title_block(d, W, "俯视 / 偏置", "全部挂在镜腿外侧；只有屏朝内，电池最厚 14mm", 2,
                "扎带只箍镜腿，不压镜片；线束走镜腿下缘")
    return finish(img, clean, R, "top")


def view_exploded(parts, W=1600, H=1000):
    cam = Camera(eye=(-225, 340, 190), target=(48, 95, 8), fov=28)
    R, img, d = compose(parts, cam, W, H, ss=2, margin=0.54, explode=1.0)
    clean = img.copy()
    occ = []
    auto_label(d, R, W, H, 2, (POD_CX, 84, 2), "① OLED 前舱", "屏 + 盖板 + 壳", occ, prefer="left")
    auto_label(d, R, W, H, 2, (39.5, 108, 8), "② ESP32-S3", "板 + 笼轨", occ, prefer="left")
    auto_label(d, R, W, H, 2, (135, 122, 0), "③ 5V 电池", "30g · 耳后配重", occ, prefer="right")
    auto_label(d, R, W, H, 2, (70, 72.6, 2), "④ 龙骨 + 线束", "贴腿打印件 · 下缘走线", occ, prefer="right", size=18)
    title_block(d, W, "爆炸 / 装配顺序", "① 前舱 → ② 主控 → ③ 电池 → ④ 龙骨 / 走线", 2,
                "先装功能件，最后收线；前舱和电池各留 8mm 应力环")
    return finish(img, clean, R, "exploded")


def view_optical(parts, W=1500, H=1000):
    cam = Camera(eye=(-105, -250, 100), target=(4, 48, 2), fov=32)
    R, img, d = compose(parts, cam, W, H, ss=2, margin=0.70, hide=(),
                        hide_names=("镜片(参考)",))
    clean = img.copy()
    ss = 2
    S = np.array([POD_CX, 61.8, 1.6])
    for dz in (-4.2, 0.0, 4.2):
        s = S + np.array([0, 0, dz]); c = COMB + np.array([0, 0, dz]); e = EYE + np.array([0, 0, dz])
        a, _ = proj(cam, s, W, H, ss); bb, _ = proj(cam, c, W, H, ss); c2, _ = proj(cam, e, W, H, ss)
        d.line([a, bb], fill=(224, 134, 34, 215), width=3 * ss)
        d.line([bb, c2], fill=(238, 176, 58, 225), width=3 * ss)
    occ = []
    auto_label(d, R, W, H, ss, (POD_CX, 62.0, 1.6), "屏（朝内）", "0.96\" OLED", occ, prefer="left", size=18)
    auto_label(d, R, W, H, ss, (6, 40, 0), "合光膜", "角度：屏-膜-眼角平分线", occ, prefer="right", size=18)
    auto_label(d, R, W, H, ss, (24, 34, 0), "眼位", "", occ, prefer="right", size=17)
    title_block(d, W, "光路 / 屏为什么在最前", "屏必须落在合光膜前侧，45° 反射才会朝眼睛走", ss,
                "改动屏的 x 位置时，合光膜角度要跟着调；调试时先对眼位再锁前舱")
    return finish(img, clean, R, "optical")


# ---------------------------------------------------------------------------
# 导出
# ---------------------------------------------------------------------------


def export_all(parts):
    obj_parts = []
    for p in parts:
        obj_parts.append((p["name"], p["mesh"], p["color"]))
    path = os.path.join(OUT, "temple_rig.obj")
    export_obj(obj_parts, path, os.path.join(OUT, "temple_rig.mtl"))
    print("  ->", os.path.relpath(path, HERE))

    # viewer 数据
    data = []
    for p in parts:
        m = p["mesh"]
        data.append(dict(
            name=p["name"], group=p["group"], tag=p["tag"],
            color=[round(float(c), 4) for c in p["color"]],
            alpha=p["alpha"], explode=[round(float(c), 2) for c in p["explode"]],
            v=[round(float(x), 2) for x in m.V.reshape(-1)],
            f=[int(x) for x in m.F.reshape(-1)],
        ))
    jpath = os.path.join(OUT, "scene.json")
    with open(jpath, "w") as fh:
        json.dump(data, fh, separators=(",", ":"))
    print("  ->", os.path.relpath(jpath, HERE), f"({os.path.getsize(jpath)/1e6:.1f} MB)")
    return data


def print_bom(parts):
    rows, tot, cg = mass_table(parts)
    names = dict(pod="前舱(OLED)", spine="龙骨", cage="主控笼", mcu="ESP32-S3", batt="电池",
                 cable="线束/开关", tie="扎带", glass="镜腿+铰链")
    print("\n质量预算")
    for g, (m, _) in sorted(rows.items(), key=lambda kv: -kv[1][0]):
        print(f"  {names.get(g, g):<12} {m:5.1f} g")
    print(f"  {'合计':<12} {tot:5.1f} g")
    print(f"  重心  x={cg[0]:.1f}  y={cg[1]:.1f}  z={cg[2]:.1f} mm")
    print(f"  耳顶(126)前倾力矩 ≈ {tot*(126-cg[0]):.0f} g·mm  →  鼻托约 {tot*(126-cg[0])/100:.0f} g")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    t = time.time()
    parts = build_scene()
    print(f"parts: {len(parts)}")
    print_bom(parts)
    export_all(parts)
    views = [("hero", view_hero), ("side", view_side), ("top", view_top),
             ("exploded", view_exploded), ("optical", view_optical)]
    for name, fn in views:
        if args.only and name not in args.only.split(","):
            continue
        if args.quick and name not in ("hero", "side"):
            continue
        print(f"[{name}]")
        img = fn(parts)
        img.save(os.path.join(REN, f"{name}.png"))
        print("  ->", os.path.relpath(os.path.join(REN, f"{name}.png"), HERE))
    print(f"done in {time.time()-t:.1f}s")


if __name__ == "__main__":
    main()
