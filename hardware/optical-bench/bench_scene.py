"""折叠纸板光学台 — 3D 结构 + 出图

坐标（mm）：x 从眼睛指向后板，y 左右，z 向上。
    eye   (0, 0, 78.8)
    film  (25, 0, 78.8)   45° 俯仰
    lens  (25, 0, 58.8)   Ø30 f=50
    oled  (25, 0, 10.0)   屏面朝上
"""

import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "temple-rig"))
from riglib import Camera, Mesh, Renderer, box, cyl, merge, nrm, rot_y, tube

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
os.makedirs(OUT, exist_ok=True)

# ---------------- 尺寸 ----------------
INNER_W = 50.0          # 内宽（y）
WALL = 2.0              # 纸板厚
WALL_Y = INNER_W / 2     # 25
DEPTH = 60.0            # 底板深（x 0..60）
HEIGHT = 95.0
EYE = np.array([0.0, 0.0, 78.8])
FILM = np.array([25.0, 0.0, 78.8])
LENS = np.array([25.0, 0.0, 58.8])
OLED_Z = 10.0

CARD = (0.795, 0.675, 0.495)
CARD_D = (0.70, 0.585, 0.42)
LENS_C = (0.72, 0.85, 0.92)
FILM_C = (0.50, 0.86, 0.80)
PCB = (0.075, 0.10, 0.095)
SHIELD = (0.72, 0.74, 0.77)
SCREEN = (0.02, 0.03, 0.05)
BATT = (0.12, 0.33, 0.72)
RAY = (0.95, 0.55, 0.12)


def ring(r_in, r_out, h, seg=48, c=(0, 0, 0)):
    """平垫圈（圆环）网格。"""
    V, F = [], []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        ca, sa = math.cos(a), math.sin(a)
        V.append([r_out * ca, r_out * sa, -h / 2])
        V.append([r_in * ca, r_in * sa, -h / 2])
        V.append([r_out * ca, r_out * sa, h / 2])
        V.append([r_in * ca, r_in * sa, h / 2])
    for i in range(seg):
        j = (i + 1) % seg
        a, b, c2, d = 4 * i, 4 * j, 4 * j + 2, 4 * i + 2
        F += [(a, b, c2), (a, c2, d)]          # top
        a, b, c2, d = 4 * i + 1, 4 * j + 1, 4 * j + 3, 4 * i + 3
        F += [(a, c2, b), (a, d, c2)]          # bottom
        a, b, c2, d = 4 * i, 4 * j, 4 * j + 1, 4 * i + 1
        F += [(a, c2, b), (a, d, c2)]          # inner
        a, b, c2, d = 4 * i + 2, 4 * j + 2, 4 * j + 3, 4 * i + 3
        F += [(a, b, c2), (a, c2, d)]          # outer
    m = Mesh(np.array(V), np.array(F), smooth=True, name="ring")
    return m.fix_winding().translate(c)


def build_scene():
    P = []

    def add(name, mesh, color, alpha=1.0, group="", ray=False):
        mesh.color = np.array(color, float)
        mesh.alpha = alpha
        P.append(dict(name=name, mesh=mesh, color=np.array(color), alpha=alpha,
                      group=group, ray=ray))

    y0, y1 = -WALL_Y, WALL_Y
    # 底板
    add("底板", box(DEPTH, INNER_W, WALL, c=(DEPTH / 2, 0, -WALL / 2)), CARD, group="box")
    # 眼罩板（前面，带 Ø26 孔）
    hole = 26.0
    ey = HEIGHT / 2
    add("眼罩下", box(WALL, INNER_W, EYE[2] - hole / 2, c=(-WALL / 2, 0, (EYE[2] - hole / 2) / 2)),
        CARD, group="eye")
    add("眼罩上", box(WALL, INNER_W, HEIGHT - EYE[2] - hole / 2,
                      c=(-WALL / 2, 0, (HEIGHT + EYE[2] + hole / 2) / 2)), CARD, group="eye")
    add("眼罩左", box(WALL, (INNER_W - hole) / 2, hole, c=(-WALL / 2, -(hole + INNER_W) / 4, EYE[2])),
        CARD, group="eye")
    add("眼罩右", box(WALL, (INNER_W - hole) / 2, hole, c=(-WALL / 2, (hole + INNER_W) / 4, EYE[2])),
        CARD, group="eye")
    add("眼罩环", ring(hole / 2, hole / 2 + 7, WALL).xform(rot_y(math.pi / 2), (-WALL, 0, EYE[2])),
        CARD_D, group="eye")

    # 后板（带 34×30 观察窗）
    win_w, win_h, win_z = 34.0, 30.0, 70.0
    add("后板下", box(WALL, INNER_W, win_z - win_h / 2, c=(DEPTH + WALL / 2, 0, (win_z - win_h / 2) / 2)),
        CARD, group="box")
    add("后板上", box(WALL, INNER_W, HEIGHT - win_z - win_h / 2,
                      c=(DEPTH + WALL / 2, 0, (HEIGHT + win_z + win_h / 2) / 2)), CARD, group="box")
    add("后板左", box(WALL, (INNER_W - win_w) / 2, win_h,
                      c=(DEPTH + WALL / 2, -(win_w + INNER_W) / 4, win_z)), CARD, group="box")
    add("后板右", box(WALL, (INNER_W - win_w) / 2, win_h,
                      c=(DEPTH + WALL / 2, (win_w + INNER_W) / 4, win_z)), CARD, group="box")

    # 侧墙
    for s in (-1, 1):
        add(f"侧墙{s}", box(DEPTH, WALL, HEIGHT, c=(DEPTH / 2, s * (WALL_Y + WALL / 2), HEIGHT / 2)),
            CARD, group="side")
    # 顶撑
    add("顶撑", box(10, INNER_W, WALL, c=(DEPTH - 5, 0, HEIGHT - WALL / 2)), CARD, group="box")

    # 屏搁板 z=8（开 30×30 口）
    sh_z, sh_x0, sh_x1 = 8.0, 7.0, 43.0
    ow = 30.0
    add("屏板前", box((LENS[0] - ow / 2 - sh_x0), INNER_W, WALL,
                      c=((sh_x0 + LENS[0] - ow / 2) / 2, 0, sh_z - WALL / 2)), CARD, group="shelf")
    add("屏板后", box(sh_x1 - (LENS[0] + ow / 2), INNER_W, WALL,
                      c=((sh_x1 + LENS[0] + ow / 2) / 2, 0, sh_z - WALL / 2)), CARD, group="shelf")
    for s in (-1, 1):
        add(f"屏板侧{s}", box(ow, 3.0, WALL,
                              c=(LENS[0], s * 16.5, sh_z - WALL / 2)), CARD, group="shelf")

    # 镜搁板 z=58.8（开 32×32 口 + 圆环）
    lz, lx0, lx1, lo = 58.8, 7.0, 43.0, 32.0
    add("镜板前", box(LENS[0] - lo / 2 - lx0, INNER_W, WALL,
                      c=((lx0 + LENS[0] - lo / 2) / 2, 0, lz - WALL / 2)), CARD, group="shelf")
    add("镜板后", box(lx1 - (LENS[0] + lo / 2), INNER_W, WALL,
                      c=((lx1 + LENS[0] + lo / 2) / 2, 0, lz - WALL / 2)), CARD, group="shelf")
    for s in (-1, 1):
        add(f"镜板侧{s}", box(lo, 2.0, WALL,
                              c=(LENS[0], s * 17.0, lz - WALL / 2)), CARD, group="shelf")
    add("镜板环", ring(15.5, 19.5, WALL, c=(LENS[0], 0, lz - WALL / 2)), CARD_D, group="shelf")

    # 菲涅尔镜 Ø30
    lens = cyl(15.0, 1.2, axis="z", seg=48, c=(LENS[0], 0, lz + 0.6))
    add("菲涅尔镜", lens, LENS_C, alpha=0.28, group="optic")
    add("镜圈", ring(14.8, 16.2, 1.4, c=(LENS[0], 0, lz + 0.7)), (0.55, 0.60, 0.64), group="optic")

    # 45° 亚克力合光板 + 膜（板插在侧墙 45° 槽里）
    R = rot_y(math.radians(45))
    plate = box(50.0, 36.0, 2.0).xform(R, FILM)
    add("亚克力合光板", plate, (0.72, 0.86, 0.94), alpha=0.30, group="optic")
    n = np.array([math.sin(math.radians(45)), 0, math.cos(math.radians(45))])
    film = box(32.0, 24.0, 0.15).xform(R, FILM - n * 1.1)
    add("合光膜", film, FILM_C, alpha=0.24, group="optic")

    # OLED 模块（屏朝上）
    oled_c = (LENS[0], 0, sh_z)
    add("OLED板", box(28.7, 27.8, 1.6, c=(LENS[0], 0, sh_z + 0.8)), PCB, group="elec")
    add("OLED屏", box(21.74, 10.86, 0.4, c=(LENS[0], 0, sh_z + 1.8)), SCREEN, group="elec")
    for i, yy in enumerate((-9, -3, 3, 9)):
        add(f"OLED针{i}", box(1.0, 1.0, 4.0, c=(LENS[0] - 14.0, yy, sh_z + 0.8)), (0.75, 0.68, 0.35),
            group="elec")

    # 主控 + 电池（台面后方）
    bx, by = 98.0, -12.0
    add("ESP32板", box(53.34, 25.4, 1.6, c=(bx, by, 0.8)), (0.06, 0.13, 0.10), group="elec")
    add("屏蔽罩", box(20, 15, 2.2, c=(bx - 8, by, 2.6)), SHIELD, group="elec")
    for i, dy in enumerate((-7.5, 7.5)):
        add(f"USB{i}", box(6, 8.5, 2.6, c=(bx - 27.5, by + dy, 1.6)), SHIELD, group="elec")
    add("排针", box(53.34, 2.5, 2.5, c=(bx, by + 12.5, 2.8)), (0.1, 0.1, 0.1), group="elec")
    add("排针2", box(53.34, 2.5, 2.5, c=(bx, by - 12.5, 2.8)), (0.1, 0.1, 0.1), group="elec")

    bat = cyl(10, 65, axis="x", seg=40, c=(102, 20, 10.5))
    add("5V电池", bat, BATT, group="elec")
    add("电池头", cyl(10.2, 2, axis="x", seg=40, c=(69.5, 20, 10.5)), (0.85, 0.86, 0.88), group="elec")

    # 线束：OLED 四根从底板孔穿出，绕到主控
    for i, yy in enumerate((-9, -3, 3, 9)):
        pts = [(LENS[0] - 14 + 1, yy, sh_z - 1),
               (LENS[0] - 12, yy, 4.0),
               (LENS[0] - 6, yy, -6.0),
               (bx - 20, by + yy * 0.6, 1.0),
               (bx - 18, by + yy * 0.6, 3.0)]
        add(f"线{i}", tube(pts, 0.9, seg=6), (0.75, 0.15, 0.15) if i % 2 else (0.12, 0.12, 0.12),
            group="elec")

    # 电池线
    cable = [(69.5, 20, 10.5), (78, 26, 6), (bx - 30, by + 10, 2), (bx - 28, by + 9, 1.5)]
    add("电池线", tube(cable, 1.6, seg=7), (0.08, 0.08, 0.09), group="elec")

    # 光路（示意）
    ray_pts = []
    for yy in (-5, 0, 5):
        ray_pts.append([(LENS[0], yy, OLED_Z), (LENS[0], yy, FILM[2]), (0, 0, EYE[2])])
    for k, pts in enumerate(ray_pts):
        add(f"光线{k}", tube(pts, 0.7, seg=5), RAY, group="ray", ray=True)

    # 眼位
    add("眼位", ring(5, 8, 1.0, c=(0, 0, EYE[2])), (0.2, 0.2, 0.22), group="ray", ray=True)
    return P


# ---------------- 渲染 ----------------

def scene_parts(parts, hide_groups=(), hide_names=()):
    out = []
    for p in parts:
        if p["group"] in hide_groups or p["name"] in hide_names:
            continue
        out.append((p["mesh"], p))
    return out


def fit(cam, meshes, W, H, margin=0.82):
    pts = np.vstack([m.V for m in meshes])
    for _ in range(8):
        sx, sy, _ = cam.project(pts, W, H)
        ext = max((sy.max() - sy.min()) / H, (sx.max() - sx.min()) / W)
        if abs(ext / margin - 1) < 0.004:
            break
        cam.eye = cam.target + (cam.eye - cam.target) * (ext / margin)
    return cam


def render(parts, hide_groups=(), name="view", W=2000, H=1300, margin=0.80, cam=None):
    pp = scene_parts(parts, hide_groups)
    meshes = [m for m, _ in pp]
    fit(cam, meshes, W * 2, H * 2, margin)
    R = Renderer(cam, W, H, ss=2)
    opaque = [(m, i) for i, (m, p) in enumerate(pp) if m.alpha >= 0.999]
    trans = [(m, i) for i, (m, p) in enumerate(pp) if m.alpha < 0.999]
    R.add(opaque)
    R.outlines([(m, i) for i, (m, p) in enumerate(pp)])
    R.add(trans, alpha_pass=True)
    path = os.path.join(OUT, name + ".png")
    R.image().save(path)
    print("  ->", path)
    return path


def main():
    parts = build_scene()
    print("parts", len(parts))
    cam = Camera(eye=(-145, 175, 128), target=(28, 0, 42), fov=30, ortho=False)
    render(parts, hide_groups=("side", "eye", "ray"), name="bench-hero", cam=cam)
    # 近侧墙按需隐藏的“剖面”视角
    cam2 = Camera(eye=(30, 330, 48), target=(30, 0, 48), up=(0, 0, 1), ortho=True)
    render(parts, hide_groups=("side", "elec"), name="bench-section", W=2000, H=1200,
           margin=0.75, cam=cam2)
    # 爆炸/开盖视角
    cam3 = Camera(eye=(-120, -240, 160), target=(30, 0, 45), fov=30)
    render(parts, hide_groups=("side",), name="bench-left", cam=cam3)


if __name__ == "__main__":
    main()