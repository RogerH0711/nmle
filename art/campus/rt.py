"""小型光線追蹤器（numba，CPU）：三角形場景加一片地面，用正交相機從斜上方看。

只負責幾何和光：每個取樣點打到什麼、照不照得到太陽、天空光多少。上色和線條在 render.py。
"""
import math

import numpy as np
from numba import njit, prange

BINS = 16
LEAF = 4


@njit(cache=True)
def build(lo, hi):
    """包圍盒階層（BVH）。回傳節點的盒子、左子節點（葉節點時是第一個三角形）、三角形數（0 是內部節點）、三角形順序"""
    n = len(lo)
    order = np.arange(n).astype(np.int32)
    cen = (lo + hi) * 0.5
    box = np.empty((2 * n + 1, 6), np.float32)
    first = np.zeros(2 * n + 1, np.int32)
    count = np.zeros(2 * n + 1, np.int32)
    stack = [(0, 0, n)]
    used = 1
    tmp = np.empty(n, np.int32)
    while stack:
        node, a, b = stack.pop()
        l0, l1, l2 = np.inf, np.inf, np.inf
        h0, h1, h2 = -np.inf, -np.inf, -np.inf
        c0 = np.array([np.inf, np.inf, np.inf])
        c1 = -c0
        for i in range(a, b):
            t = order[i]
            l0 = min(l0, lo[t, 0]); l1 = min(l1, lo[t, 1]); l2 = min(l2, lo[t, 2])
            h0 = max(h0, hi[t, 0]); h1 = max(h1, hi[t, 1]); h2 = max(h2, hi[t, 2])
            for k in range(3):
                v = cen[t, k]
                if v < c0[k]: c0[k] = v
                if v > c1[k]: c1[k] = v
        box[node, 0] = l0; box[node, 1] = l1; box[node, 2] = l2
        box[node, 3] = h0; box[node, 4] = h1; box[node, 5] = h2
        m = b - a
        split = -1
        if m > LEAF:
            best = np.inf
            bax = 0
            bbin = 0
            for ax in range(3):
                w = c1[ax] - c0[ax]
                if w < 1e-5:
                    continue
                bl = np.full((BINS, 3), np.inf)
                bh = np.full((BINS, 3), -np.inf)
                bc = np.zeros(BINS, np.int64)
                step = 1 if m < 20000 else m // 10000
                for i in range(a, b, step):
                    t = order[i]
                    j = min(BINS - 1, int((cen[t, ax] - c0[ax]) / w * BINS))
                    bc[j] += 1
                    for k in range(3):
                        if lo[t, k] < bl[j, k]: bl[j, k] = lo[t, k]
                        if hi[t, k] > bh[j, k]: bh[j, k] = hi[t, k]
                right = np.zeros(BINS)
                rl = np.full(3, np.inf); rh = np.full(3, -np.inf); rc = 0
                for j in range(BINS - 1, 0, -1):
                    rc += bc[j]
                    for k in range(3):
                        rl[k] = min(rl[k], bl[j, k]); rh[k] = max(rh[k], bh[j, k])
                    d = np.maximum(rh - rl, 0.0)
                    right[j] = rc * (d[0] * d[1] + d[1] * d[2] + d[2] * d[0]) if rc else 0.0
                ll = np.full(3, np.inf); lh = np.full(3, -np.inf); lc = 0
                for j in range(BINS - 1):
                    lc += bc[j]
                    for k in range(3):
                        ll[k] = min(ll[k], bl[j, k]); lh[k] = max(lh[k], bh[j, k])
                    d = np.maximum(lh - ll, 0.0)
                    cost = (lc * (d[0] * d[1] + d[1] * d[2] + d[2] * d[0]) if lc else 0.0) + right[j + 1]
                    if cost < best:
                        best, bax, bbin = cost, ax, j
            if best < np.inf:
                w = c1[bax] - c0[bax]
                i, j = a, 0
                for q in range(a, b):
                    t = order[q]
                    if min(BINS - 1, int((cen[t, bax] - c0[bax]) / w * BINS)) <= bbin:
                        order[i] = t
                        i += 1
                    else:
                        tmp[j] = t
                        j += 1
                for q in range(j):
                    order[i + q] = tmp[q]
                split = i
            if split <= a or split >= b:
                split = (a + b) // 2
        if split < 0:
            first[node] = a
            count[node] = m
        else:
            first[node] = used
            stack.append((used, a, split))
            stack.append((used + 1, split, b))
            used += 2
    return box[:used].copy(), first[:used].copy(), count[:used].copy(), order


@njit(fastmath=True, cache=True, inline='always')
def slab(b, i, ox, oy, oz, ix, iy, iz, tmax):
    t0 = (b[i, 0] - ox) * ix; t1 = (b[i, 3] - ox) * ix
    if t0 > t1: t0, t1 = t1, t0
    t2 = (b[i, 1] - oy) * iy; t3 = (b[i, 4] - oy) * iy
    if t2 > t3: t2, t3 = t3, t2
    t4 = (b[i, 2] - oz) * iz; t5 = (b[i, 5] - oz) * iz
    if t4 > t5: t4, t5 = t5, t4
    near = max(t0, t2, t4, 0.0)
    far = min(t1, t3, t5, tmax)
    return near if near <= far else 1e30


@njit(fastmath=True, cache=True)
def trace(ox, oy, oz, dx, dy, dz, tmax, skip, anyhit, box, first, count, V, stack):
    """最近的三角形（編號、距離）；anyhit 時打到任何一個就回來。打不到回傳 -1"""
    ix = 1.0 / dx if abs(dx) > 1e-9 else 1e9
    iy = 1.0 / dy if abs(dy) > 1e-9 else 1e9
    iz = 1.0 / dz if abs(dz) > 1e-9 else 1e9
    hit, best = -1, tmax
    if slab(box, 0, ox, oy, oz, ix, iy, iz, best) > 1e29:
        return hit, best
    sp, node = 0, 0
    while True:
        c = count[node]
        if c:
            a = first[node]
            for i in range(a, a + c):
                if i == skip:
                    continue
                e1x = V[i, 3]; e1y = V[i, 4]; e1z = V[i, 5]
                e2x = V[i, 6]; e2y = V[i, 7]; e2z = V[i, 8]
                px = dy * e2z - dz * e2y; py = dz * e2x - dx * e2z; pz = dx * e2y - dy * e2x
                det = e1x * px + e1y * py + e1z * pz
                if abs(det) < 1e-12:
                    continue
                inv = 1.0 / det
                tx = ox - V[i, 0]; ty = oy - V[i, 1]; tz = oz - V[i, 2]
                u = (tx * px + ty * py + tz * pz) * inv
                if u < 0.0 or u > 1.0:
                    continue
                qx = ty * e1z - tz * e1y; qy = tz * e1x - tx * e1z; qz = tx * e1y - ty * e1x
                v = (dx * qx + dy * qy + dz * qz) * inv
                if v < 0.0 or u + v > 1.0:
                    continue
                t = (e2x * qx + e2y * qy + e2z * qz) * inv
                if 1e-4 < t < best:
                    best, hit = t, i
                    if anyhit:
                        return hit, best
            if sp == 0:
                return hit, best
            sp -= 1
            node = stack[sp]
        else:
            l = first[node]
            tl = slab(box, l, ox, oy, oz, ix, iy, iz, best)
            tr = slab(box, l + 1, ox, oy, oz, ix, iy, iz, best)
            if tl > tr:
                near, far, tf = l + 1, l, tl
                tn = tr
            else:
                near, far, tf = l, l + 1, tr
                tn = tl
            if tn > 1e29:
                if sp == 0:
                    return hit, best
                sp -= 1
                node = stack[sp]
            else:
                if tf < 1e29:
                    stack[sp] = far
                    sp += 1
                node = near


@njit(parallel=True, fastmath=True, cache=True)
def primary(w, h, scale, cx, cy, R, U, F, jx, jy, box, first, count, V):
    """每個像素打一條光線。回傳三角形編號（-1 是地面）和打到的點"""
    tri = np.empty((h, w), np.int32)
    pos = np.empty((h, w, 3), np.float32)
    far = 600.0
    for y in prange(h):
        stack = np.empty(128, np.int32)
        sy = ((h * 0.5 - y - jy) / scale) + cy
        for x in range(w):
            sx = ((x + jx - w * 0.5) / scale) + cx
            ox = R[0] * sx + U[0] * sy - F[0] * far
            oy = R[1] * sx + U[1] * sy - F[1] * far
            oz = R[2] * sx + U[2] * sy - F[2] * far
            tg = -oz / F[2]  # 地面 z=0
            i, t = trace(ox, oy, oz, F[0], F[1], F[2], tg, -1, False, box, first, count, V, stack)
            tri[y, x] = i
            pos[y, x, 0] = ox + F[0] * t
            pos[y, x, 1] = oy + F[1] * t
            pos[y, x, 2] = oz + F[2] * t
    return tri, pos


@njit(fastmath=True, cache=True, inline='always')
def rnd(s):
    s ^= (s << np.uint32(13)) & np.uint32(0xFFFFFFFF)
    s ^= s >> np.uint32(17)
    s ^= (s << np.uint32(5)) & np.uint32(0xFFFFFFFF)
    return s


@njit(parallel=True, fastmath=True, cache=True)
def light(tri, pos, nrm, leafy, sun, spread, ns, nk, reach, seed, box, first, count, V, N, C, skyc, sunc, ground, gx0, gy1, gs):
    """每個點的太陽能見度（0–1）和環境光（含一次反射，看得到草地的綠映在牆上）。

    nrm：著色用的法線；leafy：樹葉（雙面，打自己旁邊的葉子不算）；ns、nk：太陽和天空各打幾條；reach：環境光遮蔽看多遠
    """
    h, w = tri.shape
    vis = np.zeros((h, w), np.float32)
    amb = np.zeros((h, w, 3), np.float32)
    gh, gw = ground.shape[0], ground.shape[1]
    # 太陽方向的兩個垂直軸
    a0 = np.array([0.0, 0.0, 1.0]) if abs(sun[2]) < 0.9 else np.array([1.0, 0.0, 0.0])
    s1 = np.cross(a0, sun); s1 /= math.sqrt((s1 ** 2).sum())
    s2 = np.cross(sun, s1)
    for y in prange(h):
        stack = np.empty(128, np.int32)
        s = np.uint32((y * 9781 + seed * 6271 + 1) & 0x7FFFFFFF) | np.uint32(1)
        for _ in range(8):
            s = rnd(s)
        for x in range(w):
            i = tri[y, x]
            nx, ny, nz = nrm[y, x, 0], nrm[y, x, 1], nrm[y, x, 2]
            leaf = leafy[y, x]
            px, py, pz = pos[y, x, 0], pos[y, x, 1], pos[y, x, 2]
            off = 0.02
            px += nx * off; py += ny * off; pz += nz * off
            if nx * sun[0] + ny * sun[1] + nz * sun[2] > (-0.35 if leaf else 0.0):
                got = 0
                for _ in range(ns):
                    s = rnd(s); r = math.sqrt(s / 4294967296.0) * spread
                    s = rnd(s); a = s / 4294967296.0 * 6.2831853
                    u, v = r * math.cos(a), r * math.sin(a)
                    dx = sun[0] + s1[0] * u + s2[0] * v
                    dy = sun[1] + s1[1] * u + s2[1] * v
                    dz = sun[2] + s1[2] * u + s2[2] * v
                    st = 0.25 if leaf else 0.0
                    t, _d = trace(px + dx * st, py + dy * st, pz + dz * st, dx, dy, dz, 300.0, i, True, box, first, count, V, stack)
                    if t < 0:
                        got += 1
                vis[y, x] = got / ns
            # 天空光：繞著法線的餘弦分布
            if abs(nz) < 0.9:
                tx, ty, tz = -ny, nx, 0.0
            else:
                tx, ty, tz = 0.0, -nz, ny
            l = 1.0 / math.sqrt(tx * tx + ty * ty + tz * tz)
            tx *= l; ty *= l; tz *= l
            bx = ny * tz - nz * ty; by = nz * tx - nx * tz; bz = nx * ty - ny * tx
            s = rnd(s); rot = s / 4294967296.0
            e0 = e1 = e2 = 0.0
            for k in range(nk):
                s = rnd(s)
                u1 = (k + s / 4294967296.0) / nk
                u2 = (rot + k * 0.61803399) % 1.0 * 6.2831853
                r = math.sqrt(u1); c = math.sqrt(max(0.0, 1.0 - u1))
                u, v = r * math.cos(u2), r * math.sin(u2)
                dx = tx * u + bx * v + nx * c
                dy = ty * u + by * v + ny * c
                dz = tz * u + bz * v + nz * c
                tm = reach
                down = dz < -1e-4
                if down:
                    tm = min(tm, -pz / dz)
                st = 0.3 if leaf else 0.0
                t, d = trace(px + dx * st, py + dy * st, pz + dz * st, dx, dy, dz, tm, i, False, box, first, count, V, stack)
                if t >= 0:
                    k0 = 0.42 + 0.55 * max(0.0, N[t, 0] * sun[0] + N[t, 1] * sun[1] + N[t, 2] * sun[2])
                    f = min(1.0, d / reach)  # 遠的遮擋物慢慢換成天空，不會太黑
                    f = f * f
                    e0 += C[t, 0] * k0 * (1 - f) + skyc[0] * 0.8 * f
                    e1 += C[t, 1] * k0 * (1 - f) + skyc[1] * 0.8 * f
                    e2 += C[t, 2] * k0 * (1 - f) + skyc[2] * 0.8 * f
                elif down and tm < reach:
                    gx = int((px + dx * tm - gx0) * gs); gy = int((gy1 - py - dy * tm) * gs)
                    gx = min(max(gx, 0), gw - 1); gy = min(max(gy, 0), gh - 1)
                    k0 = 0.42 + 0.55 * sun[2] * 0.8
                    e0 += ground[gy, gx, 0] * k0; e1 += ground[gy, gx, 1] * k0; e2 += ground[gy, gx, 2] * k0
                else:
                    z = max(dz, 0.0)
                    e0 += skyc[0] * (1.12 - 0.3 * z); e1 += skyc[1] * (1.08 - 0.16 * z); e2 += skyc[2]
            amb[y, x, 0] = e0 / nk; amb[y, x, 1] = e1 / nk; amb[y, x, 2] = e2 / nk
    return vis, amb


class Scene:
    """三角形場景。tris：(n, 3, 3)；其他每個三角形一筆"""

    def __init__(self, tris, normal, color, mat, oid, uv, tex):
        tris = tris.astype(np.float32)
        lo, hi = tris.min(1), tris.max(1)
        self.box, self.first, self.count, order = build(lo, hi)
        tris = tris[order]
        self.V = np.concatenate([tris[:, 0], tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]], axis=1).astype(np.float32)
        self.N = normal[order].astype(np.float32)
        self.C = color[order].astype(np.float32)
        self.mat, self.oid, self.uv, self.tex = mat[order], oid[order], uv[order], tex[order]

    @property
    def bvh(self):
        return self.box, self.first, self.count, self.V
