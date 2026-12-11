"""把短管模块画到整副眼镜上：3/4 视角 + 正视 + 俯视"""
import math, os, sys
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from riglib import (Camera, Renderer, box, cyl, prism, rounded_rect, rot_z, sweep_rect,
                    tube, Mesh, FONT)

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out", "renders")
os.makedirs(OUT, exist_ok=True)

GLASS = (0.10, 0.11, 0.13)
METAL = (0.52, 0.54, 0.58)
CARD = (0.80, 0.68, 0.50)
LENS_C = (0.70, 0.84, 0.90)
TEAL = (0.45, 0.85, 0.78)
PCB = (0.07, 0.10, 0.10)
SCREEN = (0.02, 0.03, 0.05)
RAY = (0.95, 0.55, 0.12)


def build():
    P = []

    def add(name, mesh, color, alpha=1.0, group=""):
        mesh.color = np.array(color, float); mesh.alpha = alpha
        P.append(dict(name=name, mesh=mesh, color=np.array(color), alpha=alpha, group=group))

    # ---- 眼镜 ----
    for s in (1, -1):
        lens = prism(rounded_rect(52, 40, 8, seg=6), 1.4, axis="x", c=(-0.7, s * 36, 0))
        add(f"镜片{s}", lens, LENS_C, alpha=0.22, group="lens")
    add("镜桥", box(3.2, 22, 7, c=(0, 0, 9)), GLASS, group="frame")
    for s in (1, -1):
        add(f"铰链{s}", box(6, 5, 10, c=(0, s * 62, 1)), METAL, group="frame")
        path = np.array([[0, s * 62, 1], [40, s * 66.5, 1], [100, s * 68, 0.5], [140, s * 67.5, -2]], float)
        add(f"镜腿{s}", sweep_rect(path, [5.0, 4.6, 4.0, 3.4], [2.2, 2.0, 1.8, 1.6]),
            GLASS, group="frame")
    # 眼位
    add("眼位", cyl(4.5, 1.0, axis="x", seg=24, c=(20, 34, 0)), (0.9, 0.45, 0.35), group="eye")

    # ---- 模块 ----
    x0, x1, y0, y1, z0, z1 = -20, 60, 70, 102, -16, 16
    add("管顶", box(x1 - x0, y1 - y0, 2, c=((x0 + x1) / 2, (y0 + y1) / 2, z1 - 1)), CARD, 0.34, "mod")
    add("管底", box(x1 - x0, y1 - y0, 2, c=((x0 + x1) / 2, (y0 + y1) / 2, z0 + 1)), CARD, 0.34, "mod")
    add("管外", box(x1 - x0, 2, z1 - z0, c=((x0 + x1) / 2, y1 - 1, 0)), CARD, 0.34, "mod")
    # 内壁开 8×8 出光窗（x=-8±4, z=±4）
    add("内壁前", box(-8 - x0, 2, z1 - z0, c=((x0 - 8) / 2, y0 + 1, 0)), CARD, 0.34, "mod")
    add("内壁后", box(x1 - (-8), 2, z1 - z0, c=((x1 - 8) / 2, y0 + 1, 0)), CARD, 0.34, "mod")
    add("内壁上", box(8, 2, (z1 - z0) / 2 - 4, c=(-8, y0 + 1, (z1 + 4) / 2)), CARD, 0.34, "mod")
    add("内壁下", box(8, 2, (z1 - z0) / 2 - 4, c=(-8, y0 + 1, (z0 - 4) / 2)), CARD, 0.34, "mod")
    # 屏 / 镜 / 折镜 / 合光板
    add("屏", box(1.6, 28.7, 27.8, c=(59.2, 86, 0)), SCREEN, group="opt")
    add("镜", cyl(15, 1.2, axis="x", seg=40, c=(11.2, 86, 0)), LENS_C, 0.5, "opt")
    m = box(24, 24, 1.0).xform(rot_z(math.radians(45)), (-8, 86, 0))
    add("折镜", m, (0.75, 0.82, 0.86), 0.55, "opt")
    c = box(30, 22, 0.8).xform(rot_z(math.radians(45)), (-8, 34, 0))
    add("合光板", c, TEAL, 0.40, "opt")
    add("臂", box(36, 4.0, 4.0, c=(-8, 52, 0)), CARD, group="mod")
    add("鞍座", box(24, 12, 3, c=(20, 67, 8)), CARD, group="mod")
    return P


def render(parts, cam, W, H, name, hide=(), margin=0.82, ss=2, labels=None):
    pp = [p for p in parts if p["group"] not in hide]
    meshes = [p["mesh"] for p in pp]
    pts = np.vstack([m.V for m in meshes])
    for _ in range(8):
        sx, sy, _ = cam.project(pts, W * ss, H * ss)
        ext = max((sy.max() - sy.min()) / (H * ss), (sx.max() - sx.min()) / (W * ss))
        if abs(ext / margin - 1) < 0.005:
            break
        cam.eye = cam.target + (cam.eye - cam.target) * (ext / margin)
    R = Renderer(cam, W, H, ss=ss)
    op = [(p["mesh"], i) for i, p in enumerate(pp) if p["alpha"] >= 0.999]
    tr = [(p["mesh"], i) for i, p in enumerate(pp) if p["alpha"] < 0.999]
    R.add(op)
    R.outlines([(p["mesh"], i) for i, p in enumerate(pp)])
    R.add(tr, alpha_pass=True)
    img = R.image().convert("RGB")
    img.save(os.path.join(OUT, name + ".png"))
    print(" ", name, img.size)
    return R, img


def main():
    parts = build()
    cam1 = Camera(eye=(-150, 250, 120), target=(8, 34, 0), fov=28)
    render(parts, cam1, 1900, 1200, "glasses-module-hero")
    cam2 = Camera(eye=(-400, 34, 0), target=(30, 34, 0), up=(0, 0, 1), ortho=True)
    render(parts, cam2, 1600, 1000, "glasses-module-front", margin=0.78)
    cam3 = Camera(eye=(30, 34, 400), target=(30, 34, 0), up=(0, 1, 0), ortho=True)
    render(parts, cam3, 1600, 1000, "glasses-module-top", margin=0.80)


if __name__ == "__main__":
    main()
