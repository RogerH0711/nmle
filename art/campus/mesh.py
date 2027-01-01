"""把校園的東西堆成三角形：方塊、柱體、牆面、樹葉。座標同 plan.py，z 往上（公尺）。"""
import math
from contextlib import contextmanager

import numpy as np
from PIL import Image, ImageDraw, ImageFont

MATTE, GLASS, LEAF, TILE, BRICK, TEX, METAL, WARM, WATER, CLOTH, PAINT = range(11)
SANS = 'C:/Windows/Fonts/NotoSansTC-VF.ttf'
SERIF = 'C:/Windows/Fonts/NotoSerifTC-VF.ttf'


class Mesh:
    def __init__(self):
        self.b, self.bc, self.bt, self.bi = [], [], [], []  # 方塊：範圍、側面顏色、頂面顏色、(材質, 物件, 變換)
        self.q, self.qc, self.qi, self.quv = [], [], [], []  # 四邊形
        self.leaf = []  # 樹葉：(三角形, 法線, 顏色)
        self.mats = [np.eye(4)]
        self.tr = 0
        self.obj = 1
        self.tex = []

    def new(self):
        self.obj += 1
        return self.obj

    @contextmanager
    def at(self, x, y, z=0.0, a=0.0, s=1.0):
        """之後畫的東西都移到 (x, y, z)、逆時針轉 a 度、放大 s 倍"""
        c, n = math.cos(math.radians(a)) * s, math.sin(math.radians(a)) * s
        m = np.array([[c, -n, 0, x], [n, c, 0, y], [0, 0, s, z], [0, 0, 0, 1.0]])
        old = self.tr
        self.mats.append(self.mats[old] @ m)
        self.tr = len(self.mats) - 1
        try:
            yield
        finally:
            self.tr = old

    def box(self, x0, y0, z0, x1, y1, z1, c, top=None, mat=MATTE):
        self.b.append((min(x0, x1), min(y0, y1), min(z0, z1), max(x0, x1), max(y0, y1), max(z0, z1)))
        self.bc.append(c)
        self.bt.append(top or c)
        self.bi.append((mat, self.obj, self.tr))

    def quad(self, a, b, c, d, col, mat=MATTE, uv=((0, 0), (1, 0), (1, 1), (0, 1)), tex=-1):
        self.q.append((a, b, c, d))
        self.qc.append(col)
        self.qi.append((mat, self.obj, self.tr, tex))
        self.quv.append(uv)

    def prism(self, pts, z0, z1, c, top=None, mat=MATTE, cap=True):
        """平面多邊形（逆時針）往上拉"""
        n = len(pts)
        for i in range(n):
            (x0, y0), (x1, y1) = pts[i], pts[(i + 1) % n]
            self.quad((x0, y0, z0), (x1, y1, z0), (x1, y1, z1), (x0, y0, z1), c, mat)
        if cap:
            cx, cy = sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n
            for i in range(n):
                (x0, y0), (x1, y1) = pts[i], pts[(i + 1) % n]
                self.quad((cx, cy, z1), (x0, y0, z1), (x1, y1, z1), (x1, y1, z1), top or c, mat)

    def cyl(self, x, y, z0, z1, r0, r1=None, c=(1, 1, 1), top=None, n=16, mat=MATTE):
        r1 = r0 if r1 is None else r1
        a = [2 * math.pi * i / n for i in range(n + 1)]
        for i in range(n):
            p = [(x + r * math.cos(t), y + r * math.sin(t), z) for r, t, z in ((r0, a[i], z0), (r0, a[i + 1], z0), (r1, a[i + 1], z1), (r1, a[i], z1))]
            self.quad(*p, c, mat)
            if r1 > 0.02:
                self.quad((x, y, z1), p[3], p[2], p[2], top or c, mat)

    def dome(self, x, y, z, r, h, c, n=24, m=8, mat=MATTE, ribs=None):
        for j in range(m):
            t0, t1 = math.pi / 2 * j / m, math.pi / 2 * (j + 1) / m
            for i in range(n):
                a0, a1 = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
                f = lambda t, a: (x + r * math.cos(t) * math.cos(a), y + r * math.cos(t) * math.sin(a), z + h * math.sin(t))  # noqa: E731
                col = ribs if ribs and i % 3 == 0 else c
                self.quad(f(t0, a0), f(t0, a1), f(t1, a1), f(t1, a0), col, mat)

    def texture(self, rgb):
        self.tex.append(np.asarray(rgb, np.float32) / 255)
        return len(self.tex) - 1

    def letters(self, text, px, fg, bg, serif=False, weight=800, pad=.18, gap=.06, vertical=False):
        """招牌的字。回傳（貼圖編號, 寬高比）"""
        f = ImageFont.truetype(SERIF if serif else SANS, px)
        f.set_variation_by_axes([weight])
        w = [f.getlength(ch) for ch in text]
        g = px * gap
        if vertical:
            size = (round(px * (1 + 2 * pad)), round(sum(px for _ in text) + g * (len(text) - 1) + 2 * pad * px))
        else:
            size = (round(sum(w) + g * (len(text) - 1) + 2 * pad * px), round(px * (1 + 2 * pad)))
        im = Image.new('RGB', size, tuple(round(v * 255) for v in bg))
        d = ImageDraw.Draw(im)
        x, y = pad * px, pad * px
        for ch, cw in zip(text, w):
            l, t, r, b = f.getbbox(ch)
            if vertical:
                d.text((size[0] / 2 - (l + r) / 2, y + px / 2 - (t + b) / 2), ch, font=f, fill=tuple(round(v * 255) for v in fg))
                y += px + g
            else:
                d.text((x, size[1] / 2 - (t + b) / 2), ch, font=f, fill=tuple(round(v * 255) for v in fg))
                x += cw + g
        return self.texture(im), size[0] / size[1]

    # ---------- 輸出 ----------
    def arrays(self):
        tris, nrm, col, mat, oid, uv, tex = [], [], [], [], [], [], []
        M = np.array(self.mats)
        if self.b:
            b, c, t = np.array(self.b), np.array(self.bc, np.float32), np.array(self.bt, np.float32)
            info = np.array(self.bi)
            x0, y0, z0, x1, y1, z1 = b.T
            P = lambda *k: np.stack([np.stack(p, -1) for p in k], 1)  # noqa: E731
            faces = [
                (P((x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)), (0, -1, 0), c),
                (P((x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)), (1, 0, 0), c),
                (P((x1, y1, z0), (x0, y1, z0), (x0, y1, z1), (x1, y1, z1)), (0, 1, 0), c),
                (P((x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1)), (-1, 0, 0), c),
                (P((x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)), (0, 0, 1), t),
            ]
            R = M[info[:, 2]]
            for p, n, cc in faces:
                p = np.einsum('nij,nkj->nki', R[:, :3, :3], p) + R[:, None, :3, 3]
                n = np.einsum('nij,j->ni', R[:, :3, :3], np.array(n, float))
                n /= np.linalg.norm(n, axis=1, keepdims=True)
                for k in ((0, 1, 2), (0, 2, 3)):
                    tris.append(p[:, k]); nrm.append(n); col.append(cc)
                    mat.append(info[:, 0]); oid.append(info[:, 1]); tex.append(np.full(len(p), -1))
                    uv.append(np.tile(np.array([(0, 0), (1, 0), (1, 1), (0, 1)], np.float32)[list(k)], (len(p), 1, 1)))
        if self.q:
            p = np.array(self.q, np.float64)
            info = np.array(self.qi)
            R = M[info[:, 2]]
            p = np.einsum('nij,nkj->nki', R[:, :3, :3], p) + R[:, None, :3, 3]
            uvs = np.array(self.quv, np.float32)
            c = np.array(self.qc, np.float32)
            for k in ((0, 1, 2), (0, 2, 3)):
                t = p[:, k]
                n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
                l = np.linalg.norm(n, axis=1)
                ok = l > 1e-9
                tris.append(t[ok]); nrm.append(n[ok] / l[ok, None]); col.append(c[ok])
                mat.append(info[ok, 0]); oid.append(info[ok, 1]); tex.append(info[ok, 3]); uv.append(uvs[ok][:, list(k)])
        for t, n, c, m in self.leaf:
            tris.append(t); nrm.append(n); col.append(c)
            mat.append(np.full(len(t), m)); oid.append(np.zeros(len(t), int)); tex.append(np.full(len(t), -1))
            uv.append(np.zeros((len(t), 3, 2), np.float32))
        cat = lambda a, d: np.concatenate(a).astype(d)  # noqa: E731
        return (cat(tris, np.float32), cat(nrm, np.float32), cat(col, np.float32), cat(mat, np.int8), cat(oid, np.int32),
                cat(uv, np.float32), cat(tex, np.int16))


class Side:
    """建築的一面牆。kind 是 'S'（朝南，u 往東）或 'E'（朝東，u 往北）；d 是往外的距離"""

    def __init__(self, m, kind, plane):
        self.m, self.kind, self.p = m, kind, plane

    def box(self, u0, u1, z0, z1, d0, d1, c, top=None, mat=MATTE):
        if self.kind == 'S':
            self.m.box(u0, self.p - d1, z0, u1, self.p - d0, z1, c, top, mat)
        else:
            self.m.box(self.p + d0, u0, z0, self.p + d1, u1, z1, c, top, mat)

    def pt(self, u, z, d):
        return (u, self.p - d, z) if self.kind == 'S' else (self.p + d, u, z)

    def quad(self, u0, u1, z0, z1, d, c, mat=MATTE, tex=-1):
        self.m.quad(self.pt(u0, z0, d), self.pt(u1, z0, d), self.pt(u1, z1, d), self.pt(u0, z1, d), c, mat, tex=tex)

    def fan(self, pts, d, c, mat=MATTE):
        """牆面上的多邊形 [(u, z)]，從中心切成三角形"""
        n = len(pts)
        cu, cz = sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n
        lo, hi = min(p[1] for p in pts), max(p[1] for p in pts)
        t = lambda p: (.5, (p[1] - lo) / (hi - lo + 1e-9))  # noqa: E731
        for a, b in zip(pts, pts[1:] + pts[:1]):
            self.m.quad(self.pt(cu, cz, d), self.pt(*a, d), self.pt(*b, d), self.pt(*b, d), c, mat, (t((cu, cz)), t(a), t(b), t(b)))

    def sign(self, text, u, z, h, d, fg, bg, board=.15, **kw):
        """掛在牆上的招牌，u、z 是中心，h 是高"""
        tex, ratio = self.m.letters(text, 96, fg, bg, **kw)
        w = h * ratio
        self.m.new()
        self.box(u - w / 2, u + w / 2, z - h / 2, z + h / 2, d, d + board, bg)
        self.quad(u - w / 2, u + w / 2, z - h / 2, z + h / 2, d + board + .02, (1, 1, 1), TEX, tex)
        return w


GLASS_TINTS = [(.40, .56, .70), (.46, .63, .76), (.52, .69, .81), (.36, .50, .66), (.58, .74, .84)]


def window(s, rng, u0, u1, z0, z1, frame=(.96, .96, .95), mull=1, trans=0, curtain=.25, d=.03, mat=GLASS, tint=None):
    """一扇窗：玻璃、窗框、有時候拉上窗簾"""
    c = tint or GLASS_TINTS[rng.integers(len(GLASS_TINTS))]
    s.quad(u0, u1, z0, z1, d, c, mat)
    if rng.uniform() < curtain:
        w = (u1 - u0) * rng.uniform(.18, .36)
        cc = [(.93, .90, .82), (.86, .90, .90), (.95, .86, .80)][rng.integers(3)]
        k = rng.integers(3)
        if k != 1:
            s.quad(u0, u0 + w, z0, z1, d + .02, cc)
        if k != 0:
            s.quad(u1 - w, u1, z0, z1, d + .02, cc)
    t = .07
    for i in range(1, mull + 1):
        u = u0 + (u1 - u0) * i / (mull + 1)
        s.box(u - t, u + t, z0, z1, d, d + .12, frame)
    for i in range(1, trans + 1):
        z = z0 + (z1 - z0) * i / (trans + 1)
        s.box(u0, u1, z - t, z + t, d, d + .12, frame)


def grid(s, rng, u0, u1, z0, z1, floors, bays, wall, pier=.8, sill=1.0, head=.45, depth=.38, frame=(.96, .96, .95), mull=1, trans=0,
         ledge=None, curtain=.25, mat=MATTE, glass=GLASS, skip=()):
    """一整面規則的窗戶：牆柱和樓板凸出來，窗戶自然凹進去、有影子"""
    m = s.m
    m.new()
    H, W = (z1 - z0) / floors, (u1 - u0) / bays
    for f in range(floors):
        z = z0 + f * H
        s.box(u0, u1, z, z + sill, 0, depth, wall, mat=mat)
        s.box(u0, u1, z + H - head, z + H, 0, depth, wall, mat=mat)
    for b in range(bays + 1):
        u = u0 + b * W
        s.box(max(u0, u - pier / 2), min(u1, u + pier / 2), z0, z1, 0, depth, wall, mat=mat)
    for b in range(bays):
        for f in range(floors):
            if (b, f) in skip:
                continue
            a, z = u0 + b * W + pier / 2, z0 + f * H
            window(s, rng, a, a + W - pier, z + sill, z + H - head, frame, mull, trans, curtain, mat=glass)
            if ledge:
                s.box(a - .12, a + W - pier + .12, z + sill - .12, z + sill + .04, depth, depth + .16, ledge)


def arch(u0, u1, z0, z1, n=10):
    """拱形窗的輪廓：下半是方的，上半是半圓"""
    r = (u1 - u0) / 2
    c = (u0 + u1) / 2
    return [(u0, z0), (u1, z0)] + [(c + r * math.cos(math.pi * i / n), z1 - r + r * math.sin(math.pi * i / n)) for i in range(n + 1)]


def arched(s, rng, u0, u1, z0, z1, frame, d=.03, mat=GLASS, trim=.28, tint=None):
    s.m.new()
    out = arch(u0 - trim, u1 + trim, z0 - trim * .5, z1 + trim)
    s.fan(out, d, frame)
    s.m.new()
    s.fan(arch(u0, u1, z0, z1), d + .03, tint or GLASS_TINTS[rng.integers(len(GLASS_TINTS))], mat)
    c, t = (u0 + u1) / 2, .07
    r = (u1 - u0) / 2
    s.box(c - t, c + t, z0, z1 - .1, d + .03, d + .14, frame)
    for k in range(1, 4):
        z = z0 + (z1 - r - z0) * k / 3
        s.box(u0, u1, z - t, z + t, d + .03, d + .14, frame)
    s.box(u0 - trim - .1, u1 + trim + .1, z0 - trim - .1, z0 - trim * .4, d, d + .35, frame)
    s.box(c - .22, c + .22, z1 - .05, z1 + trim + .25, d, d + .28, frame)  # 拱心石


def parapet(m, x0, y0, x1, y1, z, wall, floor, h=1.1, t=.35, cope=None):
    """平屋頂：女兒牆、壓頂、屋面"""
    m.new()
    m.box(x0, y0, z, x1, y1, z + .05, wall, floor)
    m.new()
    for a in ((x0, y0, x1, y0 + t), (x0, y1 - t, x1, y1), (x0, y0, x0 + t, y1), (x1 - t, y0, x1, y1)):
        m.box(a[0], a[1], z, a[2], a[3], z + h, wall)
    m.new()
    k = .1
    c = cope or (.97, .97, .96)
    for a in ((x0, y0, x1, y0 + t), (x0, y1 - t, x1, y1), (x0, y0, x0 + t, y1), (x1 - t, y0, x1, y1)):
        m.box(a[0] - k, a[1] - k, z + h, a[2] + k, a[3] + k, z + h + .14, c)


def hip(m, x0, y0, x1, y1, z, h, c, over=.9, eave=(.95, .93, .90), ridge=None):
    """四坡屋頂，屋脊沿著長邊"""
    x0, y0, x1, y1 = x0 - over, y0 - over, x1 + over, y1 + over
    m.new()
    m.box(x0, y0, z - .3, x1, y1, z, eave)
    m.new()
    w, d = x1 - x0, y1 - y0
    if w >= d:
        a, b = (x0 + d / 2, (y0 + y1) / 2, z + h), (x1 - d / 2, (y0 + y1) / 2, z + h)
        A, B, C, D = (x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)
        for q in ((A, B, b, a), (C, D, a, b), (B, C, b, b), (D, A, a, a)):
            m.quad(*q, c, TILE)
            m.new()
    else:
        a, b = ((x0 + x1) / 2, y0 + w / 2, z + h), ((x0 + x1) / 2, y1 - w / 2, z + h)
        A, B, C, D = (x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)
        for q in ((A, B, a, a), (B, C, b, a), (C, D, b, b), (D, A, a, b)):
            m.quad(*q, c, TILE)
            m.new()
    r = ridge or tuple(v * .8 for v in c)
    for p, q in ((A, a), (B, a if w < d else b), (C, b), (D, b if w < d else a), (a, b)):
        beam(m, p, q, .22, r)


def beam(m, p, q, r, c, mat=MATTE):
    """兩點之間的方桿"""
    p, q = np.array(p, float), np.array(q, float)
    d = q - p
    n = np.linalg.norm(d)
    if n < 1e-6:
        return
    d /= n
    a = np.cross(d, (0, 0, 1)) if abs(d[2]) < .95 else np.array([1.0, 0, 0])
    a /= np.linalg.norm(a)
    b = np.cross(d, a)
    k = [a * r + b * r, -a * r + b * r, -a * r - b * r, a * r - b * r]
    for i in range(4):
        u, v = k[i], k[(i + 1) % 4]
        m.quad(tuple(p + u), tuple(p + v), tuple(q + v), tuple(q + u), c, mat)


# ---------- 植物 ----------
def tufts(pos, nrm, size, rng, aspect=.62, tilt=.75):
    """一簇簇葉子：每簇是一個朝外的菱形，方向隨機，輪廓才會毛毛的"""
    n = len(pos)
    d = nrm + rng.normal(0, tilt, (n, 3))
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    a = np.cross(d, rng.normal(0, 1, (n, 3)))
    a /= np.linalg.norm(a, axis=1, keepdims=True)
    b = np.cross(d, a)
    s = np.broadcast_to(np.asarray(size, float), (n,))[:, None] * rng.uniform(.75, 1.3, (n, 1))
    tip, tail = pos + a * s, pos - a * s * .8
    l, r = pos + b * s * aspect, pos - b * s * aspect
    return np.concatenate([np.stack([tip, l, tail], 1), np.stack([tip, tail, r], 1)])


def crown(rng, n, size, kind='round'):
    """樹冠的範本：半徑 1、高 1.7 左右，由十來個圓球疊成。回傳三角形、著色用的法線、每片的明暗變化"""
    lobes = []
    if kind == 'round':
        lobes.append((0, 0, 1.12, .56))
        for ring, k, rad, z, r in ((0, 5, .46, .88, .50), (1, 7, .60, .50, .44), (2, 4, .28, 1.28, .38)):
            off = rng.uniform(0, 6.28)
            for i in range(k):
                a = off + 6.283 * i / k + rng.uniform(-.2, .2)
                q = rad * rng.uniform(.88, 1.1)
                lobes.append((q * math.cos(a), q * math.sin(a), z + rng.uniform(-.08, .1), r * rng.uniform(.88, 1.12)))
    else:  # 柏樹：由下往上變尖
        for i in range(8):
            t = i / 7
            lobes.append((rng.uniform(-.05, .05), rng.uniform(-.05, .05), .2 + t * 2.6, .62 * (1 - t) ** .8 + .12))
    L = np.array(lobes)
    w = L[:, 3] ** 2
    k = rng.choice(len(L), n * 3, p=w / w.sum())
    d = rng.normal(0, 1, (n * 3, 3))
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    p = L[k, :3] + d * L[k, 3:4] * rng.uniform(.86, 1.04, (n * 3, 1))
    inside = np.zeros(len(p), bool)
    for j in range(len(L)):
        inside |= (np.linalg.norm(p - L[j, :3], axis=1) < L[j, 3] * .84)
    keep = np.flatnonzero(~inside & (d[:, 2] > -.72))[:n]
    p, d = p[keep], d[keep]
    c = np.array([0, 0, .75 if kind == 'round' else p[:, 2].mean()])
    o = p - c
    if kind != 'round':
        o[:, 2] = .25
    o /= np.linalg.norm(o, axis=1, keepdims=True)
    nn = d * .62 + o * .5 + rng.normal(0, .16, d.shape)
    nn /= np.linalg.norm(nn, axis=1, keepdims=True)
    t = tufts(p, d, size, rng)
    shade = rng.normal(0, 1, len(p))
    # 裡面墊一層實心的球，才不會看穿
    core_t, core_n = [], []
    for x, y, z, r in lobes:
        ct, cn = ball(r * .84)
        core_t.append(ct + (x, y, z)); core_n.append(cn)
    ct, cn = np.concatenate(core_t), np.concatenate(core_n)
    return np.concatenate([t, ct]), np.concatenate([nn, nn, cn]), np.concatenate([shade, shade, np.full(len(ct), -1.6)])


def ball(r, n=8, m=5):
    a = np.linspace(0, 2 * np.pi, n + 1)
    b = np.linspace(-np.pi / 2, np.pi / 2, m + 1)
    P = lambda i, j: np.array([np.cos(b[j]) * np.cos(a[i]), np.cos(b[j]) * np.sin(a[i]), np.sin(b[j])])  # noqa: E731
    t = []
    for i in range(n):
        for j in range(m):
            t += [[P(i, j), P(i + 1, j), P(i + 1, j + 1)], [P(i, j), P(i + 1, j + 1), P(i, j + 1)]]
    t = np.array(t)
    t = t[np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1) > 1e-6]
    n = t.mean(1)
    return t * r, n / np.linalg.norm(n, axis=1, keepdims=True)


GREENS = {  # 受光面的中間色，亮面和暗面在 render.py 由它推出來
    0: [(.44, .63, .24), (.40, .60, .25), (.49, .66, .24)], 1: [(.28, .50, .27), (.25, .46, .28), (.32, .53, .26)],
    2: [(.56, .68, .25), (.61, .69, .27)], 4: [(.22, .44, .30), (.25, .47, .29)],
    5: [(.93, .60, .68), (.95, .68, .74), (.90, .56, .68)],
    6: [(.27, .46, .25), (.24, .43, .27), (.33, .51, .25), (.30, .48, .23), (.25, .45, .23)],  # 外圍的樹林，比校園裡的深
    7: [(.38, .54, .22), (.42, .56, .24), (.36, .53, .25)],
}


def forest(m, trees, seed=3):
    """trees：[(x, y, 半徑, 高, 種類, 近的)]。同一種樹共用幾個範本，轉向、大小、顏色各不相同"""
    rng = np.random.default_rng(seed)
    near = [crown(rng, 950, .17) for _ in range(6)]
    big = [crown(rng, 1700, .125) for _ in range(6)]
    cone = [crown(rng, 620, .15, 'cone') for _ in range(3)]
    for x, y, r, h, kind, close in trees:
        if kind == 3:
            palm(m, x, y, h, r, rng)
            continue
        T, N, S = (cone if kind == 4 else near if r < 3.5 else big)[rng.integers(3 if kind == 4 else 6)]
        a = rng.uniform(0, 6.283)
        c, s = math.cos(a), math.sin(a)
        R = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])
        trunk = h * (.10 if kind == 4 else .27)
        zs = (h - trunk) / (2.95 if kind == 4 else 1.62)
        k = r * (1.0 if kind != 4 else .95)
        t = (T @ R.T) * (k, k, zs) + (x, y, trunk)
        n = N @ R.T
        g = np.array(GREENS[kind][rng.integers(len(GREENS[kind]))]) * (1 + rng.normal(0, .035, 3))
        col = np.clip(g * (1 + .085 * S[:, None]), .02, 1)
        m.leaf.append((t.astype(np.float32), n.astype(np.float32), col.astype(np.float32), LEAF))
        m.new()
        m.cyl(x, y, 0, trunk + h * .22, .055 * r + .1, .04 * r + .05, (.47, .36, .31), n=7)


def palm(m, x, y, h, r, rng):
    """大王椰子：灰白的樹幹、綠色的莖、往外垂的羽狀葉"""
    m.new()
    m.cyl(x, y, 0, h * .30, .30, .36, (.80, .77, .74), n=10)
    m.cyl(x, y, h * .30, h * .70, .36, .24, (.84, .81, .78), n=10)
    m.cyl(x, y, h * .70, h * .84, .25, .15, (.50, .68, .30), n=10)
    T, N, C = [], [], []
    top = h * .84
    n = 15
    for i in range(n):
        a = 6.283 * i / n + rng.uniform(-.14, .14)
        up = rng.uniform(.25, 1.05) if i % 2 else rng.uniform(-.05, .5)
        L = r * rng.uniform(1.25, 1.5)
        d = np.array([math.cos(a), math.sin(a), 0])
        side = np.array([-math.sin(a), math.cos(a), 0])
        seg = 8
        mid = [np.array([x, y, top]) + d * L * (t := j / seg) * (1 - .1 * t) + np.array([0, 0, L * (up * t - (.55 + up * .75) * t * t)]) for j in range(seg + 1)]
        g = np.array((.42, .62, .26)) * rng.uniform(.88, 1.1)
        for j in range(seg):
            w0, w1 = (L * .24 * math.sin(math.pi * min(1, (k / seg) * .92 + .10)) for k in (j, j + 1))
            for sgn in (-1, 1):
                p0, p1 = mid[j], mid[j + 1]
                e0 = p0 + side * sgn * w0 - np.array([0, 0, w0 * .55])
                e1 = p1 + side * sgn * w1 - np.array([0, 0, w1 * .55])
                cut = p0 * .42 + p1 * .58  # 葉子中間留縫，看起來是羽狀
                T += [[p0, e0, cut], [cut, e0 * .35 + e1 * .65, p1]]
                nn = np.array([0, 0, 1.0]) + side * sgn * .55 + d * .3
                N += [nn / np.linalg.norm(nn)] * 2
                C += [g * (1.05 if sgn > 0 else .92)] * 2
    m.leaf.append((np.array(T, np.float32), np.array(N, np.float32), np.array(C, np.float32), LEAF))


def hedge(m, pts, rng, w=1.0, h=.95, c=(.36, .58, .25), density=15, size=.26, flower=None):
    """沿著折線的矮樹籬，也當花叢用（flower：花的顏色）"""
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        L = math.hypot(x1 - x0, y1 - y0)
        if L < .3:
            continue
        ux, uy = (x1 - x0) / L, (y1 - y0) / L
        m.new()
        k = w * .42
        m.prism([(x0 + uy * k, y0 - ux * k), (x1 + uy * k, y1 - ux * k), (x1 - uy * k, y1 + ux * k), (x0 - uy * k, y0 + ux * k)], 0, h * .9,
                tuple(v * .62 for v in c))
        n = int(L * (w + 2 * h) * density)
        t, q = rng.uniform(0, L, n), rng.uniform(-w / 2 - h, w / 2 + h, n)
        top = np.abs(q) < w / 2
        off = np.where(top, q, np.sign(q) * w / 2)
        z = np.where(top, h, h - (np.abs(q) - w / 2))
        off = off + rng.normal(0, .05, n)
        p = np.stack([x0 + ux * t - uy * off, y0 + uy * t + ux * off, np.maximum(z, .08)], 1)
        nn = np.where(top[:, None], np.array([0, 0, 1.0]), np.stack([-uy * np.sign(q), ux * np.sign(q), np.full(n, .25)], 1))
        nn = nn + rng.normal(0, .25, nn.shape)
        nn /= np.linalg.norm(nn, axis=1, keepdims=True)
        col = np.array(c) * (1 + .10 * rng.normal(0, 1, (n, 1)))
        if flower:
            f = np.array(flower)[rng.integers(len(flower), size=n)]
            pick = (rng.uniform(size=n) < .5) & (z > h * .35)
            col = np.where(pick[:, None], f, col)
        T = tufts(p, nn, size, rng, tilt=.6)
        m.leaf.append((T.astype(np.float32), np.concatenate([nn, nn]).astype(np.float32), np.clip(np.concatenate([col, col]), 0, 1).astype(np.float32), LEAF))
