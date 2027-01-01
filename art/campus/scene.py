"""校園裡立體的東西：七個地點的建築、宿舍、行政大樓、看台、校門、車、路燈、樹。位置照 plan.py。"""
import math

import numpy as np
from PIL import Image, ImageDraw

import people
import plan
from mesh import (BRICK, CLOTH, GLASS, METAL, PAINT, TEX, TILE, WARM, WATER, Mesh, Side, arched, beam, forest, grid, hedge, hip,
                  parapet, window)

WHITE, CREAM = (.955, .950, .940), (.965, .925, .840)
STEEL, DARK = (.80, .84, .88), (.30, .31, .38)
ROOF_GREEN, ROOF_GREY = (.56, .68, .58), (.74, .74, .77)
WOOD = (.66, .45, .31)


# ---------- 屋頂和路上的小東西 ----------
def ac(m, x, y, z, a=0, s=1.0):
    with m.at(x, y, z, a, s):
        m.new()
        m.box(-1, -.6, .15, 1, .6, 1.35, (.88, .88, .87))
        m.new()
        for u in (-.5, .5):
            m.cyl(u, 0, 1.35, 1.42, .42, c=(.36, .38, .44), n=12)
        m.box(-.9, -.63, .35, .9, -.6, 1.15, (.60, .62, .66))


def tank(m, x, y, z, r=1.0, h=2.0):
    """屋頂的不鏽鋼水塔"""
    m.new()
    for a in (45, 135, 225, 315):
        u, v = r * .75 * math.cos(math.radians(a)), r * .75 * math.sin(math.radians(a))
        m.box(x + u - .07, y + v - .07, z, x + u + .07, y + v + .07, z + .8, (.55, .57, .62))
    m.new()
    m.cyl(x, y, z + .8, z + .8 + h, r, c=STEEL, n=18, mat=METAL)
    m.cyl(x, y, z + .8 + h, z + 1.25 + h, r, r * .3, c=(.88, .91, .94), n=18, mat=METAL)
    m.new()
    for k in (.3, .65):
        m.cyl(x, y, z + .8 + h * k, z + .9 + h * k, r + .04, c=(.66, .70, .76), n=18)


def stairhouse(m, x0, y0, x1, y1, z, h=2.9, wall=WHITE):
    m.new()
    m.box(x0, y0, z, x1, y1, z + h, wall)
    m.new()
    m.box(x0 - .25, y0 - .25, z + h, x1 + .25, y1 + .25, z + h + .22, (.90, .90, .90), ROOF_GREY)
    s = Side(m, 'S', y0)
    m.new()
    u = (x0 + x1) / 2
    s.box(u - .55, u + .55, z, z + 2.1, 0, .06, (.46, .58, .66))


def solar(m, x, y, z, nx, ny, w=1.1, d=2.0):
    """朝南斜放的太陽能板"""
    for j in range(ny):
        for i in range(nx):
            m.new()
            a, b = x + i * (w + .08), y + j * (d + 1.0)
            m.quad((a, b, z + .35), (a + w, b, z + .35), (a + w, b + d, z + 1.25), (a, b + d, z + 1.25), (.20, .30, .52), GLASS)
            m.box(a, b + d - .08, z, a + .08, b + d, z + 1.2, (.7, .72, .75))


def bench(m, x, y, a=0):
    with m.at(x, y, 0, a):
        m.new()
        for k in range(3):
            m.box(-.9, -.25 + k * .17, .42, .9, -.12 + k * .17, .48, WOOD)
        m.box(-.9, .30, .62, .9, .35, .92, WOOD)
        m.new()
        for u in (-.7, .7):
            m.box(u - .05, -.2, 0, u + .05, .33, .42, DARK)


def lamp(m, x, y, a=0, h=5.6, arm=1.5):
    """路燈，a 是燈臂伸的方向"""
    with m.at(x, y, 0, a):
        m.new()
        m.cyl(0, 0, 0, .5, .16, c=(.34, .38, .46), n=8)
        m.cyl(0, 0, .5, h, .075, .06, c=(.40, .44, .52), n=8)
        beam(m, (0, 0, h), (arm, 0, h + .35), .05, (.40, .44, .52))
        m.new()
        m.box(arm - .15, -.16, h + .27, arm + .55, .16, h + .42, (.93, .93, .88))


def car(m, x, y, a, c, taxi=False, roof=None):
    """小客車，車頭朝 +y"""
    top, side = [(-1.35, 1.02), (-.95, 1.42), (.45, 1.44), (1.15, 1.0)], [(-2.2, .30), (-2.26, .78), (-2.1, .98), (-1.35, 1.02), (1.15, 1.0), (2.05, .84), (2.26, .62), (2.22, .30)]
    w, r = .90, .74
    with m.at(x, y, 0, a):
        m.new()
        n = len(side)
        for i in range(n):  # 車身
            (y0, z0), (y1, z1) = side[i], side[(i + 1) % n]
            m.quad((-w, y0, z0), (-w, y1, z1), (w, y1, z1), (w, y0, z0), c, PAINT)
        for s in (-1, 1):
            for i in range(n):
                p, q = side[i], side[(i + 1) % n]
                k = [(s * w, 0, .6), (s * w, *p), (s * w, *q)]
                if s > 0:
                    k = [k[0], k[2], k[1]]
                m.quad(k[0], k[1], k[2], k[2], c, PAINT)
        m.new()  # 車頂和玻璃
        (a0, a1, a2, a3) = top
        m.quad((-r, *a1), (r, *a1), (r, *a2), (-r, *a2), roof or c, PAINT)
        m.new()
        gl = (.34, .46, .58)
        m.quad((-w * .96, *a0), (w * .96, *a0), (r, *a1), (-r, *a1), gl, GLASS)
        m.quad((-r, *a2), (r, *a2), (w * .96, *a3), (-w * .96, *a3), gl, GLASS)
        for s in (-1, 1):
            p = [(s * w * .97, *a0), (s * w * .97, *a3), (s * r, *a2), (s * r, *a1)]
            if s < 0:
                p = [p[1], p[0], p[3], p[2]]
            m.quad(*p, gl, GLASS)
            m.new()
            m.box(s * w * .93 - .03, -.32, 1.0, s * w * .93 + .03, -.22, 1.43, roof or c, mat=PAINT)
        m.new()  # 輪子、車燈
        for s in (-1, 1):
            for v in (-1.38, 1.40):
                wheel(m, s * (w + .01), v, .32, s)
            m.box(s * .78 - .16, 2.20, .58, s * .78 + .16, 2.29, .74, (.98, .97, .88))
            m.box(s * .78 - .16, -2.29, .66, s * .78 + .16, -2.2, .82, (.86, .22, .20))
        if taxi:
            m.new()
            m.box(-.35, -.42, 1.43, .35, -.16, 1.62, (.98, .95, .84))


def wheel(m, x, y, r, s, w=.06, c=(.17, .17, .21)):
    n = 12
    p = [(y + r * math.cos(6.2832 * i / n), r + r * math.sin(6.2832 * i / n)) for i in range(n)]
    for i in range(n):
        a, b = p[i], p[(i + 1) % n]
        if s < 0:
            a, b = b, a
        m.quad((x + s * w, y, r), (x + s * w, *a), (x + s * w, *b), (x + s * w, *b), c)
        m.quad((x + s * (w + .01), y, r), (x + s * (w + .01), y + (a[0] - y) * .55, r + (a[1] - r) * .55),
               (x + s * (w + .01), y + (b[0] - y) * .55, r + (b[1] - r) * .55), (x + s * (w + .01), y + (b[0] - y) * .55, r + (b[1] - r) * .55), (.74, .76, .80))


def scooter(m, x, y, a, c):
    with m.at(x, y, 0, a):
        m.new()
        for v in (-.58, .62):
            for s in (-1, 1):
                wheel(m, 0, v, .24, s, .07)
        m.new()
        m.box(-.21, -.86, .34, .21, -.02, .78, c)
        m.box(-.2, -.02, .26, .2, .40, .36, c)
        m.box(-.12, .52, .46, .12, .86, .56, c)
        m.quad((-.22, .34, .30), (.22, .34, .30), (.17, .56, .98), (-.17, .56, .98), c)
        m.quad((.22, .36, .30), (-.22, .36, .30), (-.17, .58, .98), (.17, .58, .98), c)
        m.new()
        m.box(-.15, -.70, .78, .15, -.10, .86, (.34, .32, .38))
        m.box(-.33, .50, .98, .33, .58, 1.05, (.24, .24, .30))


def van(m, x, y, a, ambulance=True):
    with m.at(x, y, 0, a):
        c = (.965, .965, .96)
        m.new()
        m.box(-1.0, -2.7, .35, 1.0, 1.5, 2.45, c, mat=PAINT)
        m.prism([(-1.0, 1.5), (1.0, 1.5), (1.0, 2.75), (-1.0, 2.75)], .35, 1.15, c, mat=PAINT)
        m.new()
        m.quad((-1.0, 1.5, 2.40), (-1.0, 2.3, 1.15), (1.0, 2.3, 1.15), (1.0, 1.5, 2.40), (.34, .46, .58), GLASS)
        m.quad((1.0, 1.5, 1.15), (1.0, 2.3, 1.15), (1.0, 1.5, 2.4), (1.0, 1.5, 2.4), (.34, .46, .58), GLASS)
        m.quad((-1.0, 2.3, 1.15), (-1.0, 1.5, 1.15), (-1.0, 1.5, 2.4), (-1.0, 1.5, 2.4), (.34, .46, .58), GLASS)
        m.new()
        for s in (-1, 1):
            m.box(s * 1.0, -2.7, 1.05, s * 1.03, 2.72, 1.32, (.90, .33, .26))
            m.box(s * 1.0, -1.9, 1.5, s * 1.03, -.3, 2.1, (.40, .54, .66))
            for v in (-1.75, 1.75):
                wheel(m, s * 1.0, v, .38, s)
        m.new()
        m.box(-.75, 1.0, 2.45, -.05, 1.35, 2.66, (.90, .22, .24)), m.box(.05, 1.0, 2.45, .75, 1.35, 2.66, (.26, .42, .90))


def bus(m, x, y, a, c=(.38, .68, .62)):
    with m.at(x, y, 0, a):
        m.new()
        m.box(-1.25, -5.6, .4, 1.25, 5.6, 3.0, (.96, .96, .94), mat=PAINT)
        m.box(-1.27, -5.62, .4, 1.27, 5.62, 1.25, c, mat=PAINT)
        m.new()
        for s in (-1, 1):
            for i in range(7):
                v = -5.1 + i * 1.5
                m.box(s * 1.25, v, 1.55, s * 1.28, v + 1.32, 2.6, (.36, .50, .62), mat=GLASS)
            for v in (-3.5, 3.6):
                wheel(m, s * 1.26, v, .48, s)
        m.box(-1.1, 5.6, 1.4, 1.1, 5.63, 2.7, (.36, .50, .62), mat=GLASS)
        m.new()
        m.box(-.8, -3.8, 3.0, .8, -1.2, 3.28, (.86, .87, .88)), m.box(-.8, 1.2, 3.0, .8, 3.4, 3.28, (.86, .87, .88))


def parasol_z(m, x, y, z, colors, rng):
    parasol(m, x, y, z, colors, rng, 1.4)


def parasol(m, x, y, z, colors, rng, r=1.55):
    """露天座位：圓桌、椅子、陽傘"""
    with m.at(x, y, z, rng.uniform(0, 90)):
        m.new()
        m.cyl(0, 0, 0, 2.45, .05, c=(.92, .90, .86), n=6)
        m.cyl(0, 0, .70, .76, .55, c=(.95, .92, .86), n=14)
        m.new()
        n = 8
        for i in range(n):
            a0, a1 = 6.2832 * i / n, 6.2832 * (i + 1) / n
            p, q = (r * math.cos(a0), r * math.sin(a0), 2.15), (r * math.cos(a1), r * math.sin(a1), 2.15)
            m.quad((0, 0, 2.75), p, q, q, colors[i % 2], CLOTH)
            m.quad(p, (p[0], p[1], 1.98), (q[0], q[1], 1.98), q, colors[i % 2], CLOTH)
        for i in range(4):
            a = math.radians(45 + 90 * i)
            u, v = .98 * math.cos(a), .98 * math.sin(a)
            m.new()
            m.box(u - .2, v - .2, .40, u + .2, v + .2, .46, WOOD)
            m.box(u - .2, v - .2, 0, u - .15, v - .15, .4, DARK), m.box(u + .15, v + .15, 0, u + .2, v + .2, .4, DARK)
            k = (1.16 * math.cos(a), 1.16 * math.sin(a))
            m.box(k[0] - .2, k[1] - .04, .46, k[0] + .2, k[1] + .04, .86, WOOD)


def planter(m, rng, x0, y0, x1, y1, h=.5, flower=None, c=(.86, .80, .74)):
    m.new()
    m.box(x0, y0, 0, x1, y1, h, c)
    w = min(x1 - x0, y1 - y0)
    if x1 - x0 > y1 - y0:
        pts = [(x0 + w / 2, (y0 + y1) / 2), (x1 - w / 2, (y0 + y1) / 2)]
    else:
        pts = [((x0 + x1) / 2, y0 + w * .3), ((x0 + x1) / 2, y1 - w * .3)]
    hedge(m, pts, rng, w * .8, h + .45, flower=flower, density=22, size=.2)


FLOWERS = [(.98, .55, .62), (1.0, .86, .42), (.98, .97, .95), (.80, .62, .92)]


# ---------- 校舍 ----------
def library(m, rng):
    """圖書館：古典石造，拱形窗、門廊、銅綠色圓頂（劇情背景的室內就是拱形窗）"""
    x0, y0, x1, y1 = -98, 22, -67, 66
    stone, trim, base, copper = (.955, .885, .775), (.985, .955, .895), (.82, .74, .65), (.42, .70, .62)
    m.new()
    m.box(x0, y0, 0, x1, y1, 13.4, stone)
    m.new()
    m.box(x0 - .35, y0 - .35, 0, x1 + .35, y1 + .35, 1.3, base)
    m.new()
    m.box(x0 - .28, y0 - .28, 5.1, x1 + .28, y1 + .28, 5.55, trim)
    m.new()
    m.box(x0 - .35, y0 - .35, 12.1, x1 + .35, y1 + .35, 12.6, trim)
    m.box(x0 - .7, y0 - .7, 12.9, x1 + .7, y1 + .7, 13.4, trim)
    for kind, plane, u0, u1, bays in (('S', y0, x0, x1, 7), ('E', x1, y0, y1, 10)):
        s = Side(m, kind, plane)
        w = (u1 - u0) / bays
        m.new()
        for i in range(bays + 1):
            u = min(max(u0 + i * w, u0 + .5), u1 - .5)
            s.box(u - .48, u + .48, 1.3, 12.1, 0, .32, trim)
            s.box(u - .6, u + .6, 11.5, 12.1, 0, .46, trim)
            s.box(u - .6, u + .6, 1.3, 1.9, 0, .46, trim)
        for i in range(bays):
            c = u0 + (i + .5) * w
            if kind == 'E' and 37 < c < 51:
                continue
            arched(s, rng, c - 1.12, c + 1.12, 6.3, 11.0, trim)
            m.new()
            s.box(c - 1.15, c + 1.15, 1.9, 4.6, 0, .10, trim)
            window(s, rng, c - .9, c + .9, 2.1, 4.4, trim, 1, 1, d=.13)
    # 門廊：台階、六根柱子、山牆
    px, a, b = -62.4, 37.0, 51.0
    m.new()
    m.box(x1, a - .6, 0, px + .5, b + .6, 1.3, (.90, .84, .75), (.93, .88, .80))
    for k in range(5):
        m.new()
        m.box(px + .5 + k * .42, a + .2, 0, px + .92 + k * .42, b - .2, 1.3 - (k + 1) * .22, (.91, .85, .77), (.95, .90, .82))
    s = Side(m, 'E', x1)
    for c in (40.4, 44, 47.6):
        m.new()
        s.fan([(c - 1.25, 1.3), (c + 1.25, 1.3), (c + 1.25, 6.2), (c - 1.25, 6.2)], .04, trim)
        m.new()
        s.quad(c - 1.0, c + 1.0, 1.3, 5.9, .07, (.52, .33, .24))
        s.box(c - .04, c + .04, 1.3, 5.9, .07, .12, (.38, .23, .18))
        for z in (2.0, 3.9):
            for q in (-.52, .52):
                s.box(c + q - .3, c + q + .3, z, z + 1.5, .07, .13, (.60, .39, .28))
        arched(s, rng, c - .95, c + .95, 7.0, 10.2, trim)
    for i in range(6):
        y = a + .9 + i * (b - a - 1.8) / 5
        m.new()
        m.box(px - 1.25, y - .68, 1.3, px + .1, y + .68, 1.62, trim)
        m.cyl(px - .58, y, 1.62, 10.1, .52, .44, c=(.975, .945, .885), n=18)
        m.box(px - 1.25, y - .66, 10.1, px + .1, y + .66, 10.6, trim)
    m.new()
    m.box(x1, a, 10.6, px + .2, b, 12.5, trim)
    Side(m, 'E', px + .2).sign('圖書館', 44, 11.55, 1.55, 0, (.42, .27, .20), trim, .04, serif=True, weight=900, gap=.5, pad=.04)
    m.new()
    m.box(x1, a - .35, 12.5, px + .55, b + .35, 12.85, trim)
    yc, top = (a + b) / 2, 15.9
    m.new()
    for dx, c, lo in ((.20, stone, 12.85), (.55, trim, None)):
        x = px + dx
        if lo:
            m.quad((x, a, lo), (x, b, lo), (x, yc, top - .2), (x, yc, top - .2), c)
    m.new()
    beam(m, (px + .4, a - .3, 12.95), (px + .4, yc, top), .2, trim), beam(m, (px + .4, b + .3, 12.95), (px + .4, yc, top), .2, trim)
    for s_, e in ((a - .5, 1), (b + .5, -1)):
        m.new()
        q = [(px + .6, s_, 12.85), (px + .6, yc, top + .12), (x1 - 8, yc, top + .12), (x1 - 8, s_, 12.85)]
        m.quad(*(q if e < 0 else q[::-1]), copper, TILE)
    # 屋頂：矮四坡、鼓座、圓頂
    hip(m, x0 + 1.2, y0 + 1.2, x1 - 1.2, y1 - 1.2, 13.5, 4.2, copper, over=.1, eave=trim, ridge=(.36, .60, .54))
    for k in range(23):  # 欄杆
        y = y0 + .2 + k * 1.98
        if 35.5 < y < 52.5:
            continue
        m.new()
        m.box(x1 - .1, y - .14, 13.4, x1 + .35, y + .14, 14.3, trim)
    for k in range(16):
        x = x0 + .2 + k * 2.03
        m.box(x - .14, y0 - .35, 13.4, x + .14, y0 + .1, 14.3, trim)
    m.new()
    m.box(x1 - .15, y0 - .4, 14.3, x1 + .45, 35.9, 14.55, trim), m.box(x1 - .15, 52.1, 14.3, x1 + .45, y1 + .4, 14.55, trim), m.box(x0 - .4, y0 - .45, 14.3, x1 + .45, y0 + .15, 14.55, trim)
    cx, cy = -82.5, 44
    m.new()
    m.cyl(cx, cy, 14, 16.6, 7.4, c=trim, n=32)
    m.new()
    m.cyl(cx, cy, 16.6, 21.0, 6.5, c=stone, n=32)
    for i in range(16):
        t = math.radians(i * 22.5 + 11.25)
        with m.at(cx, cy, 0, math.degrees(t)):
            m.new()
            m.box(6.35, -.42, 16.6, 6.95, .42, 21.0, trim)
        with m.at(cx, cy, 0, i * 22.5):
            m.new()
            q = Side(m, 'E', 6.5)
            q.fan([(-.62, 17.5), (.62, 17.5), (.62, 19.6), (.4, 20.1), (0, 20.3), (-.4, 20.1), (-.62, 19.6)], .04, (.44, .60, .73), GLASS)
    m.new()
    m.cyl(cx, cy, 21.0, 21.6, 7.2, c=trim, n=32)
    m.new()
    m.dome(cx, cy, 21.6, 6.7, 6.2, copper, 36, 9, ribs=(.50, .77, .69))
    m.new()
    m.cyl(cx, cy, 27.6, 30.0, 1.15, c=trim, n=12)
    for i in range(6):
        with m.at(cx, cy, 0, i * 60 + 30):
            m.quad((1.17, -.3, 28.0), (1.17, .3, 28.0), (1.17, .3, 29.6), (1.17, -.3, 29.6), (.44, .60, .73), GLASS)
    m.new()
    m.dome(cx, cy, 30.0, 1.4, 1.5, copper, 16, 5)
    m.cyl(cx, cy, 31.4, 33.2, .12, .03, c=(.93, .78, .42), n=6)


def anatomy(m, rng):
    """解剖教室：老派紅磚樓，白窗框、灰瓦屋頂、山牆入口"""
    x0, y0, x1, y1 = -92, -66, -69, -26
    red, trim, slate = (.775, .425, .350), (.965, .945, .910), (.400, .455, .570)
    H = 11.7
    m.new()
    m.box(x0, y0, 0, x1, y1, H, red, mat=BRICK)
    m.new()
    m.box(x0 - .45, y0 - .45, 0, x1 + .45, y1 + .45, .9, (.80, .76, .72))
    for kind, plane, u0, u1, bays, skip in (('S', y0, x0, x1, 6, ()), ('E', x1, y0, y1, 10, [(4, f) for f in range(3)] + [(5, f) for f in range(3)])):
        s = Side(m, kind, plane)
        grid(s, rng, u0, u1, .9, H, 3, bays, red, pier=1.7, sill=.9, head=.62, depth=.3, frame=trim, mull=1, trans=2, ledge=trim, mat=BRICK, skip=skip)
        m.new()
        for z in (4.35, 7.95):
            s.box(u0, u1, z, z + .24, .3, .42, trim)
        for k in range(12):  # 轉角石
            z = .9 + k * .9
            w = .95 if k % 2 else .6
            m.new()
            s.box(u1 - w + .3, u1 + .3, z + .04, z + .86, .3, .4, trim)
            if kind == 'S':
                s.box(u0 - .3, u0 + w - .3, z + .04, z + .86, .3, .4, trim)
    m.new()
    m.box(x0 - .6, y0 - .6, H - .1, x1 + .6, y1 + .6, H + .45, trim)
    hip(m, x0, y0, x1, y1, H + .5, 6.2, slate, over=1.0, eave=trim, ridge=(.48, .53, .64))
    # 中央山牆：兩坡屋頂插進主屋頂
    a, b, px = -50.2, -41.8, x1 + 2.2
    c = (a + b) / 2
    m.new()
    m.box(x1 - 1, a, 0, px, b, H + .5, red, mat=BRICK)
    s = Side(m, 'E', px)
    m.new()
    m.quad((px, a, H + .5), (px, b, H + .5), (px, c, H + 5.0), (px, c, H + 5.0), red, BRICK)
    m.new()
    beam(m, (px + .15, a - .5, H + .35), (px + .15, c, H + 5.25), .22, trim), beam(m, (px + .15, b + .5, H + .35), (px + .15, c, H + 5.25), .22, trim)
    for e, y in ((1, a - .6), (-1, b + .6)):
        m.new()
        q = [(px + .4, y, H + .3), (px + .4, c, H + 5.35), (x1 - 9, c, H + 5.35), (x1 - 9, y, H + .3)]
        m.quad(*(q if e < 0 else q[::-1]), slate, TILE)
    m.new()
    s.fan([(c + .85 * math.cos(6.2832 * i / 20), H + 2.1 + .85 * math.sin(6.2832 * i / 20)) for i in range(20)], .05, trim)
    m.new()
    s.fan([(c + .62 * math.cos(6.2832 * i / 20), H + 2.1 + .62 * math.sin(6.2832 * i / 20)) for i in range(20)], .08, (.46, .63, .76), GLASS)
    for z0, z1 in ((8.6, 11.2), (5.0, 7.6)):
        for u in (c - 2.2, c, c + 2.2):
            m.new()
            s.box(u - .85, u + .85, z0 - .18, z1 + .18, 0, .1, trim)
            window(s, rng, u - .65, u + .65, z0, z1, trim, 1, 2, d=.12)
    m.new()
    s.box(c - 2.0, c + 2.0, 0, 4.3, 0, .35, trim)
    arched(s, rng, c - 1.15, c + 1.15, .55, 3.9, (.90, .87, .82), d=.37, mat=WARM, tint=(.99, .88, .62))
    m.new()
    s.box(c - 2.6, c + 2.6, 4.3, 4.65, 0, 1.5, trim, (.90, .89, .87))
    for u in (c - 2.2, c + 2.2):
        m.cyl(px + 1.15, u, .5, 4.3, .17, c=trim, n=10)
    for k in range(3):
        m.new()
        s.box(c - 2.8 - k * .1, c + 2.8 + k * .1, 0, .51 - k * .17, 1.7 * (k > 0) + (k - 1) * .42 * (k > 0), 1.7 + k * .42, (.90, .87, .83))
    for x, y in ((-85, -58), (-85, -34)):  # 煙囪
        m.new()
        m.box(x - .8, y - .6, H + 2, x + .8, y + .6, H + 8, red, mat=BRICK)
        m.new()
        m.box(x - 1, y - .8, H + 8, x + 1, y + .8, H + 8.4, trim)
    for y in (-60, -54.5, -37.5, -32):  # 老虎窗
        m.new()
        z = H + 1.6
        m.box(x1 - 4.2, y - .9, z, x1 - .9, y + .9, z + 1.7, trim)
        q = Side(m, 'E', x1 - .9)
        window(q, rng, y - .6, y + .6, z + .35, z + 1.5, trim, 1, 1, d=.03)
        m.new()
        for e in (-1, 1):
            k = [(x1 - .6, y + e * 1.15, z + 1.6), (x1 - .6, y, z + 2.6), (x1 - 5, y, z + 2.6), (x1 - 5, y + e * 1.15, z + 1.6)]
            m.quad(*(k if e > 0 else k[::-1]), slate, TILE)
        m.quad((x1 - .88, y - 1.0, z + 1.7), (x1 - .88, y + 1.0, z + 1.7), (x1 - .88, y, z + 2.5), (x1 - .88, y, z + 2.5), trim)


def tower(m, rng, wall, band, accent):
    """附設醫院的高樓，座標以原本的位置寫，整棟由 hospital() 平移"""
    a, b, c, d, z, top = -58, 115, -2, 139, 9.2, 34.2
    m.new()
    m.box(a, b, z, c, d, top, wall)
    s, e = Side(m, 'S', b), Side(m, 'E', c)
    F = 6
    H = (top - z - .8) / F
    for side, u0, u1, bays in ((s, a, c, 16), (e, b, d, 7)):
        w = (u1 - u0) / bays
        m.new()
        for f in range(F + 1):
            k = z + f * H
            side.box(u0, u1, k, k + 1.45 if f < F else top, 0, .45, wall)
        m.new()
        for f in range(F):
            side.box(u0, u1, z + f * H + 1.45, z + f * H + 1.62, .45, .60, band)
        for f in range(F):
            k = z + f * H
            for i in range(bays):
                m.new()
                window(side, rng, u0 + i * w + .12, u0 + (i + 1) * w - .12, k + 1.5, k + H - .05, (.90, .93, .95), 1, 0, .32)
        m.new()
        for u in (u0 + .5, u1 - .5):
            side.box(u - .5, u + .5, z, top, 0, .5, wall)
    m.new()  # 中央的玻璃樓梯間
    s.box(-34, -26, z, top + 2.4, 0, 1.5, (.88, .92, .94))
    for f in range(F):
        for i in range(4):
            m.new()
            q = Side(m, 'S', b - 1.5)
            k = z + .5 + f * H
            q.quad(-33.7 + i * 1.9, -31.95 + i * 1.9, k, k + H - .35, .03, [(.44, .66, .76), (.52, .73, .82), (.60, .79, .86)][(i + f) % 3], GLASS)
    q = Side(m, 'S', b - 1.5)
    m.new()
    for i in range(5):
        q.box(-33.85 + i * 1.9, -33.7 + i * 1.9 + .05, z, top + 1.4, 0, .18, accent)
    parapet(m, a, b, c, d, top, wall, ROOF_GREY, 1.2)
    w = s.sign('附設醫院', -46, top - 1.0, 3.5, .5, (.16, .44, .52), wall, .12, gap=.22, pad=.05, weight=900)
    for side, u in ((s, -46 - w / 2 - 2.4), (e, b + 3.4)):  # 十字標誌（綠色，不用紅十字）
        m.new()
        zc = top - 1.0
        side.box(u - .5, u + .5, zc - 1.5, zc + 1.5, .5, .78, (.24, .68, .52)), side.box(u - 1.5, u + 1.5, zc - .5, zc + .5, .5, .78, (.24, .68, .52))
    # 停機坪
    hx, hy, hz = -15.5, 127, top + 2.6
    m.new()
    for u, v in ((-6, -6), (6, -6), (-6, 6), (6, 6), (0, 0)):
        m.cyl(hx + u, hy + v, top, hz, .3, c=(.70, .72, .76), n=8)
    m.new()
    m.cyl(hx, hy, hz, hz + .5, 9.6, c=(.66, .68, .74), top=(.46, .56, .60), n=40)
    m.new()
    for i in range(40):
        t0, t1 = 6.2832 * i / 40, 6.2832 * (i + 1) / 40
        P = lambda r, t: (hx + r * math.cos(t), hy + r * math.sin(t), hz + .53)  # noqa: E731
        m.quad(P(8.0, t0), P(8.6, t0), P(8.6, t1), P(8.0, t1), (.97, .97, .95))
    for u in (-2.1, 1.3):
        m.box(hx + u, hy - 3.2, hz + .5, hx + u + .85, hy + 3.2, hz + .56, (.97, .97, .95))
    m.box(hx - 2, hy - .4, hz + .5, hx + 2, hy + .4, hz + .56, (.97, .97, .95))
    for i in range(16):
        t = 6.2832 * i / 16
        m.box(hx + 9.4 * math.cos(t) - .12, hy + 9.4 * math.sin(t) - .12, hz + .5, hx + 9.4 * math.cos(t) + .12, hy + 9.4 * math.sin(t) + .12, hz + .78, (1, .86, .40))
    stairhouse(m, -53, 122, -38, 134, top, 4.4, wall)
    for i in range(4):
        ac(m, -51 + i * 3.6, 125, top + 4.6, 0, 1.25), ac(m, -51 + i * 3.6, 130, top + 4.6, 0, 1.25)
    for x in (-33, -29.5):
        tank(m, x, 133, top, 1.3, 2.4)
    ac(m, -56, 118, top, 90, 1.2), ac(m, -47, 118.5, top, 0, 1.2), ac(m, -42.5, 118.5, top, 0, 1.2)
    for x, y in ((-12, 119), (-7, 119)):
        ac(m, x, y, top, 0, 1.2)
    m.new()
    m.box(-37, 126, top + .35, -24.5, 126.8, top + 1.1, (.80, .83, .87)), m.box(-25.3, 118, top + .35, -24.5, 126.8, top + 1.1, (.80, .83, .87))


def hospital(m, rng):
    """附設醫院：兩層裙樓加高樓，入口雨遮接送區，東側是急診，屋頂有停機坪"""
    wall, band, accent = (.965, .960, .950), (.60, .74, .82), (.30, .60, .66)
    x0, y0, x1, y1 = -66, 102, 8, 144
    m.new()
    m.box(x0, y0, 0, x1, y1, 9.2, wall)
    s, e = Side(m, 'S', y0), Side(m, 'E', x1)
    grid(s, rng, x0, -44, .0, 9.2, 2, 6, wall, pier=.7, sill=1.0, head=.9, depth=.4, mull=1)
    grid(s, rng, -16, x1, .0, 9.2, 2, 7, wall, pier=.7, sill=1.0, head=.9, depth=.4, mull=1)
    grid(e, rng, y0, 111, .0, 9.2, 2, 3, wall, pier=.7, sill=1.0, head=.9, depth=.4, mull=1)
    grid(e, rng, 124, y1, .0, 9.2, 2, 6, wall, pier=.7, sill=1.0, head=.9, depth=.4, mull=1)
    m.new()  # 挑高的玻璃大廳
    for i in range(14):
        for k in range(3):
            s.quad(-44 + i * 2, -42.1 + i * 2, .2 + k * 2.75, 2.85 + k * 2.75, .2, [(.50, .68, .80), (.56, .74, .84), (.62, .79, .87)][(i + k) % 3], GLASS)
    m.new()
    for i in range(15):
        s.box(-44.1 + i * 2, -43.9 + i * 2, 0, 8.6, .15, .45, (.90, .92, .94))
    for k in range(4):
        s.box(-44, -16, .1 + k * 2.75, .28 + k * 2.75, .15, .4, (.90, .92, .94))
    parapet(m, x0, y0, x1, y1, 9.2, wall, ROOF_GREY, 1.0)
    with m.at(7, -6):
        tower(m, rng, wall, band, accent)
    # 裙樓屋頂花園
    for g in ((-64.6, 103.3, -52.6, 117.6), (-13.5, 103.3, 6.4, 108.3)):
        m.new()
        m.box(g[0], g[1], 9.25, g[2], g[3], 9.55, (.86, .82, .76), (.55, .70, .32))
        n = len(m.leaf)
        with m.at(0, 0, 9.5):
            a0, b0, a1, b1 = g[0] + 1.1, g[1] + 1.1, g[2] - 1.1, g[3] - 1.1
            hedge(m, [(a0, b1), (a1, b1)], rng, 1.0, .8), hedge(m, [(a0, b0), (a1, b0)], rng, .9, .5, flower=FLOWERS, density=20, size=.22)
            hedge(m, [(a0, b0 + 1), (a0, b1 - 1)], rng, .9, .8), hedge(m, [(a1, b0 + 1), (a1, b1 - 1)], rng, .9, .8)
        for i in range(n, len(m.leaf)):
            t, nn, c_, k = m.leaf[i]
            m.leaf[i] = (t + np.array([0, 0, 9.5], np.float32), nn, c_, k)
        m.new()
        cx, cy, hx, hy = (g[0] + g[2]) / 2, (g[1] + g[3]) / 2, (g[2] - g[0]) / 2, (g[3] - g[1]) / 2
        m.box(cx - hx + 1.8, cy - max(.8, hy - 4), 9.55, cx + hx - 1.8, cy + max(.8, hy - 4), 9.6, (.90, .83, .74))
        for k in range(3):
            u = (k - 1) * .62
            parasol_z(m, cx + u * (hx - 1.5) if hx > hy else cx + (k % 2) * 1.6 - .8, cy if hx > hy else cy + u * (hy - 1.5), 9.6, ((.36, .66, .70), (.98, .97, .94)), rng)
    for i in range(5):  # 大廳的天窗
        m.new()
        m.box(-44 + i * 5.4, 103.6, 9.25, -40.4 + i * 5.4, 108.0, 9.75, (.92, .93, .95))
        m.quad((-43.8 + i * 5.4, 103.8, 9.78), (-40.6 + i * 5.4, 103.8, 9.78), (-40.6 + i * 5.4, 107.8, 9.78), (-43.8 + i * 5.4, 107.8, 9.78), (.52, .74, .84), GLASS)
    solar(m, -64.4, 120.5, 9.25, 9, 7)
    # 入口雨遮
    m.new()
    m.box(-41, 93.4, 5.0, -19, 102, 5.55, (.97, .97, .96), (.84, .87, .90))
    m.new()
    m.box(-41.1, 93.2, 4.9, -18.9, 93.5, 5.7, accent)
    for x in (-39.5, -30, -20.5):
        m.new()
        m.cyl(x, 98.6, 0, 5.0, .32, c=(.90, .91, .92), n=12)
    Side(m, 'S', 93.2).sign('門診大廳', -30, 5.32, .74, 0, (1, 1, 1), accent, .03, gap=.25, pad=.04)
    # 急診
    m.new()
    for i in range(6):
        Side(m, 'E', x1).quad(111.4 + i * 2, 113.2 + i * 2, .2, 3.8, .2, (.62, .80, .88), GLASS)
    m.new()
    Side(m, 'E', x1).box(111, 124, 4.6, 9.2, 0, .4, wall)
    m.new()
    m.box(x1, 111, 4.1, 13.0, 124, 4.6, (.96, .95, .94), (.86, .87, .89))
    m.new()
    m.box(x1, 110.8, 3.95, 13.2, 111.0, 4.85, (.86, .30, .28)), m.box(13.0, 110.8, 3.95, 13.2, 124.2, 4.85, (.86, .30, .28))
    Side(m, 'E', 13.2).sign('急診', 117.5, 4.4, .82, 0, (1, 1, 1), (.86, .30, .28), .03, gap=.3, pad=.03)
    for y in (112.4, 122.6):
        m.new()
        m.cyl(12.4, y, 0, 4.1, .2, c=(.90, .90, .91), n=10)


def lab(m, rng):
    """基礎醫學大樓（微免實驗室）：白牆、藍綠色直向遮陽板、屋頂一排排氣管"""
    x0, y0, x1, y1, H = 33, 103, 83, 125, 20.4
    wall, teal, dark = (.965, .965, .960), (.47, .76, .75), (.44, .50, .58)
    m.new()
    m.box(x0, y0, 0, x1, y1, H, wall)
    s, e = Side(m, 'S', y0), Side(m, 'E', x1)
    grid(s, rng, x0, 51, 4.6, H, 4, 6, wall, pier=.35, sill=1.05, head=.5, depth=.4, mull=1)
    grid(s, rng, 65, x1, 4.6, H, 4, 6, wall, pier=.35, sill=1.05, head=.5, depth=.4, mull=1)
    grid(e, rng, y0, y1, 4.6, H, 4, 7, wall, pier=.9, sill=1.05, head=.6, depth=.4, mull=1)
    for u0, u1 in ((x0, 51), (65, x1)):  # 一樓退縮，柱子和玻璃
        for i in range(6):
            u = u0 + (u1 - u0) * i / 6
            m.new()
            window(s, rng, u + .25, u + (u1 - u0) / 6 - .25, .5, 4.0, (.70, .74, .80), 1, 1, .1, d=.05)
        m.new()
        s.box(u0, u1, 4.1, 4.75, 0, .9, teal)
        for i in range(7):  # 直向遮陽板
            u = u0 + .15 + (u1 - u0 - .3) * i / 6
            m.new()
            s.box(u - .13, u + .13, 4.75, H - .2, .4, .85, teal)
    grid(e, rng, y0, y1, 0, 4.6, 1, 7, (.84, .86, .88), pier=.9, sill=1.0, head=.7, depth=.3)
    # 玻璃樓梯塔
    m.new()
    m.box(52, y0 - 3.2, 0, 64, y0 + 6, H + 3.4, (.90, .93, .94))
    for side, u0, u1 in ((Side(m, 'S', y0 - 3.2), 52, 64), (Side(m, 'E', 64), y0 - 3.2, y0)):
        n = 7 if u1 - u0 > 5 else 2
        w = (u1 - u0) / n
        for i in range(n):
            for k in range(6):
                m.new()
                z = 4.4 + k * 3.15
                side.quad(u0 + i * w + .08, u0 + (i + 1) * w - .08, z, z + 3.0, .04, [(.42, .66, .74), (.50, .73, .80), (.58, .79, .85), (.46, .70, .78)][(i * 2 + k) % 4], GLASS)
        m.new()
        for i in range(n + 1):
            side.box(u0 + i * w - .07, u0 + i * w + .07, 4.3, H + 3.4, 0, .18, (.92, .94, .95))
        for k in range(7):
            side.box(u0, u1, 4.28 + k * 3.15, 4.42 + k * 3.15, 0, .18, (.92, .94, .95))
    q = Side(m, 'S', y0 - 3.2)
    for i in range(4):
        m.new()
        q.quad(54 + i * 2.05, 55.95 + i * 2.05, .2, 3.5, .04, (.66, .82, .88), GLASS)
    m.new()
    m.box(52.8, y0 - 6.6, 3.7, 63.2, y0 - 3.2, 4.1, teal, (.88, .90, .91))
    for x in (53.6, 62.4):
        m.cyl(x, y0 - 6.0, 0, 3.7, .14, c=(.86, .88, .90), n=8)
    parapet(m, 52, y0 - 3.2, 64, y0 + 6, H + 3.4, (.90, .93, .94), ROOF_GREY, .6)
    parapet(m, x0, y0, x1, y1, H, wall, ROOF_GREEN, 1.1)
    # 屋頂：排氣管、風管、機房
    m.new()
    m.box(67, 113, H, 80, 122, H + 3.0, (.86, .88, .90), (.78, .80, .83))
    for i in range(6):
        m.new()
        m.box(67.5 + i * 2.05, 112.95, H + .5, 69.2 + i * 2.05, 113, H + 2.4, dark)
    for i in range(6):
        x = 35.8 + i * 2.5
        m.new()
        m.cyl(x, 118, H, H + .5, .75, c=(.80, .82, .85), n=12)
        m.cyl(x, 118, H + .5, H + 4.6, .46, c=(.90, .92, .94), n=12, mat=METAL)
        m.cyl(x, 118, H + 4.6, H + 5.1, .62, .46, c=(.72, .76, .82), n=12)
        m.new()
        m.box(x - .3, 113, H + .35, x + .3, 117.4, H + .95, (.84, .86, .89))
    m.new()
    m.box(35, 112.2, H + .3, 49.5, 113.2, H + 1.3, (.78, .81, .85))
    for x in (54, 58.5):
        ac(m, x + 1, 119, H, 0, 1.3), ac(m, x + 1, 115, H, 0, 1.3)
    tank(m, 64.2, 121.5, H, 1.2, 2.2)
    solar(m, 67.4, 105, H + .1, 11, 2)


def admin(m, rng):
    """行政大樓：鐘樓、橘瓦屋頂，正對校門廣場"""
    x0, y0, x1, y1, H = -71, -127, -25, -111, 11.4
    wall, trim, tile, base = (.975, .930, .835), (.985, .965, .925), (.880, .500, .330), (.84, .74, .64)
    m.new()
    m.box(x0, y0, 0, x1, y1, H, wall)
    m.new()
    m.box(x0 - .3, y0 - .3, 0, x1 + .3, y1 + .3, .9, base)
    s, e = Side(m, 'S', y0), Side(m, 'E', x1)
    grid(s, rng, x0, -52.5, .9, H, 3, 5, wall, pier=1.5, sill=.85, head=.55, depth=.32, mull=1, trans=1, ledge=trim)
    grid(s, rng, -43.5, x1, .9, H, 3, 5, wall, pier=1.5, sill=.85, head=.55, depth=.32, mull=1, trans=1, ledge=trim)
    grid(e, rng, y0, y1, .9, H, 3, 4, wall, pier=1.6, sill=.85, head=.55, depth=.32, mull=1, trans=1, ledge=trim)
    m.new()
    m.box(x0 - .5, y0 - .5, H, x1 + .5, y1 + .5, H + .4, trim)
    hip(m, x0, y0, x1, y1, H + .45, 4.6, tile, over=1.0, eave=trim, ridge=(.93, .58, .40))
    # 鐘樓
    a, b, c, d, T = -53, -131, -43, -121, 23.0
    m.new()
    m.box(a, b, 0, c, d, T, wall)
    m.new()
    for z in (.0, 4.6, 12.0, 17.0):
        m.box(a - .25, b - .25, z, c + .25, d + .25, z + (.9 if z == 0 else .4), trim if z else base)
    for side, u in ((Side(m, 'S', b), -48), (Side(m, 'E', c), -126)):
        m.new()
        for k in (-4.5, 4.5):
            side.box(u + k - .5, u + k + .5, .9, T, 0, .22, trim)
        for k in (-2, 2):
            arched(side, rng, u + k - .8, u + k + .8, 5.8, 9.2, trim, trim=.2)
        m.new()
        for i in range(5):
            side.box(u - 2.6 + i * 1.2, u - 2.1 + i * 1.2, 12.9, 16.3, .02, .05, (.52, .44, .46))
        # 時鐘
        im = Image.new('RGB', (256, 256), tuple(round(v * 255) for v in wall))
        dr = ImageDraw.Draw(im)
        dr.ellipse((4, 4, 252, 252), fill=(178, 130, 74)), dr.ellipse((18, 18, 238, 238), fill=(253, 251, 243))
        for h in range(12):
            t = math.radians(h * 30)
            r0 = 78 if h % 3 == 0 else 88
            dr.line((128 + r0 * math.sin(t), 128 - r0 * math.cos(t), 128 + 102 * math.sin(t), 128 - 102 * math.cos(t)), fill=(70, 60, 84), width=12 if h % 3 == 0 else 7)
        for t, r, w in ((math.radians(304), 54, 15), (math.radians(48), 84, 10)):  # 10:08
            dr.line((128, 128, 128 + r * math.sin(t), 128 - r * math.cos(t)), fill=(54, 46, 74), width=w)
        dr.ellipse((118, 118, 138, 138), fill=(54, 46, 74))
        t = m.texture(im)
        m.new()
        side.quad(u - 2.4, u + 2.4, 17.7, 22.5, .04, (1, 1, 1), TEX, t)
    m.new()
    m.box(a - .6, b - .6, T, c + .6, d + .6, T + .5, trim)
    hip(m, a, b, c - .001, d, T + .5, 6.8, tile, over=.8, eave=trim, ridge=(.93, .58, .40))
    m.new()
    m.cyl((a + c) / 2, (b + d) / 2, T + 6.9, T + 9.6, .14, .03, c=(.93, .78, .42), n=6)
    s = Side(m, 'S', b)
    arched(s, rng, -49.5, -46.5, .3, 4.3, trim, mat=WARM, tint=(.99, .88, .62))
    for k in range(3):
        m.new()
        m.box(-51 - k * .3, b - 1.2 - k * .5, 0, -45 + k * .3, b, .45 - k * .15, (.93, .89, .82))
    # 旗桿和花圃
    for i, c_ in enumerate(((.30, .56, .78), (.96, .96, .94), (.90, .52, .36))):
        x = -62 + i * 3.2
        m.new()
        m.cyl(x, -140.5, 0, .4, .5, c=(.90, .88, .85), n=12)
        m.cyl(x, -140.5, .4, 10.5, .08, .05, c=(.92, .93, .95), n=8, mat=METAL)
        m.new()
        for k in range(5):
            u0, u1 = x + .1 + k * .52, x + .1 + (k + 1) * .52
            w0, w1 = .16 * math.sin(k * 1.5), .16 * math.sin((k + 1) * 1.5)
            m.quad((u0, -140.5 + w0, 8.7), (u1, -140.5 + w1, 8.6), (u1, -140.5 + w1, 10.2), (u0, -140.5 + w0, 10.3), c_, CLOTH)
    for x in (-68, -58, -38, -29):
        planter(m, rng, x - 2.6, -130.2, x + 2.6, -128.9, .45, FLOWERS)


def dorm(m, rng):
    """學生宿舍：每間都有陽台，屋頂是水塔"""
    x0, y0, x1, y1, H, F, n = 63, -92, 99, -79, 17.0, 5, 12
    wall, accent = (.975, .945, .870), (.80, .52, .42)
    m.new()
    m.box(x0, y0, 0, x1, y1, H, wall)
    s = Side(m, 'S', y0)
    w, h = (x1 - x0) / n, H / F
    for f in range(F):
        z = f * h
        for i in range(n):
            u = x0 + i * w
            if f == 0 and i in (5, 6):
                continue
            m.new()
            s.quad(u + .9, u + w - .35, z + .15, z + 2.45, .03, (.44, .58, .70), GLASS)
            s.box(u + .9 + (w - 1.25) / 2 - .05, u + .9 + (w - 1.25) / 2 + .05, z + .15, z + 2.45, .03, .1, (.95, .95, .94))
            if rng.uniform() < .5:
                s.quad(u + .9, u + 1.6, z + .15, z + 2.45, .05, [(.95, .86, .76), (.80, .88, .92), (.95, .92, .86)][rng.integers(3)])
            m.new()
            s.box(u + .25, u + .75, z + 1.3, z + 1.9, 0, .55, (.90, .90, .88))  # 冷氣
        if f:
            m.new()
            s.box(x0, x1, z - .16, z + .1, 0, 1.45, (.96, .94, .90))
            m.new()
            s.box(x0, x1, z + .1, z + .95, 1.33, 1.45, accent if f % 2 else (.95, .90, .82))
            s.box(x0, x1, z + .95, z + 1.05, 1.28, 1.5, (.97, .96, .94))
            for i in range(n):  # 晾衣服
                if rng.uniform() < .38:
                    for k in range(rng.integers(2, 5)):
                        m.new()
                        u = x0 + i * w + .5 + k * .52
                        s.box(u, u + .42, z + 1.25, z + 2.0, 1.05, 1.1, [(.96, .96, .95), (.52, .70, .86), (.96, .70, .62), (.98, .88, .58), (.62, .80, .68)][rng.integers(5)], mat=CLOTH)
    m.new()
    for i in range(n + 1):
        s.box(x0 + i * w - .09, x0 + i * w + .09, 0, H, 0, 1.45, wall)
    s.box(x0, x1, H - .3, H, 0, 1.6, (.96, .94, .90))
    e = Side(m, 'E', x1)
    grid(e, rng, y0, y1, 0, H, F, 3, wall, pier=2.3, sill=1.1, head=.7, depth=.25, mull=1)
    m.new()
    s.box(x0 + 5 * w, x0 + 7 * w, 3.0, 3.35, 0, 2.6, accent)
    s.quad(x0 + 5 * w + .4, x0 + 7 * w - .4, .1, 2.8, .05, (.99, .88, .62), WARM)
    for u in (x0 + 5 * w + .3, x0 + 7 * w - .3):
        s.box(u - .12, u + .12, 0, 3.0, 2.2, 2.45, (.95, .94, .92))
    parapet(m, x0, y0, x1, y1, H, wall, ROOF_GREEN, 1.1)
    for x in (66, 69, 91, 94):
        tank(m, x, -82, H, 1.15, 2.1)
    stairhouse(m, 77, -85.5, 84, -80.5, H)
    for i in range(3):
        ac(m, 72.5 + i * .01, -89 + i * 2.4, H, 90)
    solar(m, 86, -90.5, H + .1, 5, 2), solar(m, 66, -90.5, H + .1, 4, 1)


def cafe(m, rng):
    """24 小時自習咖啡廳「夜燈」：校門旁的紅磚小樓，暖黃的大窗、木平台、屋頂座位"""
    x0, y0, x1, y1, H = 34, -117, 55, -104, 7.6
    brick, wood, awn = (.765, .440, .350), (.52, .35, .27), ((.20, .42, .40), (.97, .94, .86))
    lit = (1.0, .84, .52)
    m.new()
    m.box(x0, y0, 0, x1, y1, H, brick, mat=BRICK)
    s, e = Side(m, 'S', y0), Side(m, 'E', x1)
    for side, u0, u1, n in ((s, x0, x1, 5), (e, y0, y1, 3)):
        w = (u1 - u0) / n
        for i in range(n):
            a = u0 + i * w
            m.new()
            side.box(a + .35, a + w - .35, .35, 3.25, 0, .16, wood)
            door = side is s and i == 2
            side.quad(a + .55, a + w - .55, .15 if door else .75, 3.05, .18, lit, WARM)
            side.box(a + w / 2 - .06, a + w / 2 + .06, .35, 3.05, .18, .26, wood)
            side.box(a + .55, a + w - .55, 2.3, 2.42, .18, .26, wood)
            m.new()
            side.box(a + .8, a + w - .8, 4.7, 6.7, 0, .14, (.96, .92, .84))
            window(side, rng, a + 1.0, a + w - 1.0, 4.9, 6.5, (.96, .92, .84), 1, 1, .0, d=.16, mat=WARM, tint=(1.0, .88, .62))
            k = 7  # 條紋遮陽棚
            for j in range(k):
                m.new()
                b0, b1 = a + .2 + (w - .4) * j / k, a + .2 + (w - .4) * (j + 1) / k
                c = awn[j % 2]
                m.quad(side.pt(b0, 3.25, 1.45), side.pt(b1, 3.25, 1.45), side.pt(b1, 3.95, .05), side.pt(b0, 3.95, .05), c, CLOTH)
                m.quad(side.pt(b0, 2.98, 1.45), side.pt(b1, 2.98, 1.45), side.pt(b1, 3.25, 1.45), side.pt(b0, 3.25, 1.45), c, CLOTH)
    m.new()
    m.box(x0 - .2, y0 - .2, 4.1, x1 + .2, y1 + .2, 4.35, (.94, .88, .78))
    s.sign('自習咖啡廳', 41.2, H + .1, 1.2, .1, (1, .95, .82), wood, .15, gap=.2)
    # 直立招牌
    tex, ratio = m.letters('夜燈', 120, (1, .93, .62), (.23, .22, .36), vertical=True, gap=.12)
    h = 5.2
    w = h * ratio
    m.new()
    m.box(x1 - .1 - w, y0 - 1.25, 4.5, x1 - .1, y0 - .75, 4.5 + h, (.23, .22, .36))
    m.quad((x1 - .1 - w, y0 - 1.27, 4.5), (x1 - .1, y0 - 1.27, 4.5), (x1 - .1, y0 - 1.27, 4.5 + h), (x1 - .1 - w, y0 - 1.27, 4.5 + h), (1, 1, 1), TEX, tex=tex)
    m.new()
    m.box(x1 - .1 - w - .1, y0 - 1.3, 4.5 + h, x1, y0 - .7, 4.7 + h, (.95, .80, .46)), m.box(x1 - .1 - w - .1, y0 - 1.3, 4.3, x1, y0 - .7, 4.5, (.95, .80, .46))
    # 屋頂露台
    parapet(m, x0, y0, x1, y1, H, (.80, .48, .38), (.78, .60, .45), 1.0, .3, (.95, .89, .80))
    m.new()
    m.box(x0 + .6, y1 - 4.8, H, x0 + 6.6, y1 - .6, H + 2.8, brick, mat=BRICK)
    m.new()
    m.box(x0 + .3, y1 - 5.1, H + 2.8, x0 + 6.9, y1 - .3, H + 3.05, (.94, .88, .78), ROOF_GREY)
    Side(m, 'S', y1 - 4.8).quad(x0 + 2.4, x0 + 4.0, H, H + 2.1, .04, lit, WARM)
    m.new()
    m.box(x0 + 1, y1 - 2.2, H + 3.05, x0 + 2, y1 - 1.2, H + 4.8, brick, mat=BRICK)
    for x, y in ((44, -113.6), (48, -108), (51.6, -113)):
        parasol(m, x, y, H + .05, ((.96, .90, .78), (.90, .58, .40)), rng, 1.5)
    for i in range(4):
        planter_z(m, rng, x0 + 8 + i * 3.2, y1 - 1.4, x0 + 10.4 + i * 3.2, y1 - .6, H)
    # 木平台的座位、欄杆、燈串
    for x, y, c in ((32, -121, 0), (37.5, -124.5, 1), (41.5, -129, 0), (50, -122, 1), (54.5, -127.5, 0), (32.5, -129, 1), (57, -121, 1)):
        parasol(m, x, y, .12, (((.20, .46, .44), (.97, .94, .86)), ((.96, .90, .78), (.90, .58, .40)))[c], rng)
    d = plan.DECK
    m.new()
    for x in np.arange(d[0], d[2] + .1, 2.0):
        if 42.5 < x < 47.5:
            continue
        m.box(x - .06, d[1] - .06, 0, x + .06, d[1] + .06, 1.05, wood)
    m.box(d[0], d[1] - .05, .95, 42.6, d[1] + .05, 1.05, wood), m.box(47.4, d[1] - .05, .95, d[2], d[1] + .05, 1.05, wood)
    m.box(d[0], d[1] - .03, .5, 42.6, d[1] + .03, .57, wood), m.box(47.4, d[1] - .03, .5, d[2], d[1] + .03, .57, wood)
    poles = [(28.4, -131.6), (28.4, -118), (59.6, -131.6), (59.6, -118), (42.6, -131.8), (47.4, -131.8)]
    for x, y in poles:
        m.new()
        m.box(x - .08, y - .08, 0, x + .08, y + .08, 3.7, wood)
    for p, q in ((0, 1), (0, 4), (4, 5), (5, 2), (2, 3)):
        (ax, ay), (bx, by) = poles[p], poles[q]
        L = math.hypot(bx - ax, by - ay)
        k = max(3, int(L / 1.2))
        pts = [(ax + (bx - ax) * i / k, ay + (by - ay) * i / k, 3.65 - .9 * math.sin(math.pi * i / k) * min(1, L / 10)) for i in range(k + 1)]
        for a, b in zip(pts, pts[1:]):
            m.new()
            beam(m, a, b, .02, DARK)
            m.box(b[0] - .09, b[1] - .09, b[2] - .22, b[0] + .09, b[1] + .09, b[2], (1, .90, .56), mat=WARM)


def planter_z(m, rng, x0, y0, x1, y1, z):
    n = len(m.leaf)
    with m.at(0, 0, z):
        planter(m, rng, x0, y0, x1, y1, .45, FLOWERS, (.60, .42, .32))
    for i in range(n, len(m.leaf)):
        t, nn, c, k = m.leaf[i]
        m.leaf[i] = (t + np.array([0, 0, z], np.float32), nn, c, k)


def fitting(m, rng):
    """試衣間：粉色的小洋房，櫥窗裡是學姊們的衣服"""
    x0, y0, x1, y1, H = 66, 0, 86, 15, 7.4
    wall, trim, roof = (.975, .790, .800), (.995, .965, .945), (.500, .440, .640)
    m.new()
    m.box(x0, y0, 0, x1, y1, H, wall)
    m.new()
    m.box(x0 - .25, y0 - .25, 0, x1 + .25, y1 + .25, .5, (.90, .82, .80))
    s, e = Side(m, 'S', y0), Side(m, 'E', x1)
    dresses = [(.33, .52, .84), (.95, .55, .26), (.26, .62, .46), (.72, .58, .88), (.84, .28, .34)]
    k = 0
    for side, u0, u1, n in ((s, x0, x1, 5), (e, y0, y1, 3)):
        w = (u1 - u0) / n
        for i in range(n):
            a = u0 + i * w
            m.new()
            side.box(a + .4, a + w - .4, .5, 3.45, 0, .2, trim)
            door = side is s and i == 2
            side.quad(a + .62, a + w - .62, .2 if door else .8, 3.2, .22, (1.0, .93, .80), WARM)
            if door:
                side.box(a + w / 2 - .05, a + w / 2 + .05, .3, 3.2, .22, .32, (.80, .56, .50))
            else:
                c = dresses[k % 5]
                k += 1
                u = a + w / 2
                m.new()
                side.fan([(u - .52, .95), (u + .52, .95), (u + .2, 1.95), (u + .32, 2.45), (u + .1, 2.5), (u - .1, 2.5), (u - .32, 2.45), (u - .2, 1.95)], .25, c, CLOTH)
                side.fan([(u + .15 * math.cos(q * .785), 2.72 + .17 * math.sin(q * .785)) for q in range(8)], .26, (.94, .84, .78))
            m.new()
            side.box(a + .75, a + w - .75, 4.55, 6.75, 0, .16, trim)
            window(side, rng, a + .95, a + w - .95, 4.75, 6.55, trim, 1, 1, .8, d=.18)
            side.box(a + .6, a + w - .6, 4.25, 4.55, .16, .6, trim)
            planter_side(m, side, rng, a + .7, a + w - .7, 4.55)
            for j in range(6):  # 粉白條紋遮陽棚
                m.new()
                b0, b1 = a + .25 + (w - .5) * j / 6, a + .25 + (w - .5) * (j + 1) / 6
                c = ((.95, .48, .56), (1.0, .97, .95))[j % 2]
                m.quad(side.pt(b0, 3.35, 1.35), side.pt(b1, 3.35, 1.35), side.pt(b1, 4.05, .05), side.pt(b0, 4.05, .05), c, CLOTH)
                m.quad(side.pt(b0, 3.05, 1.35), side.pt(b1, 3.05, 1.35), side.pt(b1, 3.35, 1.35), side.pt(b0, 3.35, 1.35), c, CLOTH)
    m.new()
    m.box(x0 - .45, y0 - .45, H, x1 + .45, y1 + .45, H + .45, trim)
    # 曼薩爾屋頂：下段陡、上段平
    z0, z1, g = H + .45, H + 4.0, 1.9
    A = [(x0 - .2, y0 - .2), (x1 + .2, y0 - .2), (x1 + .2, y1 + .2), (x0 - .2, y1 + .2)]
    B = [(x0 + g, y0 + g), (x1 - g, y0 + g), (x1 - g, y1 - g), (x0 + g, y1 - g)]
    for i in range(4):
        j = (i + 1) % 4
        m.new()
        m.quad((*A[i], z0), (*A[j], z0), (*B[j], z1), (*B[i], z1), roof, TILE)
    m.new()
    m.box(B[0][0] - .2, B[0][1] - .2, z1, B[2][0] + .2, B[2][1] + .2, z1 + .3, trim, (.70, .66, .76))
    stairhouse(m, 78, 8.6, 82.5, 12.4, z1 + .3, 2.3, trim)
    ac(m, 70, 11, z1 + .3), ac(m, 73, 11, z1 + .3), ac(m, 70, 8.6, z1 + .3)
    for i in range(3):
        m.new()
        m.box(69 + i * 3, 3.2, z1 + .3, 71 + i * 3, 5.8, z1 + .62, (.90, .89, .92))
        m.quad((69.2 + i * 3, 3.4, z1 + .65), (70.8 + i * 3, 3.4, z1 + .65), (70.8 + i * 3, 5.6, z1 + .65), (69.2 + i * 3, 5.6, z1 + .65), (.52, .72, .84), GLASS)
    for side, us in ((s, (70, 82)), (e, (7.5,))):  # 圓頂老虎窗
        for u in us:
            m.new()
            side.box(u - 1.1, u + 1.1, z0 + .1, z0 + 2.5, -2.0, -.2, trim)
            arched(side, rng, u - .65, u + .65, z0 + .45, z0 + 2.2, trim, d=-.17, trim=.15)
            m.new()
            side.box(u - 1.3, u + 1.3, z0 + 2.5, z0 + 2.72, -2.2, 0, roof)
    w = s.sign('試衣間', 76, H + 1.9, 2.1, -.2, (.66, .30, .42), (1.0, .97, .94), .5, gap=.28, pad=.22)
    m.new()
    for u in (76 - w / 2 - .15, 76 + w / 2):
        s.box(u, u + .15, H + .8, H + 3.0, -.25, .36, (.95, .62, .66))
    s.box(76 - w / 2 - .15, 76 + w / 2 + .15, H + 2.95, H + 3.1, -.25, .36, (.95, .62, .66))
    for x in (64.2, 69.5, 82.5, 87.8):
        planter(m, rng, x - 1.3, -2.7, x + 1.3, -1.6, .45, FLOWERS[:3])
    bench(m, 73.2, -11.2, 180), bench(m, 78.8, -11.2, 180)
    for x, y in ((63.6, -12.6), (88.4, -12.6), (63.6, -7), (88.4, -7)):
        planter(m, rng, x - .8, y - .8, x + .8, y + .8, .5, FLOWERS[:3])


def planter_side(m, side, rng, u0, u1, z):
    """窗台的花"""
    n = len(m.leaf)
    if side.kind == 'S':
        pts = [(u0, side.p - .38), (u1, side.p - .38)]
    else:
        pts = [(side.p + .38, u0), (side.p + .38, u1)]
    with m.at(0, 0, z):
        hedge(m, pts, rng, .34, .38, flower=FLOWERS[:3], density=34, size=.14)
    for i in range(n, len(m.leaf)):
        t, nn, c, k = m.leaf[i]
        m.leaf[i] = (t + np.array([0, 0, z], np.float32), nn, c, k)


# ---------- 操場、游泳池、校門 ----------
def stand(m, rng):
    """看台：中間是有屋頂的司令台，兩側階梯座位面向跑道"""
    xf, xb = -28.6, -37.2
    base = (.86, .85, .86)
    for y0, y1 in ((-35, -8.5), (14.5, 41)):
        n = 7
        for k in range(n):
            x1 = xf - k * (xf - xb) / n
            m.new()
            m.box(xb, y0, 0, x1, y1, .55 + k * .48, base, (.92, .91, .91))
        m.new()
        m.box(xb - .2, y0 - .2, 0, xb, y1 + .2, .55 + n * .48 + .9, (.80, .80, .83))
        for k in range(1, n):
            x = xf - (k + .5) * (xf - xb) / n
            z = .55 + k * .48
            for i in range(int((y1 - y0 - .8) / .62)):
                y = y0 + .5 + i * .62
                if abs(y - (y0 + y1) / 2) < .75:
                    continue  # 走道
                c = (.95, .62, .32) if ((i // 5) + k) % 6 == 0 else (.32, .56, .80) if k % 2 else (.40, .64, .86)
                m.box(x - .22, y, z, x + .22, y + .46, z + .26, c), m.box(x - .3, y, z + .1, x - .22, y + .46, z + .62, c)
        m.new()
        for y in (y0, y1):
            beam(m, (xf, y, 1.5), (xb, y, 4.9), .04, (.75, .78, .84))
            for k in range(n + 1):
                x = xf - k * (xf - xb) / n
                m.box(x - .03, y - .03, .5 + min(k, n - 1) * .48, x + .03, y + .03, 1.5 + k * 3.4 / n, (.75, .78, .84))
    # 司令台
    y0, y1 = -7.5, 13.5
    m.new()
    m.box(xb, y0, 0, xf + 1.2, y1, 1.3, (.90, .84, .76), (.95, .90, .82))
    m.new()
    m.box(xb, y0, 1.3, xb + .5, y1, 6.6, (.95, .93, .90))
    Side(m, 'E', xb + .5).sign('運動場', 3, 4.9, 1.5, 0, (.20, .40, .60), (.95, .93, .90), .04, gap=.5, pad=.05, weight=900)
    for k in range(4):
        for y in (-4.5, 9.5):
            m.new()
            m.box(xf + 1.2 + k * .4, y - 1, 0, xf + 1.6 + k * .4, y + 1, 1.3 - (k + 1) * .26, (.93, .88, .80))
    for y in (y0 + .6, 3, y1 - .6):
        m.new()
        m.cyl(xf + .6, y, 1.3, 6.4, .17, c=(.90, .92, .94), n=10)
    n = 10  # 弧形屋頂
    for i in range(n):
        t0, t1 = i / n, (i + 1) / n
        z = lambda t: 6.3 + 1.9 * math.sin(math.pi * (.16 + t * .62))  # noqa: E731
        u = lambda t: xb - 1.2 + (xf + 2.6 - xb + 1.2) * t  # noqa: E731
        m.new()
        c = (.965, .965, .96) if i % 2 else (.90, .93, .95)
        m.quad((u(t0), y0 - 1.2, z(t0)), (u(t1), y0 - 1.2, z(t1)), (u(t1), y1 + 1.2, z(t1)), (u(t0), y1 + 1.2, z(t0)), c)
        m.quad((u(t0), y0 - 1.2, z(t0) - .25), (u(t1), y0 - 1.2, z(t1) - .25), (u(t1), y0 - 1.2, z(t1)), (u(t0), y0 - 1.2, z(t0)), (.36, .60, .80))
    m.new()
    m.box(u(1) - .05, y0 - 1.2, z(1) - .3, u(1) + .08, y1 + 1.2, z(1) + .02, (.36, .60, .80))
    m.new()
    m.box(xf + .2, 2.4, 1.3, xf + .8, 3.6, 2.4, WOOD)


def goal(m, x, y, a, w=5.0, h=2.1, d=1.6):
    with m.at(x, y, 0, a):
        m.new()
        c = (.97, .97, .97)
        for s in (-1, 1):
            beam(m, (s * w / 2, 0, 0), (s * w / 2, 0, h), .07, c), beam(m, (s * w / 2, 0, h), (s * w / 2, d, 0), .045, c), beam(m, (s * w / 2, 0, .05), (s * w / 2, d, .05), .04, c)
        beam(m, (-w / 2, 0, h), (w / 2, 0, h), .07, c), beam(m, (-w / 2, d, .05), (w / 2, d, .05), .04, c)
        for i in range(1, 10):
            u = -w / 2 + w * i / 10
            beam(m, (u, 0, h), (u, d, .05), .012, (.90, .92, .94))
        for i in range(1, 5):
            t = i / 5
            beam(m, (-w / 2, d * t, h * (1 - t)), (w / 2, d * t, h * (1 - t)), .012, (.90, .92, .94))


def hoop(m, x, y, a):
    """籃球架，籃框朝 +y"""
    with m.at(x, y, 0, a):
        m.new()
        m.box(-.35, -1.9, 0, .35, -1.1, .5, (.34, .46, .66))
        beam(m, (0, -1.5, .5), (0, -1.2, 3.1), .12, (.34, .46, .66)), beam(m, (0, -1.25, 3.0), (0, -.1, 3.3), .09, (.34, .46, .66))
        m.new()
        m.box(-.9, -.08, 2.9, .9, 0, 4.0, (.96, .97, .98))
        m.new()
        for u0, u1, z0, z1 in ((-.9, .9, 2.9, 2.98), (-.9, .9, 3.92, 4.0), (-.9, -.82, 2.9, 4.0), (.82, .9, 2.9, 4.0), (-.3, .3, 3.1, 3.16), (-.3, .3, 3.5, 3.56), (-.3, -.24, 3.1, 3.56), (.24, .3, 3.1, 3.56)):
            m.box(u0, 0, z0, u1, .03, z1, (.92, .42, .30)), m.box(u0, -.11, z0, u1, -.08, z1, (.92, .42, .30))
        m.new()
        for i in range(10):
            t0, t1 = 6.2832 * i / 10, 6.2832 * (i + 1) / 10
            beam(m, (.24 * math.cos(t0), .3 + .24 * math.sin(t0), 3.05), (.24 * math.cos(t1), .3 + .24 * math.sin(t1), 3.05), .03, (.94, .46, .28))


def fence(m, pts, h=1.5, step=2.0, c=(.86, .90, .93), rails=3):
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        L = math.hypot(x1 - x0, y1 - y0)
        n = max(1, round(L / step))
        m.new()
        for i in range(n + 1):
            x, y = x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n
            m.box(x - .05, y - .05, 0, x + .05, y + .05, h, c)
        for k in range(rails):
            z = h * (k + 1) / rails - .05
            beam(m, (x0, y0, z), (x1, y1, z), .03, c)


def sports(m, rng):
    stand(m, rng)
    cy = plan.TRACK['cy']
    goal(m, 0, cy + 26.1, 0), goal(m, 0, cy - 26.1, 180)
    for bx, by in plan.COURTS:
        hoop(m, bx - 14.0, by, -90), hoop(m, bx + 14.0, by, 90)
    # 游泳池：更衣室、跳台、躺椅、矮圍籬
    x0, y0, x1, y1 = plan.POOL
    wall = (.955, .965, .965)
    m.new()
    m.box(x0 + 1, -35, 0, x1 - 1, -30, 3.3, wall)
    s = Side(m, 'S', -35)
    for i in range(9):
        u = x0 + 2.2 + i * 3.45
        m.new()
        if i in (2, 6):
            s.box(u, u + 1.5, 0, 2.4, 0, .06, ((.34, .60, .82), (.94, .56, .58))[i == 6])
        else:
            window(s, rng, u, u + 2.0, 1.5, 2.5, (.90, .94, .95), 1, 0, 0)
    m.new()
    m.box(x0 + .5, -36.3, 3.3, x1 - .5, -29.5, 3.6, (.36, .66, .78), (.60, .79, .86))
    for i in range(36):
        m.new()
        x = x0 + .9 + i * .96
        m.box(x - .06, -36.3, 3.6, x + .06, -29.5, 3.70, (.66, .82, .88))
    for i in range(4):
        m.new()
        m.box(x0 + 4.2 + i * 7.7, -34.4, 3.6, x0 + 7.0 + i * 7.7, -31.6, 3.95, (.90, .93, .95))
        m.quad((x0 + 4.4 + i * 7.7, -34.2, 3.98), (x0 + 6.8 + i * 7.7, -34.2, 3.98), (x0 + 6.8 + i * 7.7, -31.8, 3.98), (x0 + 4.4 + i * 7.7, -31.8, 3.98), (.50, .72, .84), GLASS)
    w = plan.WATER
    for i in range(5):
        y = w[1] + (w[3] - w[1]) * (i + .5) / 5
        m.new()
        m.box(w[2] + .5, y - .35, 0, w[2] + 1.2, y + .35, .55, (.95, .96, .96), (.34, .60, .82))
    for i in range(6):
        with m.at(x0 + 9 + i * 3.4, y0 + 3.2, 0, 180 + rng.uniform(-6, 6)):
            m.new()
            m.box(-.35, -1.0, .28, .35, .5, .36, (.97, .97, .95)), m.quad((-.35, .5, .36), (.35, .5, .36), (.35, 1.05, .85), (-.35, 1.05, .85), (.97, .97, .95))
            m.box(-.3, -.9, .36, .3, .3, .40, [(.40, .70, .86), (.97, .70, .50)][i % 2])
    for i in range(3):
        parasol_only(m, x0 + 10.7 + i * 6.8, y0 + 3.4, ((.36, .66, .82), (.98, .97, .94)))
    fence(m, [(x0, y1), (x0, -42)], 1.5), fence(m, [(x0, -48), (x0, y0), (x1, y0), (x1, y1)], 1.5)


def parasol_only(m, x, y, colors, r=1.5):
    with m.at(x, y):
        m.new()
        m.cyl(0, 0, 0, 2.5, .05, c=(.93, .93, .92), n=6)
        m.new()
        for i in range(8):
            a0, a1 = 6.2832 * i / 8, 6.2832 * (i + 1) / 8
            p, q = (r * math.cos(a0), r * math.sin(a0), 2.2), (r * math.cos(a1), r * math.sin(a1), 2.2)
            m.quad((0, 0, 2.8), p, q, q, colors[i % 2], CLOTH)


def fountain(m, rng):
    x, y = plan.FOUNTAIN
    stone = (.93, .89, .84)
    m.new()
    for i in range(28):
        t0, t1 = 6.2832 * i / 28, 6.2832 * (i + 1) / 28
        P = lambda r, t, z: (x + r * math.cos(t), y + r * math.sin(t), z)  # noqa: E731
        m.quad(P(4.6, t0, 0), P(4.6, t1, 0), P(4.6, t1, .75), P(4.6, t0, .75), stone)
        m.quad(P(4.0, t0, .75), P(4.6, t0, .75), P(4.6, t1, .75), P(4.0, t1, .75), (.97, .94, .90))
        m.quad(P(4.0, t1, .4), P(4.0, t0, .4), P(4.0, t0, .75), P(4.0, t1, .75), stone)
    m.new()
    m.cyl(x, y, 0, .5, 4.05, c=(.42, .78, .88), n=28, mat=WATER)
    m.new()
    m.cyl(x, y, .5, 1.7, .45, .35, c=stone, n=12)
    m.cyl(x, y, 1.5, 1.95, .5, 1.75, c=stone, top=(.60, .87, .93), n=20)
    m.cyl(x, y, 1.95, 2.9, .28, .22, c=stone, n=12)
    m.cyl(x, y, 2.75, 3.05, .3, .95, c=stone, top=(.66, .90, .95), n=16)
    m.new()
    for i in range(12):
        t = 6.2832 * i / 12
        for r0, z0, r1, z1, w in ((1.7, 1.95, 2.15, .5, .10), (.9, 3.05, 1.15, 1.95, .07)):
            a, b = (x + r0 * math.cos(t), y + r0 * math.sin(t), z0), (x + r1 * math.cos(t), y + r1 * math.sin(t), z1)
            beam(m, a, b, w * .5, (.86, .96, .98), WATER)
    m.cyl(x, y, 3.05, 4.1, .12, .03, c=(.90, .97, .99), n=8, mat=WATER)
    for i in range(6):
        t = i * 60 + 30
        bench(m, x + 7.9 * math.cos(math.radians(t)), y + 7.9 * math.sin(math.radians(t)), t - 90)
    for i in range(4):
        a0 = i * 90 + 18
        pts = [(x + 11.3 * math.cos(math.radians(a0 + k * 9)), y + 11.3 * math.sin(math.radians(a0 + k * 9))) for k in range(7)]
        hedge(m, pts, rng, 1.3, .6, flower=FLOWERS, density=20, size=.24)


def gate(m, rng):
    """校門：門柱、警衛室、校名牆、圍牆"""
    stone, cap = (.88, .78, .68), (.97, .94, .89)
    Y = -152.6
    for x in (-13.2, -8.4, 8.4, 13.2):
        h = 5.0 if abs(x) < 10 else 4.0
        m.new()
        m.box(x - .75, Y - .75, 0, x + .75, Y + .75, h, stone)
        m.new()
        m.box(x - .95, Y - .95, h, x + .95, Y + .95, h + .35, cap), m.box(x - .9, Y - .9, 0, x + .9, Y + .9, .6, (.78, .70, .62))
        m.new()
        m.box(x - .3, Y - .3, h + .35, x + .3, Y + .3, h + .95, (1, .93, .72), mat=WARM)
    m.new()  # 校名牆朝著馬路
    m.box(-31, Y - .5, 0, -15, Y + .5, 2.9, stone)
    m.new()
    m.box(-31.3, Y - .7, 2.9, -14.7, Y + .7, 3.2, cap), m.box(-31.2, Y - .6, 0, -14.8, Y + .6, .5, (.78, .70, .62))
    Side(m, 'S', Y - .5).sign('醫學大學', -23, 1.75, 1.9, 0, (.42, .29, .22), stone, .03, serif=True, weight=900, gap=.45, pad=.04)
    planter(m, rng, -31, Y - 2.1, -15, Y - .9, .35, FLOWERS, (.80, .74, .68))
    gx = -144  # 警衛室
    m.new()
    m.box(-1.5, gx - 2.4, .2, 1.5, gx + 2.4, 3.2, CREAM)
    m.new()
    m.box(-2.3, gx - 3.2, 3.2, 2.3, gx + 3.2, 3.55, (.88, .50, .34), (.93, .58, .40))
    for side, u0, u1 in ((Side(m, 'S', gx - 2.4), -1.2, 1.2), (Side(m, 'E', 1.5), gx - 2.0, gx + 2.0)):
        m.new()
        window(side, rng, u0, u1, 1.3, 2.8, (.96, .95, .92), 1, 0, 0)
    for s in (-1, 1):  # 柵欄機
        y = gx - 3.6 if s > 0 else gx + 3.6
        m.new()
        m.box(s * 2.0 - .2, y - .2, .2, s * 2.0 + .2, y + .2, 1.3, (.96, .74, .30))
        for k in range(7):
            m.box(s * (2.1 + k * .72), y - .05, 1.02, s * (2.1 + (k + 1) * .72), y + .05, 1.16, ((.92, .34, .30), (.98, .97, .95))[k % 2])
    # 圍牆：矮磚牆加欄杆，裡面一排樹籬
    runs = [[(-107.5, Y), (-31.2, Y)], [(14.2, Y), (42.6, Y)], [(47.4, Y), (105.6, Y)], [(105.6, Y), (105.6, -127)], [(105.6, -117), (105.6, 73)],
            [(105.6, 91), (105.6, 157)]]
    for a, b in runs:
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        n = max(1, round(L / 4.5))
        m.new()
        if a[1] == b[1]:
            m.box(a[0], Y - .2, 0, b[0], Y + .2, .8, (.84, .62, .52), (.95, .92, .88))
        else:
            m.box(a[0] - .2, a[1], 0, a[0] + .2, b[1], .8, (.84, .62, .52), (.95, .92, .88))
        for i in range(n + 1):
            x, y = a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n
            m.new()
            m.box(x - .28, y - .28, 0, x + .28, y + .28, 1.9, (.92, .86, .79)), m.box(x - .36, y - .36, 1.9, x + .36, y + .36, 2.06, cap)
        m.new()
        for z in (1.1, 1.65):
            beam(m, (*a, z), (*b, z), .035, (.66, .70, .76))
        dx, dy = (0, 1.5) if a[1] == b[1] else (-1.5, 0)
        hedge(m, [(a[0] + dx, a[1] + dy), (b[0] + dx, b[1] + dy)], rng, 1.1, 1.0)


def props(m, rng):
    """路燈、車、機車、長椅、樹籬、公車站"""
    for y in (-52, -28, -12, 12, 30, 58):
        lamp(m, -45.1, y, 180), lamp(m, -54.9, y + 6, 0)
    for y in (-54, -30, -18, 8, 30, 66):
        lamp(m, 45.1, y, 0), lamp(m, 54.9, y + 5, 180)
    for x in (-98, -80, -26, 27, 72, 92):
        lamp(m, x, 77.1, 90), lamp(m, x + 7, 86.9, -90) if x not in (-26, 27) else None
    for x in (-27, 27):
        lamp(m, x, -86.9, 90), lamp(m, x * .8, -77.1, -90)
    for y in (-100, -116, -134):
        lamp(m, -8.4, y, 0), lamp(m, 8.4, y, 180)
    for x in range(-215, 105, 30):
        if abs(x) > 18:
            lamp(m, x, -159.3, -90, 8, 2.4), lamp(m, x + 15, -176.7, 90, 8, 2.4)
    for y in range(-140, 240, 30):
        if abs(y - 82) > 14:
            lamp(m, 113.3, y, 0, 8, 2.4)
        lamp(m, 130.7, y + 15, 180, 8, 2.4)
    for x, y, a in ((112.6, -158.6, 90), (131.4, -158.6, 180), (131.4, -177.4, -90), (112.6, -177.4, 0)):  # 紅綠燈
        with m.at(x, y, 0, a):
            m.new()
            m.cyl(0, 0, 0, 5.8, .13, c=(.44, .48, .56), n=8)
            beam(m, (0, 0, 5.6), (-5.2 if a in (90, -90) else 5.2, 0, 5.8), .07, (.44, .48, .56))
            m.new()
            u = -5.2 if a in (90, -90) else 5.2
            m.box(u - .65, -.16, 5.45, u + .65, .16, 5.95, (.24, .28, .34))
            for k, c in enumerate(((.92, .30, .28), (.98, .78, .30), (.36, .84, .56))):
                for s in (-1, 1):
                    m.box(u - .5 + k * .36, s * .16, 5.56, u - .24 + k * .36, s * .19, 5.84, c)
    # 停車場
    paints = [(.96, .96, .95), (.96, .96, .95), (.80, .82, .85), (.36, .39, .46), (.24, .36, .60), (.80, .26, .26), (.95, .80, .36), (.46, .66, .74), (.88, .84, .76)]
    for yc, flip in ((39.5, 180), (50.8, 0), (55.6, 180), (66.5, 0)):
        for i in range(12):
            if rng.uniform() < .34 or (yc > 60 and i < 2):
                continue
            car(m, 68 + 2.55 * (i + .5), yc + rng.uniform(-.2, .2), flip + (180 if rng.uniform() < .3 else 0) + rng.uniform(-1.5, 1.5), paints[rng.integers(len(paints))])
    car(m, 74, 45.0, -90, (.96, .96, .95))
    # 路上的車（靠右行駛）
    yellow = (.985, .775, .235)
    car(m, -36, 95.2, 90, yellow, True), car(m, -24.5, 95.2, 90, (.96, .96, .95))
    car(m, -88, 84.1, 90, (.24, .36, .60)), car(m, 84, 80.0, -90, yellow, True), car(m, 52.1, 18, 0, (.80, .26, .26)), car(m, -52.1, 16, 180, (.96, .96, .95))
    car(m, -48, -30, 0, (.46, .66, .74)), car(m, 4.9, -120, 0, (.96, .96, .95)), car(m, 22, -84.1, -90, (.36, .39, .46))
    van(m, 15.6, 117.5, 180)
    for x, y, a, c in ((120, -92, 180, paints[0]), (116.1, -66, 180, paints[5]), (124, -38, 0, yellow), (127.9, -112, 0, paints[3]), (120, 6, 180, paints[4]),
                       (127.9, 24, 0, paints[0]), (124, 58, 0, paints[2]), (116.1, 44, 180, yellow), (120, 130, 180, paints[0]), (-60, -170, -90, paints[0]), (-92, -166, 90, yellow),
                       (-34, -162.1, 90, paints[4]), (34, -173.9, -90, paints[2]), (-130, -173.9, -90, paints[5]), (62, -166, 90, paints[0]), (88, -170, -90, paints[3])):
        car(m, x, y, a, c, c == yellow)
    bus(m, 116.0, -30, 180), bus(m, -20, -174.0, -90, (.42, .58, .84))
    # 機車
    sc = [(.95, .96, .96), (.94, .46, .40), (.36, .60, .84), (.30, .32, .38), (.97, .80, .38), (.52, .78, .70), (.95, .70, .76)]
    for y, a in ((-128.3, 0), (-115.9, 180)):
        for i in range(32):
            if rng.uniform() < .82:
                scooter(m, 65.5 + i, y, a + rng.uniform(-5, 5), sc[rng.integers(len(sc))])
    for i in range(9):
        scooter(m, 67 + i * 1.05, -96.9, rng.uniform(-5, 5), sc[rng.integers(len(sc))]) if rng.uniform() < .8 else None
    # 公車站
    m.new()
    m.box(70, -158.9, 2.5, 77, -156.9, 2.65, (.36, .60, .70), (.60, .78, .84))
    for x in (70.3, 76.7):
        m.box(x - .06, -157.1, 0, x + .06, -156.98, 2.5, (.55, .60, .68))
    m.box(70.3, -157.1, .5, 76.7, -157.04, 2.2, (.66, .82, .88), mat=GLASS)
    bench(m, 73.5, -157.7, 180)
    # 腳踏車架
    for i in range(10):
        with m.at(70.5 + i * .85, 100.6, 0, rng.uniform(-4, 4)):
            m.new()
            for v in (-.5, .5):
                wheel(m, 0, v, .33, 1, .02, (.28, .30, .36)), wheel(m, 0, v, .33, -1, .02, (.28, .30, .36))
            beam(m, (0, -.5, .33), (0, .1, .75), .03, sc[i % len(sc)]), beam(m, (0, .1, .75), (0, .5, .33), .03, sc[i % len(sc)])
            beam(m, (0, -.15, .55), (0, -.2, .95), .03, DARK), beam(m, (-.22, .2, 1.0), (.22, .2, 1.0), .025, DARK)
    # 長椅：跑道步道外側、花園
    t = plan.TRACK
    for y in (-16, 2, 20):
        bench(m, t['width'] + 4.4, y, -90)
    for a in (35, 145, 215, 325):
        r = t['width'] + 4.5
        cy = t['cy'] + (t['half'] - t['width']) * (1 if a < 180 else -1)
        if a in (145, 215):
            continue
        bench(m, t['cx'] + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a)), a - 90)
    for x, y, c in ((66, -104, 0), (72, -101.5, 1), (62, -110, 1)):
        parasol(m, x, y, 0, (((.95, .62, .50), (.98, .96, .92)), ((.36, .62, .76), (.98, .96, .92)))[c], rng)
    for x, y, a in ((-12, 61, 0), (12, 70, 180), (26, 69, 180), (-26, 61.5, 0), (-7.5, 102.9, 0)):
        bench(m, x, y, a)
    # 操場外圍和建築前的樹籬
    runs = [[(-41.2, -40), (-41.2, -50)], [(41.2, -40), (41.2, -12)], [(41.2, -4), (41.2, 58)], [(-34, -52.2), (-13, -52.2)], [(13, -52.2), (34, -52.2)],
            [(-62, 24), (-62, 15)], [(-62, 62.5), (-62, 72)], [(-66, -52), (-66, -66)], [(-66, -40), (-66, -27)], [(34, 99.5), (50.5, 99.5)], [(65.5, 99.5), (83, 99.5)],
            [(-64, 99.5), (-64, 90)], [(60.5, -92.5), (60.5, -80)], [(62, 37), (62, 47)], [(62, 59), (62, 69)], [(66, 34.6), (98, 34.6)]]
    for r in runs:
        hedge(m, r, rng, 1.1, .9)
    hedge(m, [(-38, 89.2), (-23, 89.2)], rng, 2.2, .55, flower=FLOWERS, density=18, size=.26)  # 接送區的花圃
    hedge(m, [(0, -101.5), (0, -139)], rng, 2.0, .5, flower=FLOWERS, density=18, size=.26)  # 分隔島
    for x0, x1 in ((-62, -52), (-44, -34)):
        hedge(m, [(x0, -139.6), (x1, -139.6)], rng, 1.3, .6, flower=FLOWERS, density=20, size=.24)


def pond(m, rng):
    """生態池：岸邊的蘆葦和石頭、荷葉、六角涼亭、木棧橋"""
    cx, cy = plan.POND
    P, N, C = [], [], []
    for _ in range(900):
        a = rng.uniform(0, 6.283)
        if -.45 < a < .95 or a > 6.0:
            continue  # 涼亭這側留空
        r = 1 + .09 * math.sin(2 * a + .6) + .06 * math.sin(3 * a + 2) + .03 * math.sin(5 * a)
        k = r * 14.9 * rng.uniform(.95, 1.06) / 14.9
        x, y = cx + 16.5 * k * math.cos(a), cy + 13.5 * k * math.sin(a)
        h = rng.uniform(.7, 1.5) * (1 + .4 * math.sin(a * 7))
        t, w = rng.uniform(0, 3.14), .12
        dx, dy = math.cos(t) * w, math.sin(t) * w
        P.append([(x - dx, y - dy, 0), (x + dx, y + dy, 0), (x + rng.normal(0, .25), y + rng.normal(0, .25), h)])
        N.append((rng.normal(0, .3), rng.normal(0, .3), 1.0))
        C.append(np.array([(.52, .66, .28), (.44, .60, .28), (.66, .68, .34)][rng.integers(3)]) * rng.uniform(.9, 1.1))
    n = np.array(N, np.float32)
    m.leaf.append((np.array(P, np.float32), n / np.linalg.norm(n, axis=1, keepdims=True), np.array(C, np.float32), 2))
    for _ in range(46):  # 荷葉，開幾朵花
        a, k = rng.uniform(2.2, 5.6), rng.uniform(.45, .86)
        x, y, r = cx + 15 * k * math.cos(a), cy + 12 * k * math.sin(a), rng.uniform(.4, .75)
        m.new()
        m.cyl(x, y, .02, .08, r, c=(.40, .62, .34), top=[(.46, .68, .36), (.40, .62, .36)][rng.integers(2)], n=10)
        if rng.uniform() < .25:
            m.cyl(x + .1, y, .08, .42, .12, .24, c=(.98, .74, .82), n=7)
    for _ in range(40):  # 石頭
        a = rng.uniform(0, 6.283)
        r = 1 + .09 * math.sin(2 * a + .6) + .06 * math.sin(3 * a + 2) + .03 * math.sin(5 * a)
        k = r * rng.uniform(1.0, 1.05)
        s = rng.uniform(.3, .75)
        m.new()
        m.dome(cx + 16.5 * k * math.cos(a), cy + 13.5 * k * math.sin(a), 0, s, s * .7, (.76, .74, .72), 7, 3)
    # 六角涼亭
    px, py = plan.PAVILION
    hexa = [(px + 3.4 * math.cos(math.radians(60 * i + 30)), py + 3.4 * math.sin(math.radians(60 * i + 30))) for i in range(6)]
    m.new()
    m.prism(hexa, 0, .4, (.84, .79, .73), (.90, .85, .78))
    m.new()
    for x, y in hexa:
        m.cyl(px + (x - px) * .86, py + (y - py) * .86, .4, 3.1, .14, c=(.70, .30, .25), n=8)
    for i in range(6):
        a, b = hexa[i], hexa[(i + 1) % 6]
        m.new()
        beam(m, (px + (a[0] - px) * .86, py + (a[1] - py) * .86, 3.0), (px + (b[0] - px) * .86, py + (b[1] - py) * .86, 3.0), .11, (.70, .30, .25))
        if i not in (0, 5):
            beam(m, (px + (a[0] - px) * .84, py + (a[1] - py) * .84, .85), (px + (b[0] - px) * .84, py + (b[1] - py) * .84, .85), .09, WOOD)
        m.new()
        k = 1.28
        m.quad((px + (a[0] - px) * k, py + (a[1] - py) * k, 2.95), (px + (b[0] - px) * k, py + (b[1] - py) * k, 2.95), (px, py, 5.3), (px, py, 5.3), (.36, .56, .50), TILE)
        beam(m, (px + (a[0] - px) * k, py + (a[1] - py) * k, 2.98), (px, py, 5.35), .09, (.46, .66, .58))
    m.cyl(px, py, 5.2, 6.0, .22, .05, c=(.93, .78, .42), n=8)
    # 伸進池子的木棧台
    m.new()
    for i in range(12):
        m.box(-126.5 + i * .5, 17.4, .32, -126.08 + i * .5, 20.4, .42, (.72, .53, .38))
    for x in (-126.3, -123.5):
        for y in (17.5, 20.3):
            m.box(x - .08, y - .08, 0, x + .08, y + .08, 1.25, WOOD)
    beam(m, (-126.3, 17.5, 1.15), (-126.3, 20.3, 1.15), .05, WOOD), beam(m, (-126.3, 17.5, 1.15), (-120.9, 17.5, 1.15), .05, WOOD), beam(m, (-126.3, 20.3, 1.15), (-122.6, 20.3, 1.15), .05, WOOD)
    bench(m, -113.6, 27.5, 130), bench(m, -148, -3.6, 20)


def herbs(m, rng):
    """藥用植物園：木框苗床種一排排藥草、玻璃溫室、入口的木架"""
    kinds = [((.36, .58, .28), None, .55), ((.50, .66, .30), None, .40), ((.42, .60, .40), [(.66, .50, .86), (.74, .60, .90)], .70), ((.38, .58, .28), [(1.0, .84, .36), (.99, .74, .30)], .60),
             ((.34, .54, .32), [(.98, .97, .94)], .50), ((.56, .42, .46), None, .50), ((.40, .60, .30), [(.96, .56, .58)], .65), ((.60, .72, .42), None, .35)]
    for n, b in enumerate(plan.BEDS):
        m.new()
        t = .16
        for a in ((b[0], b[1], b[2], b[1] + t), (b[0], b[3] - t, b[2], b[3]), (b[0], b[1], b[0] + t, b[3]), (b[2] - t, b[1], b[2], b[3])):
            m.box(a[0], a[1], 0, a[2], a[3], .34, (.66, .47, .33), (.78, .58, .42))
        rows = 4
        for k in range(rows):
            c, f, h = kinds[(n * 3 + k // 2) % len(kinds)]
            y = b[1] + (b[3] - b[1]) * (k + .5) / rows
            hedge(m, [(b[0] + .7, y), (b[2] - .7, y)], rng, .85, h + .25, c, density=17, size=.20, flower=f)
        m.new()  # 植物名牌
        for k in (0, 1):
            x = b[0] + 1.0 + k * (b[2] - b[0] - 2.0)
            m.box(x - .03, b[1] - .12, 0, x + .03, b[1] - .06, .62, WOOD), m.box(x - .24, b[1] - .16, .55, x + .24, b[1] - .12, .86, (.97, .96, .92))
    # 溫室：白色骨架、斜屋頂
    x0, y0, x1, y1 = plan.GLASSHOUSE
    H, R = 2.7, 4.6
    frame, panes = (.965, .970, .965), [(.56, .78, .70), (.62, .83, .76), (.52, .74, .68), (.66, .85, .80)]
    ym = (y0 + y1) / 2
    k = 9
    w = (x1 - x0) / k
    s, e = Side(m, 'S', y0), Side(m, 'E', x1)
    for i in range(k):
        a = x0 + i * w
        m.new()
        s.quad(a, a + w, .35, H, 0, panes[(i * 3) % 4], GLASS)
        m.new()
        m.quad((a, y0, H), (a + w, y0, H), (a + w, ym, R), (a, ym, R), panes[(i * 3 + 1) % 4], GLASS)
        m.new()
        m.quad((a + w, y1, H), (a, y1, H), (a, ym, R), (a + w, ym, R), panes[(i + 2) % 4], GLASS)
    m.new()
    m.quad((x1, y0, .35), (x1, y1, .35), (x1, y1, H), (x1, y0, H), panes[1], GLASS)
    m.quad((x1, y0, H), (x1, y1, H), (x1, ym, R), (x1, ym, R), panes[2], GLASS)
    m.new()
    m.box(x0 - .1, y0 - .1, 0, x1 + .1, y1 + .1, .35, (.86, .80, .74))
    m.new()
    for i in range(k + 1):
        a = x0 + i * w
        beam(m, (a, y0, .3), (a, y0, H), .06, frame), beam(m, (a, y0, H), (a, ym, R), .06, frame), beam(m, (a, y1, H), (a, ym, R), .06, frame)
    for p, q in (((x0, y0, H), (x1, y0, H)), ((x0, ym, R), (x1, ym, R)), ((x0, (y0 + ym) / 2, (H + R) / 2), (x1, (y0 + ym) / 2, (H + R) / 2)), ((x1, y0, .3), (x1, y0, H)), ((x1, y1, .3), (x1, y1, H)),
                 ((x1, y0, H), (x1, y1, H)), ((x1, ym, H), (x1, ym, R)), ((x0, y0, 1.5), (x1, y0, 1.5))):
        beam(m, p, q, .07, frame)
    m.new()
    e.box(ym - .8, ym + .8, .35, 2.45, 0, .08, frame), e.quad(ym - .65, ym + .65, .5, 2.3, .1, (.44, .64, .62), GLASS)
    # 東邊入口的木架和招牌，招牌朝南
    gx = plan.GARDEN[2]
    for y in (-45.0, -41.0):
        m.new()
        m.box(gx - .15, y - .15, 0, gx + .15, y + .15, 3.1, WOOD), m.box(gx + 1.85, y - .15, 0, gx + 2.15, y + .15, 3.1, WOOD)
        m.box(gx - .5, y - .1, 3.1, gx + 2.5, y + .1, 3.3, (.74, .52, .37))
    m.new()
    for i in range(6):
        m.box(gx - .1 + i * .42, -45.7, 3.3, gx + .06 + i * .42, -40.3, 3.42, (.78, .57, .41))
    Side(m, 'S', plan.GARDEN[1] - 1.2).sign('藥用植物園', -130, 1.5, 1.35, 0, (.98, .95, .88), (.44, .31, .24), .16, serif=True, weight=900, gap=.22, pad=.16)
    m.new()
    for x in (-132.6, -127.4):
        m.box(x - .1, plan.GARDEN[1] - 1.2, 0, x + .1, plan.GARDEN[1] - 1.0, 2.3, WOOD)
    # 矮圍籬，兩個入口留空
    g = plan.GARDEN
    c = (.80, .62, .46)
    fence(m, [(-142, g[3]), (g[0], g[3]), (g[0], g[1]), (g[2], g[1]), (g[2], -45.2)], .9, 2.4, c, 2), fence(m, [(g[2], -40.8), (g[2], g[3]), (-138, g[3])], .9, 2.4, c, 2)
    bench(m, -139.4, -47.9, 0), bench(m, -149.8, -39.6, 90)


PARTS = [library, anatomy, hospital, lab, admin, dorm, cafe, fitting, sports, fountain, gate, props, pond, herbs, people.people]


def build(trees, keep, seed=5):
    """keep(x, y, r)：畫面看得到才種樹，省時間"""
    m = Mesh()
    for i, f in enumerate(PARTS):
        f(m, np.random.default_rng(seed + i))
    c = plan.CAMPUS
    forest(m, [(x, y, r, h, k, c[0] - 3 < x < c[2] + 30 and c[1] - 30 < y < c[3]) for x, y, r, h, k in trees if keep(x, y, max(r, h))])
    return m
