"""校園俯視圖：把 scene.py 的校園算成圖。

    python render.py wide out/wide.png --px 1216 --aa 2                      # 電腦版的草稿，約 20 秒
    python render.py wide out/z --px 2800 --aa 5 --zoom gate=0,52,30,86      # 放大一塊檢查（百分比）
    python render.py wide out/wide.png --px 2432 --aa 10                     # 成品，約 1 分 20 秒
    python render.py tall out/tall.png --px 1664 --aa 10
    python publish.py                                                        # 換進網站、更新標記座標

用 .venv-gpu 的 Python（只用 CPU，不佔顯示卡），字型是 Windows 11 內建的 Noto Sans TC、Noto Serif TC。

光影用光線追蹤算（太陽、天空光、一次反射），再用插畫的方式上色：暗面偏藍紫、樹葉分四個色階、物件邊緣描線。
同一座校園、不同的相機：電腦版從東南東看（橫的），手機版從南南東看（直的）。
"""
import argparse
import hashlib
import json
import math
import time
from pathlib import Path

import cv2
import numpy as np
from numba import njit, prange
from PIL import Image

import plan
import rt
import scene
from mesh import BRICK, CLOTH, GLASS, LEAF, METAL, PAINT, TEX, TILE, WARM, WATER

HERE = Path(__file__).resolve().parent
CAMERAS = {  # azim：視線從北往西轉幾度；elev：俯角；width：畫面寬幾公尺；center：畫面中心（右、上，公尺）
    'wide': dict(azim=50, elev=42, width=340, aspect=832 / 1216, center=(4, 19.9)),
    'tall': dict(azim=15, elev=46, width=224, aspect=1216 / 832, center=(1, 4)),
}
SUN = np.array([-.401, -.535, .743])
SUN /= np.linalg.norm(SUN)
SUNC = np.array([.690, .625, .380], np.float32)
SKYC = np.array([.515, .565, .790], np.float32)


class Camera:
    def __init__(self, name, px, view=None):
        c = CAMERAS[name]
        a, e = math.radians(c['azim']), math.radians(c['elev'])
        self.R = np.array([math.cos(a), math.sin(a), 0])
        self.F = np.array([-math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), -math.sin(e)])
        self.U = np.array([-math.sin(a) * math.sin(e), math.cos(a) * math.sin(e), math.cos(e)])
        self.w, self.h = px, round(px * c['aspect'])
        self.scale = px / c['width']
        self.cx, self.cy = c['center']
        if view:  # 畫面的一塊（百分比），比例尺不變
            x0, y0, x1, y1 = (v / 100 for v in view)
            self.cx += ((x0 + x1) / 2 - .5) * self.w / self.scale
            self.cy -= ((y0 + y1) / 2 - .5) * self.h / self.scale
            self.w, self.h = round(self.w * (x1 - x0)), round(self.h * (y1 - y0))

    def project(self, p):
        """世界座標 → 圖上的百分比"""
        p = np.asarray(p, float)
        x = (p @ self.R - self.cx) * self.scale + self.w / 2
        y = self.h / 2 - (p @ self.U - self.cy) * self.scale
        return x / self.w * 100, y / self.h * 100

    def sees(self, x, y, r, margin=13):
        m = margin + r
        for z in (0, r * 2):
            u, v = self.project((x, y, z))
            du, dv = m * self.scale / self.w * 100, m * self.scale / self.h * 100
            if -du < u < 100 + du and -dv < v < 100 + dv:
                return True
        return False


@njit(cache=True, inline='always')
def hash2(a, b):
    v = math.sin(a * 12.9898 + b * 78.233) * 43758.5453
    return v - math.floor(v)


@njit(cache=True, inline='always')
def smooth(a, b, x):
    t = min(1.0, max(0.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


@njit(parallel=True, fastmath=True, cache=True)
def surface(tri, pos, F, V, N, C, mat, oid, uv, tex, atlas, info, ground, gx0, gy1, gs):
    """每個點的顏色、法線、是不是樹葉、屬於哪個物件"""
    h, w = tri.shape
    alb = np.empty((h, w, 3), np.float32)
    nrm = np.empty((h, w, 3), np.float32)
    leafy = np.zeros((h, w), np.uint8)
    ob = np.empty((h, w), np.int32)
    gh, gw = ground.shape[0], ground.shape[1]
    for y in prange(h):
        for x in range(w):
            i = tri[y, x]
            px, py, pz = pos[y, x, 0], pos[y, x, 1], pos[y, x, 2]
            if i < 0:
                fx = (px - gx0) * gs - .5; fy = (gy1 - py) * gs - .5
                ix, iy = int(math.floor(fx)), int(math.floor(fy))
                tx, ty = fx - ix, fy - iy
                ix = min(max(ix, 0), gw - 2); iy = min(max(iy, 0), gh - 2)
                for k in range(3):
                    a = ground[iy, ix, k] * (1 - tx) + ground[iy, ix + 1, k] * tx
                    b = ground[iy + 1, ix, k] * (1 - tx) + ground[iy + 1, ix + 1, k] * tx
                    alb[y, x, k] = (a * (1 - ty) + b * ty) / 255.0
                nrm[y, x, 0] = 0; nrm[y, x, 1] = 0; nrm[y, x, 2] = 1
                ob[y, x] = -1
                continue
            n0, n1, n2 = N[i, 0], N[i, 1], N[i, 2]
            m = mat[i]
            if m != LEAF and n0 * F[0] + n1 * F[1] + n2 * F[2] > 0:
                n0, n1, n2 = -n0, -n1, -n2
            r, g, b = C[i, 0], C[i, 1], C[i, 2]
            if m == GLASS or m == TEX or m == WARM:
                # 重心座標 → uv
                e1 = V[i, 3:6]; e2 = V[i, 6:9]
                d0, d1, d2 = px - V[i, 0], py - V[i, 1], pz - V[i, 2]
                a11 = e1[0] * e1[0] + e1[1] * e1[1] + e1[2] * e1[2]
                a12 = e1[0] * e2[0] + e1[1] * e2[1] + e1[2] * e2[2]
                a22 = e2[0] * e2[0] + e2[1] * e2[1] + e2[2] * e2[2]
                b1 = d0 * e1[0] + d1 * e1[1] + d2 * e1[2]
                b2 = d0 * e2[0] + d1 * e2[1] + d2 * e2[2]
                det = a11 * a22 - a12 * a12
                s = (b1 * a22 - b2 * a12) / det; t = (b2 * a11 - b1 * a12) / det
                u = uv[i, 0, 0] + (uv[i, 1, 0] - uv[i, 0, 0]) * s + (uv[i, 2, 0] - uv[i, 0, 0]) * t
                v = uv[i, 0, 1] + (uv[i, 1, 1] - uv[i, 0, 1]) * s + (uv[i, 2, 1] - uv[i, 0, 1]) * t
                if m == TEX:
                    o, th, tw = info[tex[i], 0], info[tex[i], 1], info[tex[i], 2]
                    fx = min(max(u, 0.0), 1.0) * (tw - 1); fy = (1 - min(max(v, 0.0), 1.0)) * (th - 1)
                    ix, iy = min(int(fx), tw - 2), min(int(fy), th - 2)
                    tx, ty = fx - ix, fy - iy
                    q = np.zeros(3)
                    for k in range(3):
                        p0 = o + (iy * tw + ix) * 3 + k
                        q[k] = (atlas[p0] * (1 - tx) + atlas[p0 + 3] * tx) * (1 - ty) + (atlas[p0 + tw * 3] * (1 - tx) + atlas[p0 + tw * 3 + 3] * tx) * ty
                    r, g, b = q[0], q[1], q[2]
                elif m == GLASS:  # 上面映著天空比較亮，斜斜一道反光
                    k = .80 + .36 * v
                    r *= k; g *= k; b *= .90 + .22 * v
                    f = (u * .55 + v * .8 + hash2(oid[i], 3.7) * 1.3) % 1.3
                    if f < .20 or .26 < f < .32:
                        r = r * .74 + .25; g = g * .74 + .26; b = b * .74 + .26
                else:
                    k = 1.0 - .10 * v
                    r *= k; g *= k; b *= k
            elif m == TILE:
                l = math.sqrt(n0 * n0 + n1 * n1) + 1e-6
                al = (px * n1 - py * n0) / l
                up = pz / l
                j = math.floor(up / .62)
                q = hash2(j, math.floor(al / .55 + .5 * (j % 2)))
                fu = up / .62 - j
                k = (.94 + .12 * q) * (1.05 - .24 * smooth(.25, .0, fu)) * (1 - .10 * smooth(.38, .5, abs((al / .55 + .5 * (j % 2)) % 1.0 - .5)))
                r *= k; g *= k; b *= k
            elif m == BRICK:
                al = px if abs(n1) > abs(n0) else py
                j = math.floor(pz / .40)
                t = al / 1.0 + .5 * (j % 2)
                q = hash2(j, math.floor(t))
                k = .90 + .18 * q
                r *= k; g *= k; b *= k
                if pz / .40 - j < .17 or t - math.floor(t) < .07:
                    r = r * .72 + .86 * .28; g = g * .72 + .76 * .28; b = b * .72 + .70 * .28
            elif m == WATER:
                k = .5 + .5 * math.sin(px * 5.1 + math.sin(py * 3.3)) * math.sin(py * 6.3 + math.sin(px * 2.7))
                r += .16 * k * k; g += .08 * k * k; b += .05 * k * k
            elif m == LEAF:
                leafy[y, x] = 1
            alb[y, x, 0] = r; alb[y, x, 1] = g; alb[y, x, 2] = b
            nrm[y, x, 0] = n0; nrm[y, x, 1] = n1; nrm[y, x, 2] = n2
            ob[y, x] = oid[i]
    return alb, nrm, leafy, ob


@njit(parallel=True, fastmath=True, cache=True)
def shade(tri, pos, alb, nrm, leafy, vis, amb, mat, sun, sunc, skyc):
    """插畫式的上色"""
    h, w = tri.shape
    out = np.empty((h, w, 3), np.float32)
    for y in prange(h):
        for x in range(w):
            i = tri[y, x]
            m = mat[i] if i >= 0 else -1
            r, g, b = alb[y, x, 0], alb[y, x, 1], alb[y, x, 2]
            nl = nrm[y, x, 0] * sun[0] + nrm[y, x, 1] * sun[1] + nrm[y, x, 2] * sun[2]
            v = vis[y, x]
            a0, a1, a2 = amb[y, x, 0], amb[y, x, 1], amb[y, x, 2]
            if m == LEAF:
                e = (a0 / skyc[0] + a1 / skyc[1] + a2 / skyc[2]) / 3
                s = .60 * v * max(0.0, nl * .82 + .18) + .46 * min(1.1, e)
                # 四個色階：深、暗、中、亮，中間稍微柔化
                k1, k2, k3, k4 = smooth(.17, .27, s), smooth(.36, .47, s), smooth(.60, .74, s), smooth(.84, .96, s)
                m0 = .30 + .24 * k1 + .40 * k2 + .40 * k3 + .24 * k4
                m1 = .42 + .24 * k1 + .30 * k2 + .27 * k3 + .17 * k4
                m2 = .78 + .10 * k1 + .04 * k2 + .10 * k3 + .12 * k4
                out[y, x, 0] = r * m0 + .012 + .035 * k3 + .03 * k4
                out[y, x, 1] = g * m1 + .030 * (1 - k2) + .030 * k3 + .03 * k4
                out[y, x, 2] = b * m2 + .070 * (1 - k2)
                continue
            s = v * max(nl, 0.0) ** .6
            l0, l1, l2 = sunc[0] * s + a0, sunc[1] * s + a1, sunc[2] * s + a2
            # 暗面往藍紫推一點
            d = 1 - min(1.0, s / .5)
            l0 *= 1 + .03 * d; l1 *= 1 - .025 * d; l2 *= 1 + .05 * d
            if m == GLASS:
                k = .66 + .34 * v
                l0, l1, l2 = .30 * l0 + .66 * k, .30 * l1 + .68 * k, .30 * l2 + .74 * k
            elif m == WARM:
                l0, l1, l2 = .98 + .06 * v, .96 + .06 * v, .90 + .08 * v
            elif m == PAINT or m == METAL:
                up = max(0.0, nrm[y, x, 2])
                q = .16 * up * up + .10 * max(0.0, nl) ** 8 * v
                r = r * (1 - q) + q; g = g * (1 - q) + q; b = b * (1 - q) + q
            elif m == CLOTH:
                l0 = l0 * .8 + .2; l1 = l1 * .8 + .19; l2 = l2 * .8 + .19
            elif m == WATER:
                l0 = l0 * .6 + .42; l1 = l1 * .6 + .42; l2 = l2 * .6 + .42
            out[y, x, 0] = r * l0; out[y, x, 1] = g * l1; out[y, x, 2] = b * l2
    return out


@njit(parallel=True, fastmath=True, cache=True)
def outline(img, pos, nrm, ob, leafy, F, vis, px, faint=9_000_000):
    """描線：輪廓深、物件交界淺、受光的稜線提亮。px 是一個像素幾公尺"""
    h, w = ob.shape
    out = img.copy()
    for y in prange(1, h - 1):
        for x in range(1, w - 1):
            d = pos[y, x, 0] * F[0] + pos[y, x, 1] * F[1] + pos[y, x, 2] * F[2]
            dark, lite = 0.0, 0.0
            for k in range(4):
                yy, xx = y + (k == 0) - (k == 1), x + (k == 2) - (k == 3)
                e = pos[yy, xx, 0] * F[0] + pos[yy, xx, 1] * F[1] + pos[yy, xx, 2] * F[2]
                gap = e - d  # 正的：旁邊的比較遠，自己是前面那個
                if leafy[y, x]:
                    if gap > 1.6 and ob[yy, xx] != ob[y, x] or gap > 3.2:
                        dark = max(dark, .30)
                    continue
                if ob[yy, xx] != ob[y, x]:
                    if gap > .55 + px * 2:
                        dark = max(dark, .50)
                    elif gap > -.55 - px * 2 and not leafy[yy, xx]:
                        dark = max(dark, .24)
                elif ob[y, x] >= 0:
                    c = nrm[y, x, 0] * nrm[yy, xx, 0] + nrm[y, x, 1] * nrm[yy, xx, 1] + nrm[y, x, 2] * nrm[yy, xx, 2]
                    if gap > .5 + px * 3:
                        dark = max(dark, .40)
                    elif c < .9:
                        # 凸的稜線：隔壁那點在自己的平面後面
                        q = (pos[yy, xx, 0] - pos[y, x, 0]) * nrm[y, x, 0] + (pos[yy, xx, 1] - pos[y, x, 1]) * nrm[y, x, 1] + (pos[yy, xx, 2] - pos[y, x, 2]) * nrm[y, x, 2]
                        if q < 0:
                            lite = max(lite, .32 if vis[y, x] > .5 else .12)
                        else:
                            dark = max(dark, .20)
            if ob[y, x] >= faint:
                dark *= .35; lite = 0.0
            if dark > 0:
                for k in range(3):
                    c = img[y, x, k]
                    t = c * (.30, .26, .40)[k] + (.03, .02, .07)[k]
                    out[y, x, k] = c + (t - c) * dark
            elif lite > 0:
                for k in range(3):
                    out[y, x, k] = img[y, x, k] + (min(1.25, img[y, x, k] * 1.18 + .05) - img[y, x, k]) * lite
    return out


def ground_and_trees(S):
    """地面圖和樹的位置；plan.py 沒改就用上次算好的"""
    src = (HERE / 'plan.py').read_text('utf-8')
    i = src.index('SPOTS = {')
    key = hashlib.blake2b((src[:i] + src[src.index('}', i):]).encode(), digest_size=5).hexdigest()  # 標記的座標和地面無關
    f = HERE / 'out' / f'ground_{S}_{key}.npy'
    t = HERE / 'out' / f'trees_{key}.json'
    if not f.exists() or not t.exists():
        for old in (HERE / 'out').glob(f'ground_{S}_*.npy'):
            old.unlink()
        g = plan.Ground(S)
        np.save(f, g.build())
        if not t.exists():
            t.write_text(json.dumps([[round(float(v), 3) for v in k] for k in g.trees()[0]]))
    return np.load(f, mmap_mode='r'), json.loads(t.read_text())


def grade(img):
    """成品調色：遠處淡一點、陽光從左上灑下來、亮部微微暈開"""
    h, w = img.shape[:2]
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    x, y = x / w, y / h
    img = np.clip(img, 0, 1.25)
    far = np.clip(.30 - y, 0, 1)[..., None] * .38
    img = img * (1 - far) + np.array([.84, .93, .96], np.float32) * far
    small = cv2.resize(np.clip(img - .74, 0, 1), (w // 4, h // 4), interpolation=cv2.INTER_AREA)
    glow = cv2.resize(cv2.GaussianBlur(small, (0, 0), w / 4 * .012), (w, h), interpolation=cv2.INTER_LINEAR)
    img = img + glow * .32
    sun = np.exp(-((x + .02) ** 2 / .16 + (y + .04) ** 2 / .13))[..., None]
    img = img + sun * np.array([.20, .165, .075], np.float32)
    # 稍微加對比和飽和度
    l = img.mean(2, keepdims=True)
    img = l + (img - l) * 1.10
    img = np.clip(img, 0, 1)
    img = img + .10 * (img - .5) * (1 - np.abs(2 * img - 1))
    v = 1 - .20 * np.clip(np.hypot(x - .5, y - .5) * 1.55 - .50, 0, 1)[..., None] ** 1.4
    return np.clip(img * v, 0, 1)


class World:
    """蓋好的校園。name 的畫面看得到的東西才放進來，之後可以拍整張，也可以只拍一塊"""

    def __init__(self, name, S=16, log=print):
        t0 = time.time()
        self.name, self.S = name, S
        ground, trees = ground_and_trees(S)
        self.ground = np.ascontiguousarray(ground)
        m = scene.build(trees, Camera(name, 1000).sees)
        self.sc = rt.Scene(*m.arrays())
        info, flat, o = [], [], 0
        for t in m.tex:
            info.append((o, t.shape[0], t.shape[1]))
            flat.append(t.ravel())
            o += t.size
        self.info, self.atlas = np.array(info, np.int64), np.concatenate(flat)
        # 環境光反射用的地面：縮小、降低飽和度，牆才不會被草地染得太綠
        low = cv2.resize(self.ground, None, fx=1 / S, fy=1 / S, interpolation=cv2.INTER_AREA).astype(np.float32) / 255
        self.low = low * .45 + low.mean(2, keepdims=True) * np.array([.56, .55, .58], np.float32)
        self.dull = self.sc.C * .6 + self.sc.C.mean(1, keepdims=True) * .4
        log(f'{name}：{len(self.sc.N):,} 個三角形，{time.time() - t0:.1f} 秒')

    def shoot(self, px, aa, ns=2, nk=6, view=None, log=None):
        """px：整張圖寬幾像素；view：只拍其中一塊（百分比）。回傳還沒調色的圖"""
        sc, S = self.sc, self.S
        cam = Camera(self.name, px, view)
        acc = np.zeros((cam.h, cam.w, 3), np.float32)
        self.leaf = np.zeros((cam.h, cam.w), np.float32)  # 樹葉佔這個像素多少，finish.py 用
        rng = np.random.default_rng(1)
        t0 = time.time()
        for k in range(aa):
            jx, jy = ((k + .5) / aa + .17) % 1, (k * .61803399 + .29) % 1
            tri, pos = rt.primary(cam.w, cam.h, cam.scale, cam.cx, cam.cy, cam.R, cam.U, cam.F, jx, jy, *sc.bvh)
            alb, nrm, leafy, ob = surface(tri, pos, cam.F, sc.V, sc.N, sc.C, sc.mat, sc.oid, sc.uv, sc.tex, self.atlas, self.info, self.ground, plan.X0, plan.Y1, float(S))
            self.leaf += leafy / aa
            vis, amb = rt.light(tri, pos, nrm, leafy, SUN, .022, ns, nk, 13.0, int(rng.integers(1 << 30)), *sc.bvh, sc.N, self.dull, SKYC, SUNC, self.low, plan.X0, plan.Y1, 1.0)
            img = shade(tri, pos, alb, nrm, leafy, vis, amb, sc.mat, SUN, SUNC, SKYC)
            acc += outline(img, pos, nrm, ob, leafy, cam.F, vis, 1 / cam.scale)
            if log and (k + 1) % 4 == 0:
                log(f'  第 {k + 1}/{aa} 次，{time.time() - t0:.1f} 秒')
        return acc / aa, cam


def save(img, path):
    Image.fromarray((np.clip(img, 0, 1) * 255 + .5).astype(np.uint8)).save(path)


if __name__ == '__main__':
    (HERE / 'out').mkdir(exist_ok=True)
    ap = argparse.ArgumentParser()
    ap.add_argument('camera', choices=CAMERAS)
    ap.add_argument('out')
    ap.add_argument('--px', type=int, default=1216)
    ap.add_argument('--aa', type=int, default=2)
    ap.add_argument('--ns', type=int, default=2)
    ap.add_argument('--nk', type=int, default=6)
    ap.add_argument('--S', type=int, default=16)
    ap.add_argument('--zoom', nargs='*', default=[], help='放大檢查：名稱=x0,y0,x1,y1（百分比）')
    a = ap.parse_args()
    world = World(a.camera, a.S)
    if a.zoom:
        for z in a.zoom:
            name, view = z.split('=')
            img, _ = world.shoot(a.px, a.aa, a.ns, a.nk, [float(v) for v in view.split(',')])
            save(img * 1.10 - .03, f'{a.out}_{name}.png')
    else:
        img, cam = world.shoot(a.px, a.aa, a.ns, a.nk, log=print)
        np.save(Path(a.out).with_suffix('.npy'), img.astype(np.float16))
        np.save(Path(a.out).with_name(Path(a.out).stem + '_leaf.npy'), world.leaf.astype(np.float16))
        save(grade(img), a.out)
        print({k: tuple(round(float(v), 1) for v in cam.project(p)) for k, p in plan.SPOTS.items()})
