"""校園平面規劃：道路、人行道、廣場、球場、停車場和樹的位置，畫成一張從正上方看的地面圖。

單位是公尺，x 往東、y 往北，操場大約在原點。相機在東南方往西北看，所以高的建築放北邊和西邊，才不會擋住別人；
看得到的是每棟樓的南面和東面，入口都朝這兩面。

動線：校門（南）→ 椰林大道 → 環校道路（ㄩ 字形，圍著操場）→ 北側道路，東端接市區道路，醫院的救護車和訪客不用穿過校園。
每棟樓的入口都有路接到環校道路的人行道，過馬路的地方有斑馬線。
"""
import math
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np
from numba import njit, prange
from PIL import Image, ImageDraw, ImageFont

X0, X1, Y0, Y1 = -276.0, 236.0, -264.0, 276.0  # 比兩個鏡頭的四個角都大，角落才不會空一塊
POOL_ = ThreadPoolExecutor(12)
cv2.setNumThreads(1)  # 平行交給上面的執行緒
FONT = 'C:/Windows/Fonts/NotoSansTC-VF.ttf'


# ---------- 道路 ----------
def arc(cx, cy, r, a0, a1, n=14):
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)), cy + r * math.sin(math.radians(a0 + (a1 - a0) * i / n)))
            for i in range(n + 1)]


def smooth(pts, n=3):
    """Chaikin 切角，折線變圓滑"""
    for _ in range(n):
        out = [pts[0]]
        for a, b in zip(pts, pts[1:]):
            out += [(a[0] * .75 + b[0] * .25, a[1] * .75 + b[1] * .25), (a[0] * .25 + b[0] * .75, a[1] * .25 + b[1] * .75)]
        pts = out + [pts[-1]]
    return pts


LOOP = [(-50, 82), (-50, -62)] + arc(-30, -62, 20, 180, 270) + [(30, -82)] + arc(30, -62, 20, 270, 360) + [(50, 82)]
ROADS = [  # 名稱、中心線（端點都停在幹道的中心線上）、半寬、人行道
    ('loop', LOOP, 4.0, 'walk'),
    ('north', [(-300, 82), (122, 82)], 4.0, 'walk'),
    ('gate', [(0, -82), (0, -168)], 7.5, 'walk'),
    ('drop', [(-58, 82), *smooth([(-58, 84), (-52, 93), (-42, 95), (-22, 95), (-13, 93), (-8, 84)]), (-8, 82)], 2.9, ''),
    ('er', [(17, 82), (17, 124)], 3.4, ''),
    ('park', [(50, 53), (66, 53)], 3.2, ''),
    ('scoot', [(122, -122), (90, -122)], 2.8, ''),
    ('city_s', [(-300, -168), (300, -168)], 8.0, 'city'),
    ('city_e', [(122, -300), (122, 300)], 8.0, 'city'),
]
LOT = (64, 36, 100, 70)  # 停車場
SLOT = (64, -130, 99, -114)  # 機車停車場，從東側市區道路進出
MEDIAN = [(0, -99.5), (0, -148)]  # 校門大道中間的分隔島，半寬 2.3

# ---------- 人走的路和廣場 ----------
TRACK = dict(cx=0.0, cy=3.0, half=48.2, width=23.2, band=7.3, lanes=6)  # 200 公尺跑道：外緣半長、半寬、跑道寬
FOUNTAIN = (-80.0, -1.0)
POND = (-134.0, 12.0)
PAVILION = (-119.5, 20.0)
GARDEN = (-162.0, -58.0, -118.0, -28.0)  # 藥用植物園
BEDS = [(-159 + i * 10.2, -55.5 + j * 9.4, -151 + i * 10.2, -48.9 + j * 9.4) for j in range(3) for i in range(4)]  # 種藥草的方形苗床
GLASSHOUSE = (-138.6, -36.7, -120.4, -30.1)
BEDS = [b for b in BEDS if not (b[3] > -38 and b[0] > -140)]
PATHS = [  # 中心線、半寬
    ([(-56, -1), (-71, -1)], 2.2), ([(-80, 8), (-80, 24)], 1.9), ([(-80, -10), (-80, -26)], 1.9),  # 噴水池花園
    ([(-46, -46), (-70, -46)], 2.8), ([(-46, 44), (-58, 44)], 3.0),  # 解剖教室、圖書館門口
    ([(-44, 44), (-21.6, 44)], 2.0), ([(-44, -46), (-12, -46)], 1.8), ([(44, -8), (26.6, -8)], 1.8), ([(0, 76), (0, 50)], 2.0), ([(0, -76), (0, -44)], 2.0),  # 進操場
    ([(54, -8), (66, -8)], 2.2), ([(54, -45), (66, -45)], 1.8),  # 試衣間、游泳池
    (smooth([(4, 87), (3, 93), (-3, 99)]), 1.5), ([(80, 69), (80, 77)], 1.3),  # 醫院門口、停車場到人行道
    ([(58, 84), (58, 104)], 3.0), ([(30, 88), (30, 100), (40, 106)], 1.5),  # 實驗大樓
    ([(8, -124), (34, -124)], 2.0), ([(45, -128), (45, -158)], 2.0),  # 咖啡廳：校內、校外都走得到
    ([(-8, -131), (-30, -131)], 2.4),  # 行政大樓
    ([(50, -75), (62, -75), (81, -75), (81, -82)], 1.8),  # 宿舍
    (smooth([(-88, -1), (-99, -2), (-108, 3), (-115, 9)]), 1.5), (smooth([(-115, 9), (-113, 16), (-116, 22), (-120, 30), (-132, 33), (-146, 30), (-155, 22), (-157, 10), (-152, -2), (-140, -9), (-126, -6), (-118, 1), (-115, 9)]), 1.3),
    ([(-140, -9), (-140, -28)], 1.4), (smooth([(-118, -43), (-108, -46), (-100, -58), (-97, -74), (-96, -84)]), 1.3),  # 藥用植物園的兩個入口
    (smooth([(-62, -131), (-84, -126), (-96, -108), (-96, -78), (-80, -70)]), 1.3),  # 西南邊的林間步道
    (smooth([(-46, 64), (-32, 66), (-18, 62), (0, 65), (18, 69), (32, 64), (46, 65)]), 1.2),  # 操場北邊的花園
    (smooth([(84, -14), (92, -24), (94, -30)]), 1.3), (smooth([(81, -98), (80, -106), (72, -116)]), 1.4), ([(58, -124), (66, -124)], 1.6),
]
PLAZAS = [  # 矩形廣場 x0, y0, x1, y1
    (-66, 27, -55.5, 61), (-62, 97, 2, 102), (62, -14, 90, -1), (-70, -138, -26, -128), (66, -98, 97, -93),
]
DECK = (28, -132, 60, -117)  # 咖啡廳的木棧平台
COURTS = [(-17, -63.5), (17, -63.5)]  # 籃球場中心
POOL = (64, -60, 99, -31)
WATER = (69, -52.5, 94, -40)
PIT = (29.5, -3, 31.8, 34)  # 跳遠助跑道
CAMPUS = (-108, -154, 106, 158)

# ---------- 建築占地（給樹閃開用，細節在 scene.py） ----------
BUILDINGS = {
    'library': (-98, 20, -66, 68), 'anatomy': (-93, -68, -68, -24), 'hospital': (-66, 101, 8, 144), 'er': (7, 109.5, 15, 125.5), 'sign': (-34, -158, -12, -151), 'lab': (33, 102, 84, 126),
    'fitting': (65, -1, 87, 16), 'cafe': (33, -118, 56, -103), 'admin': (-72, -128, -24, -109), 'dorm': (62, -93, 100, -78),
    'stand': (-38, -36, -27, 42), 'guard': (-2.2, -147, 2.2, -141), 'poolhouse': (64, -35, 99, -29),
}
SPOTS = {  # 網站標記對準的點：浮在屋頂上，建築本身才看得到。x, y, z
    'anatomy_lab': (-80.5, -46, 18), 'lab': (60, 112, 23), 'hospital': (-1, 116, 37), 'cafe': (44.5, -110, 9), 'library': (-82.5, 44, 29),
    'track': (0, 3, 0), 'fitting_room': (76, 8, 12),
}


@njit(parallel=True, fastmath=True, cache=True)
def _sdf(h, w, res, x0, y1, seg, rid, hw, n, fillet, butt):
    """到道路邊緣的距離（裡面是負的）。同一條路取最近的線段，不同的路用圓角聯集，路口自然有轉彎的圓弧"""
    out = np.empty((h, w), np.float32)
    for i in prange(h):
        d = np.empty(n)
        y = y1 - (i + 0.5) / res
        for j in range(w):
            x = x0 + (j + 0.5) / res
            d[:] = 1e9
            for k in range(len(seg)):
                ax, ay, bx, by = seg[k, 0], seg[k, 1], seg[k, 2], seg[k, 3]
                ux, uy = bx - ax, by - ay
                t = ((x - ax) * ux + (y - ay) * uy) / (ux * ux + uy * uy + 1e-9)
                if (butt[k, 0] and t < 0.0) or (butt[k, 1] and t > 1.0):
                    continue
                t = min(1.0, max(0.0, t))
                v = math.sqrt((x - ax - t * ux) ** 2 + (y - ay - t * uy) ** 2)
                if v < d[rid[k]]:
                    d[rid[k]] = v
            a = 1e9
            for k in range(n):
                b = d[k] - hw[k]
                if fillet > 0 and a < fillet and b < fillet:
                    a = max(fillet, min(a, b)) - math.sqrt(max(fillet - a, 0.0) ** 2 + max(fillet - b, 0.0) ** 2) if max(a, b) < fillet else min(a, b)
                else:
                    a = min(a, b)
            out[i, j] = a
    return out


def lines_sdf(items, res, fillet, butt=()):
    """items：[(折線, 半寬)]。butt：(第幾條, 0 起點或 1 終點) 的集合，這些端點切平"""
    seg, rid, flat = [], [], []
    for k, (pts, _) in enumerate(items):
        for i, (a, b) in enumerate(zip(pts, pts[1:])):
            seg.append((*a, *b))
            rid.append(k)
            flat.append((i == 0 and (k, 0) in butt, i == len(pts) - 2 and (k, 1) in butt))
    h, w = round((Y1 - Y0) * res), round((X1 - X0) * res)
    return _sdf(h, w, res, X0, Y1, np.array(seg, np.float64), np.array(rid, np.int64), np.array([v for _, v in items], np.float64), len(items), float(fillet), np.array(flat))


def rect_sd(x, y, r, round_=0.0):
    """到矩形邊緣的距離"""
    cx, cy, hx, hy = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2, (r[2] - r[0]) / 2 - round_, (r[3] - r[1]) / 2 - round_
    dx, dy = np.abs(x - cx) - hx, np.abs(y - cy) - hy
    return np.hypot(np.maximum(dx, 0), np.maximum(dy, 0)) + np.minimum(np.maximum(dx, dy), 0) - round_


def pond_sd(x, y):
    """生態池的岸線：橢圓加一點起伏（離岸的距離是近似值）"""
    u, v = x - POND[0], y - POND[1]
    a = np.arctan2(v, u)
    r = 1 + .09 * np.sin(2 * a + .6) + .06 * np.sin(3 * a + 2) + .03 * np.sin(5 * a)
    return (np.hypot(u / 16.5, v / 13.5) - r) * 14


def track_sd(x, y):
    """到跑道中心線段的距離（外緣是 width、內緣是 width − band）"""
    t = TRACK
    return np.hypot(x - t['cx'], np.maximum(np.abs(y - t['cy']) - (t['half'] - t['width']), 0))


class Ground:
    RES = 4  # 距離場的解析度（每公尺格數），畫的時候內插

    def __init__(self, scale=16):
        self.S = scale
        self.w, self.h = round((X1 - X0) * scale), round((Y1 - Y0) * scale)
        self.rng = np.random.default_rng(7)
        r = self.RES
        gx, gy = self.grid(r)

        def roads(names, fillet):
            pick = [t for t in ROADS if t[0] in names]
            side = {'loop': (0, 1), 'gate': (0, 1), 'north': (1,), 'drop': (0, 1), 'er': (0,), 'park': (0,), 'scoot': (0,)}
            flat = {(k, e) for k, t in enumerate(pick) for e in side.get(t[0], ())}
            return lines_sdf([(p, hw) for _, p, hw, _ in pick], r, fillet, flat)

        campus = [t[0] for t in ROADS if t[3] != 'city']
        self.d_walk = np.minimum(roads(['loop', 'north', 'gate'], 6), roads(['north', 'gate', 'city_s', 'city_e'], 8))
        self.d_road = np.minimum.reduce([roads(campus, 5), rect_sd(gx, gy, LOT, 1.5), rect_sd(gx, gy, SLOT, 1.0)])
        # 停車場、機車停車場的車道口
        self.d_road = np.minimum(self.d_road, roads(['gate', 'north', 'scoot', 'city_s', 'city_e'], 8))
        self.d_city = roads(['city_s', 'city_e'], 9)
        self.d_path = lines_sdf(PATHS, r, 1.6)
        for p in PLAZAS:
            self.d_path = np.minimum(self.d_path, rect_sd(gx, gy, p, 0.6))
        self.d_path = np.minimum(self.d_path, np.hypot(gx - FOUNTAIN[0], gy - FOUNTAIN[1]) - 9.6)
        ring = np.abs(track_sd(gx, gy) - (TRACK['width'] + 2.6)) - 1.1  # 繞操場一圈的步道
        self.d_path = np.minimum(self.d_path, ring)
        self.d_median = lines_sdf([(MEDIAN, 2.3)], r, 0)
        self.img = np.zeros((self.h, self.w, 3), np.uint8)

    def grid(self, res):
        x = X0 + (np.arange(round((X1 - X0) * res), dtype=np.float32) + .5) / res
        y = Y1 - (np.arange(round((Y1 - Y0) * res), dtype=np.float32) + .5) / res
        return np.meshgrid(x, y)

    def noise(self, metres, seed):
        """大小約 metres 的柔和雜訊（標準差 1），整張圖共用一張小圖再放大"""
        r = np.random.default_rng(seed)
        n = cv2.GaussianBlur(r.standard_normal((int((Y1 - Y0) / metres * 2) + 4, int((X1 - X0) / metres * 2) + 4)).astype(np.float32), (0, 0), 0.9)
        return n / n.std()

    # ---- 分塊上色：alpha(x, y, d) 和 color(x, y) 都拿世界座標 ----
    def tiles(self, box=None, size=640):
        S = self.S
        x0, y0, x1, y1 = box or (X0, Y0, X1, Y1)
        a, b = max(0, int((x0 - X0) * S) - 1), min(self.w, int((x1 - X0) * S) + 2)
        c, d = max(0, int((Y1 - y1) * S) - 1), min(self.h, int((Y1 - y0) * S) + 2)
        for j in range(c, d, size):
            for i in range(a, b, size):
                yield slice(j, min(j + size, d)), slice(i, min(i + size, b))

    def xy(self, sy, sx):
        x = X0 + (np.arange(sx.start, sx.stop, dtype=np.float32) + .5) / self.S
        y = Y1 - (np.arange(sy.start, sy.stop, dtype=np.float32) + .5) / self.S
        return np.meshgrid(x, y)

    def at(self, field, x, y, res=None):
        """把低解析度的場內插到這些世界座標"""
        rx, ry = field.shape[1] / (X1 - X0), field.shape[0] / (Y1 - Y0)
        return cv2.remap(field, (x - X0) * rx - .5, (Y1 - y) * ry - .5, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)

    def paint(self, sd, color, box=None, alpha=1.0):
        """sd(x, y)：到邊緣的距離，負的是裡面。color：固定顏色或 color(x, y)"""
        def one(tile):
            sy, sx = tile
            x, y = self.xy(sy, sx)
            a = np.clip(0.5 - sd(x, y) * self.S, 0, 1) * alpha
            if not a.any():
                return
            c = color(x, y) if callable(color) else np.array(color, np.float32)
            old = self.img[sy, sx].astype(np.float32) / 255
            new = old + (c - old) * a[..., None]
            self.img[sy, sx] = np.clip(new * 255 + .5, 0, 255).astype(np.uint8)

        list(POOL_.map(one, self.tiles(box)))

    # ---- 標線（小東西，直接畫多邊形） ----
    def poly(self, pts, color, alpha=1.0):
        S, k = self.S, 3  # 自己做 3 倍反鋸齒
        p = np.array([((x - X0) * S, (Y1 - y) * S) for x, y in pts])
        lo = np.floor(p.min(0)).astype(int) - 1
        hi = np.ceil(p.max(0)).astype(int) + 2
        lo, hi = np.maximum(lo, 0), np.minimum(hi, [self.w, self.h])
        if (hi <= lo).any():
            return
        m = np.zeros(((hi[1] - lo[1]) * k, (hi[0] - lo[0]) * k), np.uint8)
        cv2.fillPoly(m, [np.round((p - lo) * k * 16).astype(np.int32)], 255, cv2.LINE_8, 4)
        a = cv2.resize(m, (hi[0] - lo[0], hi[1] - lo[1]), interpolation=cv2.INTER_AREA).astype(np.float32)[..., None] / 255 * alpha
        roi = self.img[lo[1]:hi[1], lo[0]:hi[0]]
        roi[:] = np.clip(roi + (np.array(color, np.float32) * 255 - roi) * a + .5, 0, 255).astype(np.uint8)

    def line(self, a, b, width, color, alpha=1.0, dash=None):
        (ax, ay), (bx, by) = a, b
        n = math.hypot(bx - ax, by - ay)
        ux, uy = (bx - ax) / n, (by - ay) / n
        vx, vy = -uy * width / 2, ux * width / 2
        on, gap = dash or (n, 1)
        t = 0.0
        while t < n - 1e-6:
            e = min(t + on, n)
            p, q = (ax + ux * t, ay + uy * t), (ax + ux * e, ay + uy * e)
            self.poly([(p[0] + vx, p[1] + vy), (q[0] + vx, q[1] + vy), (q[0] - vx, q[1] - vy), (p[0] - vx, p[1] - vy)], color, alpha)
            t = e + gap

    def curve(self, pts, width, color, alpha=1.0):
        for a, b in zip(pts, pts[1:]):
            self.line(a, b, width, color, alpha)

    def rect(self, x0, y0, x1, y1, color, alpha=1.0):
        self.poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], color, alpha)

    def text(self, s, x, y, size, color, angle=0.0, alpha=1.0, stretch=1.0, weight=700):
        """路面上的字。angle：字的上方朝哪裡（0 是北），逆時針；stretch：沿著車行方向拉長"""
        k = int(size * self.S * 2)
        f = ImageFont.truetype(FONT, k)
        f.set_variation_by_axes([weight])
        l, t, r, b = f.getbbox(s)
        im = Image.new('L', (r - l + 8, b - t + 8))
        ImageDraw.Draw(im).text((4 - l, 4 - t), s, font=f, fill=255)
        im = im.resize((max(1, im.width // 2), max(1, int(im.height // 2 * stretch))), Image.LANCZOS).rotate(angle, expand=True, resample=Image.BICUBIC)
        m = np.asarray(im, np.float32)[..., None] / 255 * alpha
        px, py = round((x - X0) * self.S - m.shape[1] / 2), round((Y1 - y) * self.S - m.shape[0] / 2)
        roi = self.img[py:py + m.shape[0], px:px + m.shape[1]]
        roi[:] = np.clip(roi + (np.array(color, np.float32) * 255 - roi) * m + .5, 0, 255).astype(np.uint8)

    def crosswalk(self, x, y, length, along, width=3.4):
        """斑馬線。along='x'：人往東西走（穿過南北向的路），線條平行車行方向"""
        n = int(length // 1.0)
        for i in range(n):
            o = (i - (n - 1) / 2) * (length / n)
            if along == 'x':
                self.rect(x + o - .27, y - width / 2, x + o + .27, y + width / 2, PAINT, .95)
            else:
                self.rect(x - width / 2, y + o - .27, x + width / 2, y + o + .27, PAINT, .95)

    def arrow(self, x, y, angle, kind='straight', size=3.6):
        """車道箭頭，angle 0 朝北、逆時針"""
        shapes = {
            'straight': [[(-.14, -1), (.14, -1), (.14, .1), (.46, .1), (0, 1), (-.46, .1), (-.14, .1)]],
            'left': [[(.1, -1), (.38, -1), (.38, .35), (-.2, .35), (-.2, .72), (-.85, .12), (-.2, -.45), (-.2, -.08), (.1, -.08)]],
        }
        c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        for p in shapes[kind]:
            self.poly([(x + (a * c - b * s) * size / 2, y + (a * s + b * c) * size / 2) for a, b in p], PAINT, .92)

    # ---------- 整張地面 ----------
    def build(self):
        N = {m: self.noise(m, int(m * 10)) for m in (40, 14, 5, 1.8, .6)}
        nz = lambda m, x, y: self.at(N[m], x, y)  # noqa: E731
        cam = CAMPUS

        def lawn(x, y):
            t = .5 * nz(40, x, y) + .55 * nz(14, x, y) + .5 * nz(5, x, y)
            f = .5 * nz(1.8, x, y) + .8 * nz(.6, x, y)
            base = np.stack([.565 + .030 * t + .014 * f, .715 + .026 * t + .015 * f, .315 + .012 * t + .010 * f], -1)
            return base

        def woods(x, y):
            t = .6 * nz(14, x, y) + .8 * nz(5, x, y) + .8 * nz(1.8, x, y)
            return np.stack([.36 + .035 * t, .50 + .035 * t, .25 + .02 * t], -1)

        self.paint(lambda x, y: x * 0 - 9, woods)
        self.paint(lambda x, y: rect_sd(x, y, cam, 2), lawn)
        # 草地靠近鋪面的邊緣暗一點點，像剛修過
        near = lambda x, y: np.minimum(self.at(self.d_path, x, y), self.at(self.d_walk, x, y) - 2.7)  # noqa: E731
        self.paint(lambda x, y: np.maximum(near(x, y) - .45, rect_sd(x, y, cam, 2)), (.42, .58, .26), alpha=.55)

        # 步道和廣場：米色地磚，每 1.2 公尺一格，顏色深淺交錯
        def tiles(x, y, a=(.890, .815, .715), b=(.850, .765, .665), g=1.2, rot=False):
            u, v = ((x + y) * .7071, (x - y) * .7071) if rot else (x, y)
            i, j = np.floor(u / g), np.floor(v / g)
            h = np.sin(i * 12.9898 + j * 78.233) * 43758.5453
            t = (h - np.floor(h))[..., None]
            c = np.array(a, np.float32) * t + np.array(b, np.float32) * (1 - t)
            fu, fv = np.abs(u / g - i - .5), np.abs(v / g - j - .5)
            joint = np.clip((np.maximum(fu, fv) - .5) * g * self.S + 1.1, 0, 1)[..., None]
            return c * (1 - .10 * joint) * (1 + .02 * nz(5, x, y)[..., None])

        self.paint(lambda x, y: self.at(self.d_path, x, y) - .22, (.72, .66, .62))
        self.paint(lambda x, y: self.at(self.d_path, x, y), tiles)
        # 圖書館前的廣場用斜拼磚；噴水池廣場是同心圓
        self.paint(lambda x, y: rect_sd(x, y, (-65.4, 27.6, -56.4, 60.4), .4), lambda x, y: tiles(x, y, (.870, .720, .600), (.815, .655, .545), 1.5, True), (-66, 27, -55, 61))

        def circles(x, y):
            r = np.hypot(x - FOUNTAIN[0], y - FOUNTAIN[1])
            a = np.arctan2(y - FOUNTAIN[1], x - FOUNTAIN[0])
            k = np.floor(r / 1.35)
            n = np.maximum(6, np.round(k * 6.28 * 1.35 / 1.7))
            i = np.floor((a / 6.2832 + .5) * n + (k % 2) * .5)
            h = np.sin(i * 12.9898 + k * 78.233) * 43758.5453
            t = (h - np.floor(h))[..., None]
            c = np.where((k % 3 == 1)[..., None], np.array([.800, .600, .500], np.float32), np.array([.900, .815, .710], np.float32)) * (.95 + .07 * t)
            e = np.abs(r / 1.35 - k - .5)
            return c * (1 - .10 * np.clip((e - .5) * 1.35 * self.S + 1.1, 0, 1)[..., None])

        fx, fy = FOUNTAIN
        self.paint(lambda x, y: np.hypot(x - fx, y - fy) - 9.3, circles, (fx - 10, fy - 10, fx + 10, fy + 10))

        # 人行道：紅磚色和米色相間（校園側）、市區人行道灰米色
        def walk(x, y):
            return tiles(x, y, (.905, .850, .775), (.870, .805, .730), 1.0)

        d_all = lambda x, y: np.minimum(self.at(self.d_road, x, y), self.at(self.d_city, x, y))  # noqa: E731
        side = lambda x, y: np.maximum(np.minimum(self.at(self.d_walk, x, y) - 2.8, self.at(self.d_city, x, y) - 4.4), -d_all(x, y))  # noqa: E731
        self.paint(lambda x, y: side(x, y) - .2, (.66, .62, .62))
        self.paint(side, walk)
        # 路緣石
        self.paint(lambda x, y: d_all(x, y) - .34, (.945, .935, .930))
        self.paint(lambda x, y: np.abs(d_all(x, y) - .36) - .05, (.55, .52, .58), alpha=.7)

        # 柏油：校園路偏紫灰，輪子常壓的地方亮一點
        def asphalt(x, y):
            t = .5 * nz(14, x, y) + .5 * nz(5, x, y)
            f = .6 * nz(.6, x, y) + .3 * nz(1.8, x, y)
            return np.stack([.500 + .012 * t + .008 * f, .490 + .012 * t + .008 * f, .585 + .012 * t + .008 * f], -1)

        self.paint(d_all, asphalt)
        self.paint(lambda x, y: np.abs(d_all(x, y) + .18) - .18, (.40, .39, .49), alpha=.55)  # 水溝邊
        # 分隔島
        self.paint(lambda x, y: self.at(self.d_median, x, y), (.945, .935, .930), (-4, -142, 4, -92))
        self.paint(lambda x, y: self.at(self.d_median, x, y) + .32, lawn, (-4, -142, 4, -92))
        # 生態池
        box = (POND[0] - 24, POND[1] - 22, POND[0] + 24, POND[1] + 22)
        self.paint(lambda x, y: pond_sd(x, y) - 3.2 + .5 * nz(5, x, y), lawn, box, .9)
        self.paint(lambda x, y: pond_sd(x, y) - 1.0 + .2 * nz(1.8, x, y), (.74, .68, .54), box)

        def lake(x, y):
            k = np.clip(-pond_sd(x, y) / 6, 0, 1)[..., None]
            c = np.array([.47, .72, .66], np.float32) * (1 - k) + np.array([.24, .52, .60], np.float32) * k
            w = .5 * nz(5, x, y) + .5 * nz(1.8, x, y)
            r = (x * .643 + y * .766, x * -.766 + y * .643)  # 沿著畫面的橫向
            s = np.sin(r[1] * 2.1 + 1.3 * nz(5, x, y)) + .55 * nz(5, x, y) + .25 * nz(1.8, x, y)
            glint = np.clip((s - 1.15) / .5, 0, 1)[..., None] * .42
            return (c + .018 * w[..., None]) * (1 - glint) + np.array([.78, .92, .92], np.float32) * glint

        self.paint(pond_sd, lake, box)
        # 藥用植物園：碎石走道，苗床是深色的土
        g = GARDEN

        def gravel(x, y):
            k = .5 * nz(.6, x, y) + .4 * nz(1.8, x, y)
            return np.stack([.880 + .022 * k, .820 + .022 * k, .725 + .022 * k], -1)

        o = (g[0] - 2, g[1] - 2, g[2] + 2, g[3] + 2)
        self.paint(lambda x, y: rect_sd(x, y, g, 1.2) - .3, (.70, .58, .46), o)
        self.paint(lambda x, y: rect_sd(x, y, g, 1.2), gravel, o)
        for b in BEDS:
            self.paint(lambda x, y, b=b: rect_sd(x, y, b), lambda x, y: np.stack([.50 + .03 * nz(.6, x, y), .39 + .025 * nz(.6, x, y), .31 + .02 * nz(.6, x, y)], -1), (b[0] - 1, b[1] - 1, b[2] + 1, b[3] + 1))
        self.markings()
        self.sports(lawn, nz)

        def planks(x, y):
            i = np.floor(x / .42)
            h = np.sin(i * 12.9898) * 43758.5453
            t = (h - np.floor(h))[..., None]
            e = np.clip((np.abs(x / .42 - i - .5) - .5) * .42 * self.S + 1.0, 0, 1)[..., None]
            return (np.array([.760, .560, .400], np.float32) * (.92 + .14 * t)) * (1 - .22 * e)

        self.paint(lambda x, y: rect_sd(x, y, DECK, .3) - .25, (.50, .36, .28), (26, -134, 62, -115))
        self.paint(lambda x, y: rect_sd(x, y, DECK, .3), planks, (26, -134, 62, -115))
        return self.img

    def markings(self):
        L = self.line
        # 北側道路、環校道路：黃虛線；路口前斷開
        for a, b in [((-232, 82), (-75, 82)), ((-38, 82), (-17, 82)), ((65, 82), (104, 82))]:
            L(a, b, .22, YELLOW, .95, (2.4, 2.4))
        for x in (-50, 50):
            for a, b in {-50: [(70, 48), (40, 3), (-5, -42), (-50, -61)], 50: [(70, 60), (46, -4), (-12, -41), (-49, -61)]}[x]:
                L((x, a), (x, b), .22, YELLOW, .95, (2.4, 2.4))
        for c, a0, a1 in (((-30, -62), 184, 266), ((30, -62), 274, 356)):
            pts = arc(*c, 20, a0, a1, 30)
            for i in range(0, 30, 2):
                L(pts[i], pts[i + 1], .22, YELLOW, .95)
        for s in (-1, 1):
            L((s * 29, -82), (s * 18, -82), .22, YELLOW, .95, (2.4, 2.4))
            # 校門大道：車道邊線、停止線、箭頭
            L((s * 7.05, -100), (s * 7.05, -150), .16, PAINT, .8)
        L((2.7, -89.5), (7.2, -89.5), .45, PAINT, .95)
        L((-7.2, -155.6), (-.4, -155.6), .45, PAINT, .95)
        self.arrow(4.9, -99, 0)
        self.arrow(4.9, -128, 0)
        self.arrow(-4.9, -108, 180)
        self.arrow(-4.9, -148, 180)
        self.text('慢', -50 - 1.9, 62, 1.7, PAINT, 180, .9, 1.7)
        self.text('慢', 50 + 1.9, -30, 1.7, PAINT, 0, .9, 1.7)
        self.text('慢', 50 - 1.9, 26, 1.7, PAINT, 180, .9, 1.7)
        self.text('慢', -50 + 1.9, -22, 1.7, PAINT, 0, .9, 1.7)
        # 斑馬線
        for x, y in [(-50, 44), (-50, -1), (-50, -46), (50, -8), (50, -45)]:
            self.crosswalk(x, y, 8, 'x')
        for x, y in [(4.4, 82), (32, 82), (62, 82), (-72, 82), (-14.5, -82), (14.5, -82)]:
            self.crosswalk(x, y, 8, 'y')
        self.crosswalk(-4.9, -94, 4.8, 'x'), self.crosswalk(4.9, -94, 4.8, 'x')
        # 環校道路接北側道路：停止線
        L((50.1, 76.4), (53.7, 76.4), .4, PAINT, .95)
        L((-49.9, 76.4), (-46.3, 76.4), .4, PAINT, .95)
        # 市區道路：雙黃線、車道虛線、邊線、斑馬線、停止線、箭頭
        for o in (-.22, .22):
            for a, b in [((-232, -168 + o), (-13, -168 + o)), ((13, -168 + o), (108, -168 + o)), ((136, -168 + o), (232, -168 + o))]:
                L(a, b, .2, YELLOW)
            for a, b in [((122 + o, -246), (122 + o, -182)), ((122 + o, -154), (122 + o, 71)), ((122 + o, 93), (122 + o, 246))]:
                L(a, b, .2, YELLOW)
        for s in (-1, 1):
            y, x = -168 + s * 3.9, 122 + s * 3.9
            for a, b in [(-232, -13), (13, 106), (138, 232)]:
                L((a, y), (b, y), .18, PAINT, .95, (4, 6))
                L((a, -168 + s * 7.6), (b, -168 + s * 7.6), .16, PAINT, .85)
            for a, b in [(-246, -184), (-152, 70), (94, 246)]:
                L((x, a), (x, b), .18, PAINT, .95, (4, 6))
                L((122 + s * 7.6, a), (122 + s * 7.6, b), .16, PAINT, .85)
        self.crosswalk(109.5, -168, 16, 'y', 4), self.crosswalk(134.5, -168, 16, 'y', 4)
        self.crosswalk(122, -155.5, 16, 'x', 4), self.crosswalk(122, -180.5, 16, 'x', 4)
        self.crosswalk(0, -158.9, 15, 'x', 3), self.crosswalk(112.6, 82, 8, 'y', 3)
        L((106.4, -175.6), (106.4, -168.4), .5, PAINT), L((137.6, -167.6), (137.6, -160.4), .5, PAINT)
        L((114.4, -152.4), (121.6, -152.4), .5, PAINT), L((122.4, -183.6), (129.6, -183.6), .5, PAINT)
        for y in (-173.8, -170):
            self.arrow(100, y, -90)
            self.arrow(60, y, -90)
        for x in (116.2, 120):
            self.arrow(x, -146, 180)
        for x in (124, 127.8):
            self.arrow(x, -60, 0)
        # 人孔蓋、水溝蓋
        for x, y in [(-48.3, 68), (-51.8, 20), (-48.2, -14), (-51.6, -58), (48.2, 36), (51.8, -22), (48.3, -56), (-34, -80.4), (24, -83.6), (-90, 80.3), (-28, 83.6), (26, 80.4), (78, 83.7),
                     (-4.2, -126), (5.6, -108), (-70, -165.6), (-44, -171.8), (52, -164.6), (80, -171.6), (119.2, -90), (125.6, -76), (118.4, -18), (125.4, 40), (119, 64), (125, 130), (72, 45.4), (90, 60.6)]:
            self.poly([(x + a, y + b) for a, b in arc(0, 0, .46, 0, 360, 20)], (.62, .61, .68))
            self.poly([(x + a, y + b) for a, b in arc(0, 0, .36, 0, 360, 20)], (.42, .41, .50))
            for k in (-.16, 0, .16):
                self.line((x - .28, y + k), (x + .28, y + k), .05, (.60, .59, .66), .8)
        for x0, y0, x1, y1, n in [(-53.8, -56, -53.8, 74, 9), (53.8, -52, 53.8, 46, 7), (-226, 78.2, 100, 78.2, 20), (114.2, -140, 114.2, 64, 13), (-226, -160.2, -16, -160.2, 14)]:
            for i in range(n):
                x, y = x0 + (x1 - x0) * (i + .5) / n, y0 + (y1 - y0) * (i + .5) / n
                w, h = (.34, .9) if x0 == x1 else (.9, .34)
                self.rect(x - w / 2, y - h / 2, x + w / 2, y + h / 2, (.34, .33, .42), .9)
        # 停車場：兩排加中間背對背兩排，車道 6 公尺；靠近入口的兩格是身障車位
        for y0, y1 in ((37, 42), (48.4, 53.2), (53.2, 58), (64, 69)):
            n = 12
            for i in range(n + 1):
                x = 68 + i * 2.55
                L((x, y0), (x, y1), .15, PAINT, .95)
        L((68, 53.2), (98.6, 53.2), .15, PAINT, .95)
        for i in (0, 1):
            self.rect(68.15 + i * 2.55, 64.1, 70.4 + i * 2.55, 69, (.25, .48, .80), .9)
        self.arrow(83, 45.2, -90, size=2.8), self.arrow(83, 61, 90, size=2.8)
        # 救護車車道
        self.text('急診', 17, 97, 2.1, (.98, .86, .80), 0, .95, 1.5)
        for s in (-1, 1):
            L((17 + s * 3.1, 90), (17 + s * 3.1, 123), .2, (.90, .36, .32), .95)
        # 接送區箭頭
        self.arrow(-32, 95, 90, size=3)
        # 機車停車場：兩排直停的小格子，中間是車道
        for y0, y1 in ((-129.4, -127.2), (-117, -114.8)):
            for i in range(33):
                L((65 + i * 1.0, y0), (65 + i * 1.0, y1), .1, PAINT, .9)
            L((65, y1 if y0 < -120 else y0), (97, y1 if y0 < -120 else y0), .1, PAINT, .9)

    def sports(self, lawn, nz):
        t = TRACK
        cx, cy, R, inner = t['cx'], t['cy'], t['width'], t['width'] - t['band']
        box = (cx - 27, cy - 52, cx + 27, cy + 52)
        red = lambda x, y: np.stack([.870 + .012 * nz(5, x, y), .435 + .012 * nz(5, x, y), .345 + .010 * nz(1.8, x, y)], -1)  # noqa: E731
        self.paint(lambda x, y: track_sd(x, y) - R - .25, (.96, .95, .94), box)
        self.paint(lambda x, y: track_sd(x, y) - R, red, box)

        def pitch(x, y):
            k = np.floor((y - cy) / 5.0) % 2
            g = lawn(x, y)
            return g * np.where(k[..., None] == 0, 1.0, 1.07)

        self.paint(lambda x, y: track_sd(x, y) - inner - .12, (.96, .95, .94), box)
        self.paint(lambda x, y: track_sd(x, y) - inner + .12, pitch, box)
        for i in range(1, t['lanes']):
            r = inner + t['band'] * i / t['lanes']
            self.paint(lambda x, y, r=r: np.abs(track_sd(x, y) - r) - .07, PAINT, box, .95)
        # 起終點線、跑道編號（東側直道南端）、接力區標記
        half = t['half'] - t['width']
        self.line((cx + inner, cy + half - 6), (cx + R, cy + half - 6), .35, PAINT)
        self.line((cx - R, cy - half + 4), (cx - inner, cy - half + 4), .25, PAINT)
        for i in range(t['lanes']):
            x = cx + inner + t['band'] * (i + .5) / t['lanes']
            self.text(str(i + 1), x, cy + half - 8.2, .95, PAINT, 0, .95, 1.5)
            for k in range(3):
                self.poly([(x - .3, cy - 4 - k * 9), (x + .3, cy - 4 - k * 9), (x, cy - 3.2 - k * 9)], (1, .86, .45), .9)
        # 足球場（五人制大小）
        w, h, W = 12.2, 26, .16
        for a, b in [((-w, -h), (w, -h)), ((w, -h), (w, h)), ((w, h), (-w, h)), ((-w, h), (-w, -h)), ((-w, 0), (w, 0))]:
            self.line((cx + a[0], cy + a[1]), (cx + b[0], cy + b[1]), W, PAINT, .95)
        self.curve([(cx + x, cy + y) for x, y in arc(0, 0, 4.5, 0, 360, 48)], W, PAINT, .95)
        self.poly([(cx + x, cy + y) for x, y in arc(0, 0, .3, 0, 360, 12)], PAINT)
        for s in (-1, 1):
            for bw, bh in ((7.2, 7.5), (3.6, 2.8)):
                p = [(-bw, s * h), (-bw, s * (h - bh)), (bw, s * (h - bh)), (bw, s * h)]
                self.curve([(cx + x, cy + y) for x, y in p], W, PAINT, .95)
            self.poly([(cx + x, cy + s * (h - 5.6) + y) for x, y in arc(0, 0, .25, 0, 360, 10)], PAINT)
        # 跳遠：助跑道和沙坑
        self.paint(lambda x, y: rect_sd(x, y, PIT), red, (28, -5, 34, 36))
        self.line((29.6, -3), (29.6, 34), .12, PAINT, .9), self.line((31.7, -3), (31.7, 34), .12, PAINT, .9)
        self.line((29.5, 32), (31.8, 32), .3, PAINT)
        self.paint(lambda x, y: rect_sd(x, y, (28.8, 34, 32.5, 43), .2) - .25, (.93, .92, .90), (27, 32, 35, 45))
        self.paint(lambda x, y: rect_sd(x, y, (28.8, 34, 32.5, 43), .2), lambda x, y: np.stack([.925 + .02 * nz(.6, x, y), .835 + .02 * nz(.6, x, y), .640 + .02 * nz(.6, x, y)], -1), (27, 32, 35, 45))
        # 籃球場
        for bx, by in COURTS:
            b = (bx - 16, by - 9.3, bx + 16, by + 9.3)
            o = (b[0] - 1, b[1] - 1, b[2] + 1, b[3] + 1)
            self.paint(lambda x, y: rect_sd(x, y, b, .3) - .2, (.93, .92, .91), o)
            self.paint(lambda x, y: rect_sd(x, y, b, .3), lambda x, y: np.stack([.330 + .01 * nz(5, x, y), .600 + .01 * nz(5, x, y), .520 + .01 * nz(5, x, y)], -1), o)
            self.rect(bx - 14, by - 7.5, bx + 14, by + 7.5, (.300, .490, .680))
            for s in (-1, 1):
                self.rect(bx + s * 14, by - 2.45, bx + s * 8.2, by + 2.45, (.860, .520, .360))
            W = .14
            for p, q in [((-14, -7.5), (14, -7.5)), ((14, -7.5), (14, 7.5)), ((14, 7.5), (-14, 7.5)), ((-14, 7.5), (-14, -7.5)), ((0, -7.5), (0, 7.5))]:
                self.line((bx + p[0], by + p[1]), (bx + q[0], by + q[1]), W, PAINT)
            self.curve([(bx + x, by + y) for x, y in arc(0, 0, 1.8, 0, 360, 32)], W, PAINT)
            for s in (-1, 1):
                self.curve([(bx + s * 14, by - 2.45), (bx + s * 8.2, by - 2.45), (bx + s * 8.2, by + 2.45), (bx + s * 14, by + 2.45)], W, PAINT)
                self.curve([(bx + s * 8.2 - s * x, by + y) for x, y in arc(0, 0, 1.8, -90, 90, 20)], W, PAINT)
                hoop = bx + s * 12.4
                a = math.degrees(math.asin(6.6 / 6.75))
                self.curve([(bx + s * 14, by - 6.6)] + [(hoop - s * x, by + y) for x, y in arc(0, 0, 6.75, -a, a, 30)] + [(bx + s * 14, by + 6.6)], W, PAINT)
        # 游泳池：池邊磁磚、水道
        o = (POOL[0] - 1, POOL[1] - 1, POOL[2] + 1, POOL[3] + 1)
        self.paint(lambda x, y: rect_sd(x, y, POOL, .5) - .2, (.66, .62, .62), o)

        def deck(x, y):
            i, j = np.floor(x / .9), np.floor(y / .9)
            h = np.sin(i * 12.9898 + j * 78.233) * 43758.5453
            return np.array([.900, .905, .885], np.float32) * (.96 + .06 * (h - np.floor(h)))[..., None]

        self.paint(lambda x, y: rect_sd(x, y, POOL, .5), deck, o)
        self.paint(lambda x, y: rect_sd(x, y, WATER, .2) - .55, (.97, .97, .96), o)
        self.paint(lambda x, y: rect_sd(x, y, WATER, .2) - .12, (.20, .46, .66), o)

        def water(x, y):
            k = .5 * nz(1.8, x, y) + .5 * nz(.6, x, y)
            c = np.stack([.330 + .03 * k, .740 + .025 * k, .860 + .015 * k], -1)
            spark = (np.sin(x * 2.1 + 2 * nz(1.8, x, y)) * np.sin(y * 2.9 + 2 * nz(5, x, y)) > .82)[..., None]
            return np.where(spark, np.array([.72, .93, .97], np.float32), c)

        self.paint(lambda x, y: rect_sd(x, y, WATER, .1), water, o)
        n = 5
        for i in range(n):
            y = WATER[1] + (WATER[3] - WATER[1]) * (i + .5) / n
            self.line((WATER[0] + 2, y), (WATER[2] - 2, y), .3, (.16, .42, .66), .75)
        for i in range(1, n):
            y = WATER[1] + (WATER[3] - WATER[1]) * i / n
            self.line((WATER[0], y), (WATER[2], y), .16, (.95, .97, .98), .95)
            self.line((WATER[0], y), (WATER[2], y), .18, (.93, .38, .34), .95, (1.2, 1.2))

    # ---------- 種樹 ----------
    def clearance(self):
        """每個點離最近的路、廣場、建築多遠（公尺），給種樹用"""
        x, y = self.grid(self.RES)
        d = np.minimum.reduce([self.d_road, self.d_city - 4.4, self.d_walk - 2.8, self.d_path, track_sd(x, y) - TRACK['width'] - 3.8])
        d = np.minimum(d, pond_sd(x, y) - 2.5)
        d = np.minimum(d, np.hypot(x - PAVILION[0], y - PAVILION[1]) - 4.5)
        d = np.minimum(d, rect_sd(x, y, (GARDEN[0] - 1, GARDEN[1] - 9, GARDEN[2] + 8, GARDEN[3] + 1)))  # 東南邊多留一點，不被樹擋住
        for r in [*BUILDINGS.values(), DECK, POOL, (-34, -73.5, 34, -53.5), (28, -4, 33.5, 44), LOT, SLOT]:
            d = np.minimum(d, rect_sd(x, y, r))
        return d

    def trees(self):
        """回傳 [(x, y, 樹冠半徑, 高, 種類)]。種類：0 闊葉、1 深綠、2 偏黃、3 椰子、4 柏樹、5 開花"""
        rng = np.random.default_rng(11)
        clear = self.clearance()
        free = lambda x, y: float(self.at(clear, np.array([[x]], np.float32), np.array([[y]], np.float32))[0, 0])  # noqa: E731
        out = []
        cells = {}  # 10 公尺一格，只和附近九格的樹比距離

        def ok(x, y, r):
            i, j = int(x // 10), int(y // 10)
            return all((x - t[0]) ** 2 + (y - t[1]) ** 2 > (r + t[2]) ** 2 * .72 for a in (-1, 0, 1) for b in (-1, 0, 1) for t in cells.get((i + a, j + b), ()))

        def add(x, y, r, h, kind):
            out.append((x, y, r, h, kind))
            cells.setdefault((int(x // 10), int(y // 10)), []).append(out[-1])

        # 椰林大道：兩側人行道外緣各一排
        for y in np.arange(-146, -97, 8.0):
            for s in (-1, 1):
                add(s * 12.4, y, 2.4, 13.0, 3)
        for y in (-103, -112, -121, -130):
            add(0, y, 2.1, 11.5, 3)
        # 行道樹：環校道路外側和操場側，離路口、斑馬線、入口都留空
        gaps_w, gaps_e = [44, -1, -46], [-8, -45, 53]
        for x, gaps in ((-57.9, gaps_w), (-42.0, gaps_w), (57.9, gaps_e), (42.0, gaps_e)):
            for y in np.arange(-58, 72, 8.6):
                if min(abs(y - g) for g in gaps) < 5.2 or (x < -50 and 25 < y < 63) or (x == -42.0 and -38 < y < 41):
                    continue
                add(x, y, 2.9 + rng.uniform(-.2, .3), 7.4 + rng.uniform(-.5, .6), 0)
        for x in np.arange(-34, 35, 8.6):
            if abs(x) > 15:
                add(x, -90.6, 2.9, 7.4, 0)
        for x in [*np.arange(-104, -69, 8.6), *np.arange(68, 103, 8.6)]:
            add(x, 90.4, 2.9, 7.6, 0)
        for x in np.arange(-38, 40, 9.2):
            if abs(x) > 5:
                add(x, 73.6, 2.8, 7.2, 0)
        # 市區道路的行道樹
        for x in np.arange(-226, 104, 10.0):
            if abs(x) > 17 and not 40 < x < 50 and not -38 < x < -11:
                add(x, -157.6, 2.9, 7.8, 1)
            add(x, -178.4, 2.9, 7.8, 1)
        for y in np.arange(-148, 240, 10.0):
            if abs(y - 82) > 13:
                add(111.6, y, 2.9, 7.8, 1)
            add(132.4, y, 2.9, 7.8, 1)
        out[:] = [t for t in out if t[4] == 3 or float(self.at(np.minimum(self.d_road, self.d_city), np.array([[t[0]]], np.float32), np.array([[t[1]]], np.float32))[0, 0]) > 1.0]
        street = len(out)
        cells.clear()
        for t in out:
            cells.setdefault((int(t[0] // 10), int(t[1] // 10)), []).append(t)
        # 校園裡的草地：隨機種，離鋪面夠遠才種
        for _ in range(5200):
            x, y = rng.uniform(CAMPUS[0] + 2, CAMPUS[2] - 2), rng.uniform(CAMPUS[1] + 3, CAMPUS[3] - 2)
            r = rng.uniform(2.3, 3.9)
            if free(x, y) < r * .62 + .5 or not ok(x, y, r):
                continue
            # 相機在東南邊：入口、操場前面的樹種矮一點，不擋視線
            low = (x > 60 and -30 < y < -12) or (24 < x < 46 and -50 < y < 54) or (-70 < x < -20 and -150 < y < -137) or (x > 60 and y < -98) or (-60 < x < 4 and y < 100 and y > 86)
            kind = rng.choice([0, 1, 2, 5], p=[.50, .33, .09, .08])
            if low:
                r = min(r, 2.5)
                if rng.uniform() < .45:
                    continue
            add(x, y, r, r * rng.uniform(2.1, 2.6), kind)
        # 外面的樹林
        patch = self.noise(34, 77)
        for _ in range(33000):
            x, y = rng.uniform(X0, X1), rng.uniform(Y0, Y1)
            if CAMPUS[0] - 1 < x < CAMPUS[2] + 1 and CAMPUS[1] - 1 < y < CAMPUS[3] + 1:
                continue
            r = rng.uniform(2.8, 5.6)
            if free(x, y) < r * .7 + .4 or not ok(x, y, r * .86):
                continue
            t = float(self.at(patch, np.array([[x]], np.float32), np.array([[y]], np.float32))[0, 0]) + rng.normal(0, .35)
            kind = 4 if t < -1.15 else 1 if t < -.45 else 6 if t < .75 else 7 if t < 1.5 else 0
            add(x, y, r, r * rng.uniform(1.9, 2.6), kind)
        return out, street


PAINT = (.965, .965, .955)
YELLOW = (.965, .760, .300)

if __name__ == '__main__':
    import sys
    import time
    t0 = time.time()
    g = Ground(int(sys.argv[2]) if len(sys.argv) > 2 else 6)
    img = g.build().copy()
    trees, street = g.trees()
    print(f'地面 {img.shape}，{len(trees)} 棵樹（行道樹 {street}），{time.time() - t0:.1f} 秒')
    S = g.S
    P = lambda x, y: (int((x - X0) * S), int((Y1 - y) * S))  # noqa: E731
    for name, (a, b, c, d) in BUILDINGS.items():
        cv2.rectangle(img, P(a, d), P(c, b), (235, 225, 235), -1)
        cv2.rectangle(img, P(a, d), P(c, b), (90, 60, 110), 2)
        cv2.putText(img, name, P(a + 1, (b + d) / 2), cv2.FONT_HERSHEY_SIMPLEX, S / 13, (60, 30, 80), 1, cv2.LINE_AA)
    for x, y, r, h, k in trees:
        c = [(70, 130, 60), (40, 100, 60), (150, 170, 50), (100, 170, 90), (30, 80, 60), (235, 150, 170)][k]
        cv2.circle(img, P(x, y), int(r * S), c, max(1, S // 5), cv2.LINE_AA)
    Image.fromarray(img).save(sys.argv[1])
