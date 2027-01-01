"""校園裡的人：走路、跑步、坐著、站著聊天的小人偶。圖上只有十來個像素高，形狀簡單、比例正確就好。

人走在步道、人行道和斑馬線上，跑者在跑道裡逆時針跑，坐著的人對齊椅子。位置都照 plan.py。
"""
import math

import plan
from mesh import beam

FAINT = 9_000_000  # 物件編號從這裡開始的，描線畫淡一點（人很小，照一般的描線會整個變黑）
SKIN = [(.96, .80, .69), (.93, .75, .63), (.97, .83, .73)]
HAIR = [(.17, .14, .17), (.22, .17, .17), (.29, .20, .17), (.14, .13, .18), (.38, .26, .20)]
TOPS = [(.97, .97, .96), (.97, .97, .96), (.92, .36, .34), (.26, .42, .70), (.44, .70, .88), (.98, .80, .36), (.48, .76, .62), (.97, .66, .72), (.62, .54, .82), (.33, .36, .44), (.96, .58, .34)]
PANTS = [(.24, .30, .46), (.30, .32, .40), (.76, .68, .56), (.22, .22, .28), (.52, .60, .72)]
WHITE = (.985, .985, .98)


def person(m, rng, x, y, a, pose='walk', z=0.0, top=None, pants=None, hair=None, coat=False, bag=None, long=None, s=1.1):
    """身高約 1.7 公尺乘上 s，面向 +y 再轉 a 度"""
    pick = lambda k: k[rng.integers(len(k))]  # noqa: E731
    top, pants, hair, skin = top or pick(TOPS), pants or pick(PANTS), hair or pick(HAIR), pick(SKIN)
    long = rng.uniform() < .5 if long is None else long
    keep, m.obj = m.obj, FAINT + m.obj
    m.new()
    with m.at(x, y, z, a, s):
        if pose == 'sit':
            hip, lean = .47, 0.0
            for u in (-.10, .10):
                beam(m, (u, .02, hip + .05), (u, .44, hip + .03), .075, pants), beam(m, (u, .44, hip + .03), (u, .46, .06), .06, pants)
                m.box(u - .06, .40, 0, u + .06, .64, .08, (.94, .94, .94))
        else:
            hip = .86
            f, lean = {'walk': (.25, .03), 'run': (.42, .12), 'stand': (.02, 0.0)}[pose]
            for u, k in ((-.10, 1), (.10, -1)):
                fy, fz = f * k, (.22 if pose == 'run' and k < 0 else .05)
                knee = (u, fy * .45 + (.10 if f > .1 else 0), .46)
                beam(m, (u, 0, hip), knee, .08, pants), beam(m, knee, (u, fy, fz), .065, skin if pose == 'run' else pants)
                m.box(u - .06, fy - .09, fz - .05, u + .06, fy + .17, fz + .04, (.95, .95, .95))
        t = hip + .54
        c = WHITE if coat else top
        lo = hip - (.34 if coat and pose != 'sit' else .04)
        w = .20
        quad = [(-w, -.12), (w, -.12), (w, .12), (-w, .12)]
        m.prism([(u, v) for u, v in quad], lo, hip + .12, c)
        m.prism([(u * 1.08, v + lean * .5) for u, v in quad], hip + .12, t, c)
        for u, k in ((-.26, -1), (.26, 1)):  # 手臂，和腳反向擺動
            sh = (u, lean, t - .06)
            if pose == 'run':
                el = (u * 1.1, lean - .16 * k, t - .30)
                beam(m, sh, el, .055, c), beam(m, el, (u * .95, lean - .16 * k + .24, t - .22), .045, skin)
            elif pose == 'sit':
                beam(m, sh, (u, lean + .22, t - .32), .055, c), beam(m, (u, lean + .22, t - .32), (u * .5, lean + .40, t - .28), .045, skin)
            else:
                beam(m, sh, (u * 1.12, lean - f * .7 * k, hip + .06), .055, c), beam(m, (u * 1.12, lean - f * .7 * k, hip + .06), (u * 1.12, lean - f * .85 * k, hip - .06), .045, skin)
        if bag:
            m.box(-.16, lean - .34, hip + .12, .16, lean - .12, t - .04, bag)
        hz = t + .20
        m.cyl(0, lean, t - .02, t + .10, .06, c=skin, n=6)
        m.cyl(0, lean + .02, hz - .13, hz, .08, .145, c=skin, n=10)
        m.dome(0, lean + .02, hz, .145, .15, skin, 10, 3)
        m.dome(0, lean - .025, hz - .01, .175, .19, hair, 10, 4)
        m.box(-.14, lean - .19, hz - (.34 if long else .10), .14, lean - .06, hz + .04, hair)
    m.obj = keep
    m.new()


def on_road(x, y):
    """是不是站在車道上（步道的端點會伸進路裡一點，人不能跟著站出去）"""
    for _, pts, hw, _ in plan.ROADS:
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            dx, dy = bx - ax, by - ay
            u = min(1.0, max(0.0, ((x - ax) * dx + (y - ay) * dy) / max(1e-9, dx * dx + dy * dy)))  # 圓弧接直線的地方有重複的點
            if math.hypot(x - ax - dx * u, y - ay - dy * u) < hw + .55:
                return True
    return False


def along(pts, t):
    """折線上走了 t 公尺的位置和方向（方向是面向 +y 再逆時針轉幾度）"""
    for a, b in zip(pts, pts[1:]):
        n = math.hypot(b[0] - a[0], b[1] - a[1])
        if t <= n or b is pts[-1]:
            u = min(1.0, t / max(n, 1e-6))
            return a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, math.degrees(math.atan2(-(b[0] - a[0]), b[1] - a[1]))
        t -= n


def stroll(m, rng, pts, every, half, coats=0.0, skip=lambda x, y: False):
    """沿著一條步道隨機放人，平均 every 公尺一組，有時候兩個人並肩走"""
    L = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:]))
    t = rng.uniform(.3, 1.2) * every * .5
    while t < L - 1:
        x, y, d = along(pts, t)
        back = rng.uniform() < .5
        side = (1 if back else -1) * half * rng.uniform(.25, .6)  # 靠右走
        nx, ny = math.cos(math.radians(d)), math.sin(math.radians(d))
        pair = rng.uniform() < .38 and half > 1.2
        for k in range(2 if pair else 1):
            o = side + k * (.72 if side < 0 else -.72)
            px, py = x - nx * o, y - ny * o
            if not skip(px, py) and not on_road(px, py):
                coat = rng.uniform() < coats
                bag = [(.25, .30, .42), (.86, .40, .34), (.94, .78, .42), (.40, .60, .58)][rng.integers(4)] if not coat and rng.uniform() < .5 else None
                person(m, rng, px, py, d + (180 if back else 0) + rng.uniform(-8, 8), 'walk', coat=coat, bag=bag)
        t += every * rng.uniform(.5, 1.6)


def group(m, rng, x, y, n, r=.75, z=0.0, coats=0.0, pose='stand'):
    """站著聊天的一小群，面對中間"""
    a0 = rng.uniform(0, 360)
    for i in range(n):
        a = a0 + 360 * i / n + rng.uniform(-14, 14)
        person(m, rng, x + r * math.cos(math.radians(a)), y + r * math.sin(math.radians(a)), a + 90, pose, z, coat=rng.uniform() < coats)


def ball(m, x, y, z, r, c):
    keep, m.obj = m.obj, FAINT + m.obj
    m.new()
    m.dome(x, y, z + r, r, r, c, 10, 4), m.cyl(x, y, z, z + r, r * .3, r, c=c, n=10)
    m.obj = keep
    m.new()


def people(m, rng):
    t = plan.TRACK
    # 步道
    for pts, hw in plan.PATHS:
        x0, y0 = pts[0]
        wood = x0 < -84 or (x0, y0) == (-62, -131)
        stroll(m, rng, pts, 26 if wood else 11, hw, .35 if y0 > 80 else .05)
    # 環校道路和北側道路的人行道（離路緣一公尺半，閃開路燈）
    for x in (-50, 50):
        for s in (-1, 1):
            stroll(m, rng, [(x + s * 5.8, -58), (x + s * 5.8, 72)], 17, .8, .06, lambda px, py: px > 50 and 49 < py < 57)
    stroll(m, rng, [(-28, -76.3), (28, -76.3)], 15, .8)
    stroll(m, rng, [(-34, 76.2), (44, 76.2)], 15, .8), stroll(m, rng, [(60, 87.8), (102, 87.8)], 16, .8, .3), stroll(m, rng, [(-104, 87.8), (-66, 87.8)], 18, .8)
    for s in (-1, 1):  # 椰林大道
        stroll(m, rng, [(s * 9.6, -148), (s * 9.6, -94)], 9, .7)
    # 市區道路的人行道
    gate = lambda x, y: abs(x) < 17  # noqa: E731
    stroll(m, rng, [(-100, -156.5), (100, -156.5)], 16, .9, 0, gate)
    stroll(m, rng, [(110.5, -146), (110.5, 70)], 20, .9, 0, lambda x, y: abs(y + 122) < 8)
    stroll(m, rng, [(-90, -179.3), (100, -179.3)], 26, .8), stroll(m, rng, [(133.4, -140), (133.4, 150)], 30, .8)
    # 斑馬線
    for x, y, a in ((-3.2, -158.3, 90), (2.8, -159.4, -90), (-48.6, 44.5, 90), (-51.7, -1.4, -90), (-50.6, -.5, -90), (48.5, -7.4, 90), (4.9, 83.2, 0), (3.9, 80.4, 180), (31.6, 81.0, 0), (62.5, 83.1, 180),
                    (-14.2, -83.0, 0), (14.0, -81.2, 180), (14.8, -83.6, 180), (5.6, -94.4, 90), (109.0, -165, 0), (121.0, -155.1, -90)):
        person(m, rng, x, y, a + rng.uniform(-6, 6), 'walk', bag=(.25, .30, .42) if rng.uniform() < .4 else None)
    # 廣場、門口
    for x, y, n, w in ((-60.5, 52, 3, 0), (-60, 35, 2, 0), (-25, 99.6, 3, 1), (-12, 99.4, 2, .5), (-56, 99.6, 2, 0), (58, 100.2, 3, 1), (71, -8.5, 3, 0), (82, -5.5, 2, 0), (-36, -134.5, 3, 0), (-58, -133, 2, .5),
                       (-74.5, 3.6, 2, 0), (70, -95.3, 2, 0), (90, -95.6, 3, 0), (-61, -46.5, 2, 1)):
        group(m, rng, x, y, n, coats=w)
    # 醫院門口：推輪椅
    for x, y, a in ((-15.5, 97.6, 80),):
        person(m, rng, x, y, a, 'walk', coat=True)
        c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
        px, py = x - s * .95, y + c * .95
        person(m, rng, px, py, a, 'sit', .12, top=(.62, .80, .88), pants=(.62, .80, .88))
        with m.at(px, py, 0, a):
            m.new()
            for u in (-.3, .3):
                for k in range(10):
                    p, q = 6.2832 * k / 10, 6.2832 * (k + 1) / 10
                    beam(m, (u, .32 * math.cos(p) - .05, .34 + .32 * math.sin(p)), (u, .32 * math.cos(q) - .05, .34 + .32 * math.sin(q)), .03, (.30, .32, .38))
            m.box(-.27, -.30, .55, .27, -.24, 1.05, (.28, .44, .62))
    # 長椅和噴水池
    for i, n in ((0, 2), (2, 1), (3, 2), (5, 1)):
        d = i * 60 + 30
        fx, fy = plan.FOUNTAIN
        for k in range(n):
            o = (k - (n - 1) / 2) * .8
            bx, by = fx + 7.95 * math.cos(math.radians(d)), fy + 7.95 * math.sin(math.radians(d))
            person(m, rng, bx - o * math.sin(math.radians(d)), by + o * math.cos(math.radians(d)), d + 90, 'sit')
    # 跑道：逆時針跑，東側直道往北、西側往南
    inner, lane, straight = t['width'] - t['band'], t['band'] / t['lanes'], t['half'] - t['width']
    lap = lambda r: 4 * straight + 2 * math.pi * r  # noqa: E731
    for k, u in ((0, .03), (0, .055), (1, .21), (2, .40), (0, .47), (3, .63), (1, .78), (4, .135), (0, .90), (2, .93)):
        r = inner + lane * (k + .5)
        d = u * lap(r)
        if d < 2 * straight:
            x, y, a = r, -straight + d, 0
        elif d < 2 * straight + math.pi * r:
            w = (d - 2 * straight) / r
            x, y, a = r * math.cos(w), straight + r * math.sin(w), math.degrees(w)
        elif d < 4 * straight + math.pi * r:
            x, y, a = -r, straight - (d - 2 * straight - math.pi * r), 180
        else:
            w = math.pi + (d - 4 * straight - math.pi * r) / r
            x, y, a = r * math.cos(w), -straight + r * math.sin(w), math.degrees(w)
        person(m, rng, t['cx'] + x, t['cy'] + y, a, 'run', pants=(.22, .24, .32))
    # 足球：紅藍兩隊
    cy = t['cy']
    for x, y, a, k in ((1.5, 9, 20, 0), (-4, 13, -50, 1), (5.5, 15, 60, 1), (-7, 4, -20, 0), (7, 2, 15, 0), (-1.5, 18.5, 170, 1), (8.5, 10.5, 80, 1), (-9, 15.5, -80, 0), (0, -9, 0, 0), (3.4, 6.2, 10, 1)):
        person(m, rng, x, cy + y, a, 'run', top=((.90, .32, .30), (.28, .46, .80))[k], pants=((.97, .97, .96), (.22, .30, .50))[k])
    person(m, rng, 0, cy + 24.6, 180, 'stand', top=(.98, .82, .30), pants=(.24, .26, .32)), person(m, rng, .6, cy - 24.4, 0, 'stand', top=(.42, .78, .60), pants=(.24, .26, .32))
    ball(m, 2.3, cy + 10.4, 0, .17, (.98, .98, .98))
    # 籃球
    (ax, ay), (bx, by) = plan.COURTS
    for x, y, a, k in ((ax - 8.6, ay + .4, 90, 0), (ax - 10.3, ay - 1.2, -60, 1), (ax - 7.0, ay + 3.4, 110, 0), (ax - 9.4, ay + 2.8, -140, 1), (ax - 6.6, ay - 3.2, 70, 0), (ax - 8.0, ay - 2.2, -100, 1),
                       (bx + 8.2, by - .6, -90, 0), (bx + 9.9, by + 1.2, 70, 1), (bx + 6.8, by + 3.0, -110, 0), (bx + 7.6, by - 3.6, -70, 1)):
        person(m, rng, x, y, a, 'run' if k == 0 else 'stand', top=((.96, .96, .95), (.94, .48, .32))[k], pants=(.24, .26, .34))
    ball(m, ax - 9.1, ay + .5, .75, .16, (.93, .50, .24)), ball(m, bx + 8.7, by - .5, .75, .16, (.93, .50, .24))
    # 看台的觀眾（坐在椅面上）
    for y0, y1, n in ((-35, -8.5, 15), (14.5, 41, 13)):
        used = set()
        for _ in range(n):
            k, i = int(rng.integers(1, 6)), int(rng.integers(1, int((y1 - y0 - .8) / .62) - 1))
            y = y0 + .5 + i * .62
            if abs(y - (y0 + y1) / 2) < .9 or (k, i) in used:
                continue
            used.add((k, i))
            person(m, rng, -28.6 - (k + .5) * 8.6 / 7, y + .23, -90, 'sit', .55 + k * .48 - .24, s=1.0)
    # 咖啡廳平台、屋頂、宿舍前的桌子：坐在椅子上，面向桌子
    for x, y, z, n in ((32, -121, .12, 2), (37.5, -124.5, .12, 2), (50, -122, .12, 3), (54.5, -127.5, .12, 2), (32.5, -129, .12, 1), (44, -113.6, 7.65, 2), (51.6, -113, 7.65, 1), (66, -104, 0, 2), (62, -110, 0, 1)):
        a0 = rng.uniform(0, 360)
        for i in range(n):
            a = a0 + i * 360 / max(n, 2) + rng.uniform(-10, 10)
            person(m, rng, x + .98 * math.cos(math.radians(a)), y + .98 * math.sin(math.radians(a)), a + 90, 'sit', z, s=1.0)
    person(m, rng, 46.4, -119.4, 200, 'walk', .12, top=WHITE, pants=(.20, .32, .30)), person(m, rng, 45.2, -130.5, 10, 'walk', .12)
    # 泳池：只露出戴泳帽的頭和手臂，後面一道水花
    w = plan.WATER
    for lane_, u, s, c in ((0, .30, 1, (.94, .36, .34)), (1, .72, -1, (.98, .82, .34)), (3, .45, 1, (.98, .98, .98)), (4, .82, -1, (.30, .44, .74))):
        x, y = w[0] + (w[2] - w[0]) * u, w[1] + (w[3] - w[1]) * (lane_ + .5) / 5
        keep, m.obj = m.obj, FAINT + m.obj
        m.new()
        m.dome(x, y, .02, .19, .2, c, 10, 3)
        beam(m, (x + s * .1, y + .2, .05), (x + s * .75, y + .14, .12), .06, SKIN[0]), beam(m, (x - s * .1, y - .2, .03), (x - s * .5, y - .26, .05), .06, SKIN[0])
        for k in range(5):
            m.box(x - s * (.5 + k * .34), y - .1 - k * .03, .01, x - s * (.7 + k * .34), y + .1 + k * .03, .03, (.93, .98, .99))
        m.obj = keep
        m.new()
    person(m, rng, w[2] + 2.4, w[3] - 2, 90, 'stand', top=(.95, .36, .32), pants=(.95, .36, .32)), group(m, rng, 72.5, -37.8, 2, .5)
    # 公車站、停車場、生態池
    for x in (71.4, 74.9, 76.1):
        person(m, rng, x, -158.2, 180 + rng.uniform(-20, 20), 'stand')
    person(m, rng, 73.1, -157.6, 180, 'sit')
    for x, y, a in ((75.5, 60.4, 85), (90, 46.3, -80), (94.6, 61.2, 100)):
        person(m, rng, x, y, a, 'walk')
    px, py = plan.PAVILION
    group(m, rng, px + .3, py - .4, 3, .9, .4), person(m, rng, -125.2, 19.2, 75, 'stand', .42)
    # 藥用植物園：老師帶著學生認藥草
    g = plan.GARDEN
    gx, gy = (g[0] + g[2]) / 2, (g[1] + g[3]) / 2
    person(m, rng, gx + 1.2, gy + .2, 90, 'stand', coat=True)
    for k in range(5):
        person(m, rng, gx - .9 - .45 * (k % 2), gy - 1.3 + k * .66, -90 + rng.uniform(-12, 12), 'stand')
