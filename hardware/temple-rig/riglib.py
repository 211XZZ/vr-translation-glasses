"""riglib — 极简软件 3D 渲染器 + 参数化几何，只依赖 numpy / Pillow。

用途：给眼镜腿调试架做「结构布局图」。没有 OpenGL、没有 trimesh，
所有图都由这里的光栅化器直接画出来，方便在任意机器上复现。

坐标约定（右手系，单位 mm）：
    +X 指向脑后（镜腿从铰链 0 到耳后 ~160）
    +Y 指向右侧（右镜腿外侧，即远离头部）
    +Z 向上
"""

from __future__ import annotations

import math
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

# ----------------------------------------------------------------------------
# 基础数学
# ----------------------------------------------------------------------------


def nrm(v, axis=-1):
    v = np.asarray(v, dtype=float)
    n = np.linalg.norm(v, axis=axis, keepdims=True)
    return v / np.maximum(n, 1e-12)


def rot_x(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]], float)


def rot_y(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]], float)


def rot_z(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]], float)


def mk_transform(R=None, t=(0, 0, 0), s=1.0):
    T = np.eye(4)
    if R is not None:
        T[:3, :3] = np.asarray(R, float) * s
    else:
        T[:3, :3] *= s
    T[:3, 3] = t
    return T


# ----------------------------------------------------------------------------
# Mesh
# ----------------------------------------------------------------------------


class Mesh:
    """三角网格。颜色是 sRGB 0-1，alpha<1 走半透明通道。"""

    def __init__(self, V, F, color=(0.8, 0.8, 0.8), smooth=False, alpha=1.0, name=""):
        self.V = np.asarray(V, dtype=float).reshape(-1, 3)
        self.F = np.asarray(F, dtype=int).reshape(-1, 3)
        self.color = np.asarray(color, dtype=float)
        self.smooth = smooth
        self.alpha = float(alpha)
        self.name = name

    # -- 基本操作 ---------------------------------------------------------
    def copy(self):
        m = Mesh(self.V.copy(), self.F.copy(), self.color, self.smooth, self.alpha, self.name)
        return m

    def xform(self, R=None, t=(0, 0, 0), s=1.0):
        T = mk_transform(R, t, s)
        V = self.V @ T[:3, :3].T + T[:3, 3]
        return Mesh(V, self.F.copy(), self.color, self.smooth, self.alpha, self.name)

    def translate(self, t):
        return self.xform(None, t)

    def scaled(self, s):
        return self.xform(None, (0, 0, 0), s)

    def bounds(self):
        if len(self.V) == 0:
            return np.zeros(3), np.zeros(3)
        return self.V.min(0), self.V.max(0)

    def center(self):
        lo, hi = self.bounds()
        return (lo + hi) / 2

    def volume(self):
        v0, v1, v2 = (self.V[self.F[:, i]] for i in range(3))
        return float(np.sum(np.einsum("ij,ij->i", v0, np.cross(v1, v2))) / 6.0)

    def fix_winding(self):
        """闭合实体：体积为负说明整体朝内，翻转所有面。"""
        if self.volume() < 0:
            self.F = self.F[:, [0, 2, 1]]
        return self

    # -- 法线 -------------------------------------------------------------
    def face_normals(self):
        v0, v1, v2 = (self.V[self.F[:, i]] for i in range(3))
        n = np.cross(v1 - v0, v2 - v0)
        ln = np.linalg.norm(n, axis=1, keepdims=True)
        return n / np.maximum(ln, 1e-12)

    def corner_normals(self):
        """返回 (F,3,3)：每个三角形的三个角法线。"""
        fn = self.face_normals()
        if not self.smooth:
            return np.repeat(fn[:, None, :], 3, axis=1)
        # 面积加权平均到顶点，再取回每个角
        vn = np.zeros_like(self.V)
        v0, v1, v2 = (self.V[self.F[:, i]] for i in range(3))
        area = np.linalg.norm(np.cross(v1 - v0, v2 - v0), axis=1, keepdims=True) * 0.5
        for k in range(3):
            np.add.at(vn, self.F[:, k], fn * area)
        vn = nrm(vn)
        return vn[self.F]


def merge(meshes):
    """合并网格（保留每个 mesh 的材质由调用方另行处理；这里只用于导出）。"""
    Vs, Fs, off = [], [], 0
    for m in meshes:
        Vs.append(m.V)
        Fs.append(m.F + off)
        off += len(m.V)
    if not Vs:
        return Mesh(np.zeros((0, 3)), np.zeros((0, 3), int))
    return Mesh(np.vstack(Vs), np.vstack(Fs))


# ----------------------------------------------------------------------------
# 图元
# ----------------------------------------------------------------------------


def _quad(a, b, c, d):
    return [(a, b, c), (a, c, d)]


def box(sx, sy, sz, c=(0, 0, 0), name=""):
    x, y, z = sx / 2, sy / 2, sz / 2
    V = np.array(
        [
            [-x, -y, -z], [x, -y, -z], [x, y, -z], [-x, y, -z],
            [-x, -y, z], [x, -y, z], [x, y, z], [-x, y, z],
        ],
        float,
    )
    F = []
    F += [(0, 3, 2), (0, 2, 1)]          # -z
    F += [(4, 5, 6), (4, 6, 7)]          # +z
    F += [(0, 1, 5), (0, 5, 4)]          # -y
    F += [(2, 3, 7), (2, 7, 6)]          # +y
    F += [(1, 2, 6), (1, 6, 5)]          # +x
    F += [(3, 0, 4), (3, 4, 7)]          # -x
    m = Mesh(V + np.asarray(c, float), np.array(F), name=name)
    return m.fix_winding()


def rbox(sx, sy, sz, e=0.30, nu=44, nv=22, c=(0, 0, 0), name=""):
    """超椭球：e≈0.25 是圆角方块，e≈1 是椭球。用于电池软包。"""

    def sp(t, m):
        return np.sign(np.cos(t)) * np.abs(np.cos(t)) ** m

    def sp2(t, m):
        return np.sign(np.sin(t)) * np.abs(np.sin(t)) ** m

    u = np.linspace(-math.pi, math.pi, nu, endpoint=False)
    v = np.linspace(-math.pi / 2, math.pi / 2, nv)
    U, Vv = np.meshgrid(u, v, indexing="xy")  # (nv, nu)
    cv, sv = sp(Vv, e), sp2(Vv, e)
    cu, su = sp(U, e), sp2(U, e)
    X = (sx / 2) * cv * cu
    Y = (sy / 2) * cv * su
    Z = (sz / 2) * sv
    P = np.stack([X, Y, Z], -1).reshape(-1, 3)
    F = []
    idx = lambda i, j: i * nu + (j % nu)
    for i in range(nv - 1):
        for j in range(nu):
            a, b = idx(i, j), idx(i, j + 1)
            c2, d = idx(i + 1, j + 1), idx(i + 1, j)
            F += [(a, b, c2), (a, c2, d)]
    m = Mesh(P, np.array(F), smooth=True, name=name)
    m = m.fix_winding()
    return m.translate(c)


def cyl(r, h, axis="z", seg=32, c=(0, 0, 0), caps=True, name=""):
    V, F = [], []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        V.append([r * math.cos(a), r * math.sin(a), -h / 2])
        V.append([r * math.cos(a), r * math.sin(a), h / 2])
    for i in range(seg):
        a0, b0 = 2 * i, 2 * i + 1
        a1, b1 = 2 * ((i + 1) % seg), 2 * ((i + 1) % seg) + 1
        F += [(a0, a1, b1), (a0, b1, b0)]
    if caps:
        cbot = len(V); V.append([0, 0, -h / 2])
        ctop = len(V); V.append([0, 0, h / 2])
        for i in range(seg):
            j = (i + 1) % seg
            F.append((cbot, 2 * j, 2 * i))
            F.append((ctop, 2 * i + 1, 2 * j + 1))
    m = Mesh(np.array(V, float), np.array(F), smooth=True, name=name).fix_winding()
    if axis == "x":
        m = m.xform(rot_y(math.pi / 2))
    elif axis == "y":
        m = m.xform(rot_x(math.pi / 2))
    return m.translate(c)


def prism(poly, depth, axis="y", c=(0, 0, 0), name=""):
    """2D 多边形沿 axis 拉伸。poly 为 (n,2)，按逆时针给。"""
    poly = np.asarray(poly, float)
    n = len(poly)
    V = np.zeros((2 * n, 3))
    if axis == "y":
        V[:n, 0] = poly[:, 0]; V[:n, 2] = poly[:, 1]; V[:n, 1] = -depth / 2
        V[n:, 0] = poly[:, 0]; V[n:, 2] = poly[:, 1]; V[n:, 1] = depth / 2
    elif axis == "z":
        V[:n, 0] = poly[:, 0]; V[:n, 1] = poly[:, 1]; V[:n, 2] = -depth / 2
        V[n:, 0] = poly[:, 0]; V[n:, 1] = poly[:, 1]; V[n:, 2] = depth / 2
    else:
        V[:n, 1] = poly[:, 0]; V[:n, 2] = poly[:, 1]; V[:n, 0] = -depth / 2
        V[n:, 1] = poly[:, 0]; V[n:, 2] = poly[:, 1]; V[n:, 0] = depth / 2
    F = []
    for i in range(n):
        j = (i + 1) % n
        F += [(i, j, n + j), (i, n + j, n + i)]
    # 端盖（扇形）
    for off, flip in ((0, True), (n, False)):
        cidx = len(V)
        V = np.vstack([V, V[off:off + n].mean(0)])
        for i in range(n):
            j = (i + 1) % n
            F.append((cidx, off + j, off + i) if flip else (cidx, off + i, off + j))
    m = Mesh(V, np.array(F), smooth=False, name=name).fix_winding()
    return m.translate(c)


def rounded_rect(w, h, r, seg=8, cx=0, cy=0):
    pts = []
    for (sx, sy, a0) in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)):
        ccx, ccy = cx + sx * (w / 2 - r), cy + sy * (h / 2 - r)
        for i in range(seg + 1):
            a = math.radians(a0 + 90 * i / seg)
            pts.append([ccx + r * math.cos(a), ccy + r * math.sin(a)])
    return np.array(pts)


def sweep_rect(path, half_h, half_w, y_center=None, name="", caps=True):
    """沿 XZ 平面折线扫掠矩形截面。

    path: (n,3) 中心线；half_h: (n,) 截面在平面内法线方向半高；
    half_w: (n,) 或 float，Y 方向半厚；y_center: (n,) Y 中心。
    四条棱保持锐利（每个侧面独立顶点、独立法线）。
    """
    P = np.asarray(path, float)
    n = len(P)
    hh = np.broadcast_to(np.asarray(half_h, float), (n,))
    hw = np.broadcast_to(np.asarray(half_w, float), (n,))
    yc = np.broadcast_to(np.asarray(y_center if y_center is not None else P[:, 1], float), (n,))

    tang = np.zeros_like(P)
    tang[1:-1] = P[2:] - P[:-2]
    tang[0] = P[1] - P[0]
    tang[-1] = P[-1] - P[-2]
    tang[:, 1] = 0
    tang = nrm(tang)
    perp = np.stack([-tang[:, 2], np.zeros(n), tang[:, 0]], 1)
    Y = np.array([0.0, 1.0, 0.0])

    def corner(i, sp, sy):
        p = P[i] + perp[i] * hh[i] * sp
        p[1] = yc[i] + hw[i] * sy
        return p

    V, F, N = [], [], []
    # 四个侧面：角点 (sp,sy) 从 A 到 B
    sides = [((1, 1), (1, -1)), ((1, -1), (-1, -1)), ((-1, -1), (-1, 1)), ((-1, 1), (1, 1))]
    for (spA, syA), (spB, syB) in sides:
        if spA == spB:
            fn = Y * syA
        else:
            fn = perp * spA
        base = len(V)
        for i in range(n):
            V.append(corner(i, spA, syA))
            V.append(corner(i, spB, syB))
            nv = fn[i] if fn.ndim == 2 else fn
            N.append(nv)
            N.append(nv)
        for i in range(n - 1):
            a, b = base + 2 * i, base + 2 * i + 1
            c, d = base + 2 * (i + 1) + 1, base + 2 * (i + 1)
            F += [(a, b, c), (a, c, d)]
    if caps:
        for idx, sgn in ((0, -1), (n - 1, 1)):
            base = len(V)
            for sp, sy in ((1, 1), (1, -1), (-1, -1), (-1, 1)):
                V.append(corner(idx, sp, sy))
                N.append(tang[idx] * sgn)
            F += [(base, base + 1, base + 2), (base, base + 2, base + 3)]
    V = np.array(V)
    m = Mesh(V, np.array(F), smooth=True, name=name)
    m.fix_winding()
    m.corner_override = np.array(N)[m.F]
    return m


def tube(points, r, seg=10, closed=False, name=""):
    """沿 3D 折线的圆管（线束用）。"""
    P = np.asarray(points, float)
    n = len(P)
    T = np.zeros_like(P)
    T[1:-1] = P[2:] - P[:-2]
    T[0] = P[1] - P[0]
    T[-1] = P[-1] - P[-2]
    T = nrm(T)
    # 平行传输
    up = np.array([0, 0, 1.0])
    if abs(T[0] @ up) > 0.9:
        up = np.array([1.0, 0, 0])
    N0 = nrm(np.cross(T[0], up))
    Ns = [N0]
    for i in range(1, n):
        v = Ns[-1] - T[i] * (Ns[-1] @ T[i])
        Ns.append(nrm(v))
    V = []
    for i in range(n):
        B = np.cross(T[i], Ns[i])
        for j in range(seg):
            a = 2 * math.pi * j / seg
            V.append(P[i] + (Ns[i] * math.cos(a) + B * math.sin(a)) * r)
    F = []
    for i in range(n - 1):
        for j in range(seg):
            a = i * seg + j
            b = i * seg + (j + 1) % seg
            c = (i + 1) * seg + (j + 1) % seg
            d = (i + 1) * seg + j
            F += [(a, d, c), (a, c, b)]
    # 端盖
    c0 = len(V); V.append(P[0])
    c1 = len(V); V.append(P[-1])
    for j in range(seg):
        F.append((c0, (j + 1) % seg, j))
        F.append((c1, (n - 1) * seg + j, (n - 1) * seg + (j + 1) % seg))
    m = Mesh(np.array(V), np.array(F), smooth=True, name=name)
    return m.fix_winding()


# ----------------------------------------------------------------------------
# 相机
# ----------------------------------------------------------------------------


class Camera:
    def __init__(self, eye, target, up=(0, 0, 1), fov=30.0, ortho=False, ortho_h=200.0):
        self.eye = np.asarray(eye, float)
        self.target = np.asarray(target, float)
        f = nrm(self.target - self.eye)
        r = nrm(np.cross(f, np.asarray(up, float)))
        u = np.cross(r, f)
        self.R = np.stack([r, u, -f])  # rows: right, up, backward
        self.fov = fov
        self.ortho = ortho
        self.ortho_h = ortho_h
        self.shift = np.zeros(2)   # 正交视图的平移（世界 mm）

    def project(self, P, W, H):
        P = np.asarray(P, float)
        v = (P - self.eye) @ self.R.T  # x right, y up, z backward
        depth = -v[..., 2]
        if self.ortho:
            s = H / self.ortho_h
            sx = W / 2 + (v[..., 0] - self.shift[0]) * s
            sy = H / 2 - (v[..., 1] - self.shift[1]) * s
        else:
            f = (H / 2) / math.tan(math.radians(self.fov) / 2)
            z = np.maximum(depth, 1e-6)
            sx = W / 2 + v[..., 0] / z * f
            sy = H / 2 - v[..., 1] / z * f
        return sx, sy, depth

    def basis(self):
        return self.R[0], self.R[1], -self.R[2]


# ----------------------------------------------------------------------------
# 渲染器
# ----------------------------------------------------------------------------


def _to255(c):
    return np.clip(c * 255.0, 0, 255).astype(np.uint8)


class Renderer:
    def __init__(self, cam: Camera, W, H, ss=2, bg_top=(0.985, 0.98, 0.968),
                 bg_bot=(0.90, 0.892, 0.872), name=""):
        self.cam = cam
        self.W, self.H = W * ss, H * ss
        self.out_w, self.out_h = W, H
        self.ss = ss
        self.bg_top = np.array(bg_top)
        self.bg_bot = np.array(bg_bot)
        yy = np.linspace(0, 1, self.H)[:, None, None]
        self.color = np.ones((self.H, self.W, 3)) * (self.bg_top * (1 - yy) + self.bg_bot * yy)
        # 背景柔光
        xx = np.linspace(-1, 1, self.W)[None, :]
        yy2 = np.linspace(-1, 1, self.H)[:, None]
        glow = np.exp(-((xx * 0.75) ** 2 + (yy2 * 0.9 + 0.15) ** 2) * 2.2)
        self.color += glow[..., None] * 0.05
        self.depth = np.full((self.H, self.W), np.inf)
        self.idbuf = np.full((self.H, self.W), -1, dtype=np.int32)
        self.name = name

    # -- 着色 -------------------------------------------------------------
    def _shade(self, m: Mesh, part_idx):
        V = m.V
        corners = V[m.F]  # (F,3,3)
        N = getattr(m, "corner_override", None)
        if N is None:
            N = m.corner_normals()
        # 视线方向（每个角）
        if self.cam.ortho:
            vdir = np.broadcast_to(-self.cam.R[2], corners.shape)
        else:
            vdir = nrm(self.cam.eye[None, None, :] - corners)
        key = nrm(np.array([-0.45, 0.72, 0.92]))
        fill = nrm(np.array([0.85, -0.35, 0.25]))
        back = nrm(np.array([0.1, -0.9, 0.35]))
        ndl = np.clip((N * key).sum(-1), 0, 1)
        ndl2 = np.clip((N * fill).sum(-1), 0, 1)
        ndl3 = np.clip((N * back).sum(-1), 0, 1)
        nv = np.clip((N * vdir).sum(-1), 0, 1)
        hemi = 0.5 + 0.5 * N[..., 2]
        base = m.color
        amb = 0.34 + 0.13 * hemi + 0.10 * ndl3
        diff = 0.50 * ndl + 0.16 * ndl2
        spec = 0.20 * np.clip((N * nrm(key + vdir)).sum(-1), 0, 1) ** 42
        rim = 0.10 * (1 - nv) ** 3
        col = base[None, None, :] * (amb[..., None] + diff[..., None])
        col = col + spec[..., None] * np.array([1.0, 0.98, 0.94]) + rim[..., None] * base[None, None, :]
        return np.clip(col, 0, 1)

    # -- 三角形 -----------------------------------------------------------
    def _raster(self, sx, sy, z, c):
        W, H = self.W, self.H
        x0, y0, x1, y1 = sx[0], sy[0], sx[1], sy[1]
        x2, y2 = sx[2], sy[2]
        area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
        if abs(area) < 1e-7:
            return
        minx = max(int(math.floor(min(x0, x1, x2))), 0)
        maxx = min(int(math.ceil(max(x0, x1, x2))) + 1, W)
        miny = max(int(math.floor(min(y0, y1, y2))), 0)
        maxy = min(int(math.ceil(max(y0, y1, y2))) + 1, H)
        if minx >= maxx or miny >= maxy:
            return
        xs = np.arange(minx, maxx, dtype=np.float32) + 0.5
        ys = np.arange(miny, maxy, dtype=np.float32) + 0.5
        X, Y = np.meshgrid(xs, ys)
        w0 = ((y1 - y2) * (X - x2) + (x2 - x1) * (Y - y2)) / area
        w1 = ((y2 - y0) * (X - x2) + (x0 - x2) * (Y - y2)) / area
        w2 = 1.0 - w0 - w1
        eps = -1e-5
        mask = (w0 >= eps) & (w1 >= eps) & (w2 >= eps)
        if not mask.any():
            return
        if self.cam.ortho:
            zz = w0 * z[0] + w1 * z[1] + w2 * z[2]
        else:
            iz = w0 / max(z[0], 1e-6) + w1 / max(z[1], 1e-6) + w2 / max(z[2], 1e-6)
            zz = 1.0 / np.maximum(iz, 1e-9)
        sub = self.depth[miny:maxy, minx:maxx]
        hit = mask & (zz < sub)
        if not hit.any():
            return
        csub = self.color[miny:maxy, minx:maxx]
        col = (w0[..., None] * c[0] + w1[..., None] * c[1] + w2[..., None] * c[2])
        if self._alpha:
            a = self._alpha
            csub[hit] = csub[hit] * (1 - a) + col[hit] * a
        else:
            sub[hit] = zz[hit]
            csub[hit] = col[hit]
            self.idbuf[miny:maxy, minx:maxx][hit] = self._cur_id

    def add(self, parts, alpha_pass=False):
        """parts: list of (Mesh, id)。"""
        for m, pid in parts:
            if len(m.F) == 0:
                continue
            if alpha_pass != (m.alpha < 0.999):
                continue
            self._cur_id = pid
            self._alpha = m.alpha if m.alpha < 0.999 else None
            sx, sy, z = self.cam.project(m.V, self.W, self.H)
            if np.any(z <= 1e-4):
                continue
            colors = self._shade(m, pid)
            F = m.F
            for i in range(len(F)):
                self._raster(sx[F[i]], sy[F[i]], z[F[i]], colors[i])

    def _bg_at(self, sx, sy):
        x = np.clip(sx.astype(int), 0, self.W - 1)
        y = np.clip(sy.astype(int), 0, self.H - 1)
        return self.color[y, x]

    # -- 描边 -------------------------------------------------------------
    def outlines(self, parts, color=(0.16, 0.16, 0.17), width=1, crease_deg=62):
        edges = {}
        allF, allV = [], []
        off = 0
        for m, pid in parts:
            if m.alpha < 0.999:
                continue
            fn = m.face_normals()
            fc = m.V[m.F].mean(1)
            for i, f in enumerate(m.F):
                for k in range(3):
                    a, b = int(f[k]) + off, int(f[(k + 1) % 3]) + off
                    key = (a, b) if a < b else (b, a)
                    edges.setdefault(key, []).append((i + len(allF), fn[i], fc[i]))
            allF.append(len(m.F))
            allV.append(m.V)
            off += len(m.V)
        V = np.vstack(allV) if allV else np.zeros((0, 3))
        sx, sy, z = self.cam.project(V, self.W, self.H)
        mask = np.zeros((self.H, self.W), np.float32)
        view = self.cam.eye if not self.cam.ortho else None
        camdir = -self.cam.R[2]
        for (a, b), faces in edges.items():
            if len(faces) == 1:
                draw = True
            else:
                (_, n1, c1), (_, n2, c2) = faces[0], faces[1]
                v1 = nrm(c1 - view) if view is not None else camdir
                v2 = nrm(c2 - view) if view is not None else camdir
                s1 = n1 @ v1
                s2 = n2 @ v2
                draw = (s1 > 0) != (s2 > 0)
                if not draw:
                    ang = math.degrees(math.acos(float(np.clip(n1 @ n2, -1, 1))))
                    draw = ang > crease_deg
            if not draw:
                continue
            x0, y0, x1, y1 = sx[a], sy[a], sx[b], sy[b]
            zz0, zz1 = z[a], z[b]
            if not np.isfinite(x0) or not np.isfinite(x1):
                continue
            L = math.hypot(x1 - x0, y1 - y0)
            if L < 1.0 or L > 12000:
                continue
            n = max(int(L), 2)
            t = np.linspace(0, 1, n)
            xs = (x0 + (x1 - x0) * t).astype(int)
            ys = (y0 + (y1 - y0) * t).astype(int)
            zs = zz0 + (zz1 - zz0) * t
            ok = (xs >= 0) & (xs < self.W) & (ys >= 0) & (ys < self.H)
            xs, ys, zs = xs[ok], ys[ok], zs[ok]
            ok2 = zs < self.depth[ys, xs] * 1.002 + 0.3
            xs, ys = xs[ok2], ys[ok2]
            for dx in range(-width // 2, width // 2 + 1):
                for dy in range(-width // 2, width // 2 + 1):
                    xx = np.clip(xs + dx, 0, self.W - 1)
                    yy = np.clip(ys + dy, 0, self.H - 1)
                    mask[yy, xx] = 1.0
        a = (mask * 0.85)[..., None]
        self.color = self.color * (1 - a) + np.array(color) * a
        self.outline_mask = mask

    # -- 输出 -------------------------------------------------------------
    def image_full(self):
        """超采样原图（标注在此坐标系上绘制，最后再缩小）。"""
        return Image.fromarray(_to255(self.color))

    def image(self):
        img = self.image_full()
        if self.ss > 1:
            img = img.resize((self.out_w, self.out_h), Image.LANCZOS)
        return img

    def id_small(self):
        """降采样后的 part id，用于自动检查构图。"""
        if self.ss == 1:
            return self.idbuf
        ids = self.idbuf[:: self.ss, :: self.ss]
        return ids


# ----------------------------------------------------------------------------
# 2D 标注
# ----------------------------------------------------------------------------


class FONT:
    PATH = "/System/Library/Fonts/Hiragino Sans GB.ttc"
    BOLD = "/System/Library/Fonts/STHeiti Medium.ttc"
    _cache = {}

    @classmethod
    def get(cls, size, bold=False):
        key = (size, bold)
        if key not in cls._cache:
            cls._cache[key] = ImageFont.truetype(cls.BOLD if bold else cls.PATH, size)
        return cls._cache[key]


def _col(c):
    c = np.asarray(c, float)
    if c.max() <= 1.0 + 1e-9:
        c = c * 255.0
    return tuple(int(round(float(x))) for x in c)


def label(draw, xy, title, sub="", anchor=None, size=26, color=(0.12, 0.12, 0.13),
          bg=(252, 252, 250, 238), pad=12, align="left", accent=None, ss=1):
    color = _col(color)
    """在 2x 画布上画一个带引线的标签。xy 是标签框的左上角（未缩放）。"""
    x, y = xy
    f1 = FONT.get(int(size * ss), bold=True)
    f2 = FONT.get(int(size * 0.78 * ss))
    t1 = title
    bbox = draw.textbbox((0, 0), t1, font=f1)
    w = bbox[2] - bbox[0]
    h = bbox[3] - bbox[1]
    w2 = 0
    if sub:
        b2 = draw.textbbox((0, 0), sub, font=f2)
        w2 = b2[2] - b2[0]
        h2 = b2[3] - b2[1]
    else:
        h2 = 0
    bw = max(w, w2) + pad * 2
    bh = h + (h2 + 6 if sub else 0) + pad * 1.4
    box = [x, y, x + bw, y + bh]
    draw.rounded_rectangle(box, radius=10 * ss, fill=_col(bg), outline=(205, 204, 198, 255), width=max(1, ss))
    if accent:
        draw.rounded_rectangle([x, y, x + 8 * ss, y + bh], radius=4 * ss, fill=_col(accent))
    draw.text((x + pad, y + pad * 0.6 - bbox[1]), t1, font=f1, fill=color)
    if sub:
        draw.text((x + pad, y + pad * 0.6 - bbox[1] + h + 4 * ss), sub, font=f2,
                  fill=(97, 97, 102))
    if anchor is not None:
        ax, ay = anchor
        # 从标签最近边引线
        px = min(max(ax, box[0]), box[2])
        py = min(max(ay, box[1]), box[3])
        if box[0] <= ax <= box[2]:
            py = box[3] if ay > box[3] else box[1]
        elif box[1] <= ay <= box[3]:
            px = box[2] if ax > box[2] else box[0]
        draw.line([(px, py), (ax, ay)], fill=(72, 72, 78, 255), width=max(1, ss))
        draw.ellipse([ax - 3 * ss, ay - 3 * ss, ax + 3 * ss, ay + 3 * ss], fill=(38, 38, 43))
    return box


def dashed_line(draw, p0, p1, dash=10, gap=6, fill=(0.3, 0.3, 0.32), width=1, ss=1):
    fill = _col(fill)
    x0, y0 = p0
    x1, y1 = p1
    L = math.hypot(x1 - x0, y1 - y0)
    if L < 1:
        return
    n = int(L // (dash + gap)) + 1
    for i in range(n):
        t0 = i * (dash + gap) / L
        t1 = min((i * (dash + gap) + dash) / L, 1)
        draw.line([(x0 + (x1 - x0) * t0, y0 + (y1 - y0) * t0),
                   (x0 + (x1 - x0) * t1, y0 + (y1 - y0) * t1)], fill=fill, width=width * ss)


def dim_line(draw, p0, p1, text, offset=0, ss=2, color=(0.25, 0.25, 0.27), size=20,
             tick=8, side=1, gap=6):
    """尺寸标注：p0/p1 为世界→屏幕后的两点，offset 为法向偏移像素。"""
    color = _col(color)
    x0, y0 = p0
    x1, y1 = p1
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy)
    if L < 1:
        return
    nx, ny = -dy / L, dx / L
    x0o, y0o = x0 + nx * offset, y0 + ny * offset
    x1o, y1o = x1 + nx * offset, y1 + ny * offset
    draw.line([(x0, y0), (x0o + nx * tick * 0.5, y0o + ny * tick * 0.5)], fill=color, width=ss)
    draw.line([(x1, y1), (x1o + nx * tick * 0.5, y1o + ny * tick * 0.5)], fill=color, width=ss)
    draw.line([(x0o, y0o), (x1o, y1o)], fill=color, width=ss)
    for (px, py) in ((x0o, y0o), (x1o, y1o)):
        draw.line([(px - nx * tick, py - ny * tick), (px + nx * tick, py + ny * tick)],
                  fill=color, width=ss)
    f = FONT.get(size * ss)
    b = draw.textbbox((0, 0), text, font=f)
    tw, th = b[2] - b[0], b[3] - b[1]
    mx, my = (x0o + x1o) / 2, (y0o + y1o) / 2
    draw.rectangle([mx - tw / 2 - 5 * ss, my - th / 2 - 5 * ss, mx + tw / 2 + 5 * ss,
                    my + th / 2 + 5 * ss], fill=(255, 255, 255, 245))
    draw.text((mx - tw / 2, my - th / 2 - b[1]), text, font=f, fill=color)


def screen_texture(w=512, h=256, lines=("Where is the", "station?", "车站在哪里？")):
    img = Image.new("RGB", (w, h), (6, 9, 13))
    d = ImageDraw.Draw(img)
    f = ImageFont.truetype(FONT.PATH, 34)
    y = 14
    for i, line in enumerate(lines):
        col = (235, 242, 255) if i < 2 else (150, 190, 230)
        d.text((10, y), line, font=f, fill=col)
        y += 40
    return img


# ----------------------------------------------------------------------------
# 导出
# ----------------------------------------------------------------------------


def export_obj(parts, path, mtl_path=None):
    """parts: list of (name, Mesh, color)。"""
    mtl = []
    lines = ["# Verta temple rig — generated by hardware/temple-rig/build.py", "mtllib " +
             (os.path.basename(mtl_path) if mtl_path else
              path.rsplit("/", 1)[-1].replace(".obj", ".mtl"))]
    off = 0
    for i, (name, m, color) in enumerate(parts):
        lines.append(f"o {name}")
        lines.append(f"usemtl m{i}")
        for v in m.V:
            lines.append(f"v {v[0]:.3f} {v[1]:.3f} {v[2]:.3f}")
        for f in m.F:
            lines.append(f"f {f[0]+1+off} {f[1]+1+off} {f[2]+1+off}")
        off += len(m.V)
        c = np.asarray(color)
        alpha = float(getattr(m, "alpha", 1.0))
        mtl.append(f"newmtl m{i}\nKd {c[0]:.3f} {c[1]:.3f} {c[2]:.3f}\nKa 0.1 0.1 0.1\nKs 0.1 0.1 0.1\nNs 20\nd {alpha:.2f}\nillum 2")
    with open(path, "w") as fh:
        fh.write("\n".join(lines) + "\n")
    if mtl_path:
        with open(mtl_path, "w") as fh:
            fh.write("\n".join(mtl) + "\n")
