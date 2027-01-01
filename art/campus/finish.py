"""成品處理：樹葉的部分用筆觸濾鏡併成一塊一塊的色塊，看起來像畫的（建築、道路、字都不動），再調色。publish.py 會呼叫。"""
import math

import cv2
import numpy as np
from numba import njit, prange

import render


@njit(parallel=True, fastmath=True, cache=True)
def brush(img, r, q):
    """Generalized Kuwahara：每個點看周圍八個方向，取最均勻那幾個方向的平均，細碎的雜點會併成筆觸"""
    h, w = img.shape[:2]
    out = np.empty_like(img)
    n = 2 * r + 1
    W = np.zeros((8, n, n), np.float32)
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            d = math.sqrt(dx * dx + dy * dy)
            if d > r + .3:
                continue
            g = math.exp(-d * d / (2 * (r * .55) ** 2))
            a = math.atan2(dy, dx)
            for k in range(8):
                t = abs((a - k * math.pi / 4 + math.pi) % (2 * math.pi) - math.pi)
                W[k, dy + r, dx + r] = g * (1.0 if d == 0 else max(0.0, 1 - t / (math.pi / 3.2)))
    for y in prange(h):
        for x in range(w):
            tot, c0, c1, c2 = 0.0, 0.0, 0.0, 0.0
            for k in range(8):
                s, a0, a1, a2, b0, b1, b2 = 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0
                for dy in range(-r, r + 1):
                    yy = min(max(y + dy, 0), h - 1)
                    for dx in range(-r, r + 1):
                        g = W[k, dy + r, dx + r]
                        if g <= 0:
                            continue
                        xx = min(max(x + dx, 0), w - 1)
                        p0, p1, p2 = img[yy, xx, 0], img[yy, xx, 1], img[yy, xx, 2]
                        s += g
                        a0 += g * p0; a1 += g * p1; a2 += g * p2
                        b0 += g * p0 * p0; b1 += g * p1 * p1; b2 += g * p2 * p2
                a0 /= s; a1 /= s; a2 /= s
                v = max(0.0, b0 / s - a0 * a0) + max(0.0, b1 / s - a1 * a1) + max(0.0, b2 / s - a2 * a2)
                g = 1 / (1e-3 + (v * 300) ** (q / 2))
                tot += g
                c0 += g * a0; c1 += g * a1; c2 += g * a2
            out[y, x, 0] = c0 / tot; out[y, x, 1] = c1 / tot; out[y, x, 2] = c2 / tot
    return out


def finish(img, leaf, r=4, q=8, amount=.85):
    img = np.clip(img.astype(np.float32), 0, 1.25)
    m = cv2.GaussianBlur(leaf.astype(np.float32), (0, 0), .8)[..., None] * amount
    return render.grade(img * (1 - m) + brush(img, r, q) * m)
