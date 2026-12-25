"""漫畫版「怎麼玩」（web/src/GuideComic.tsx）的人物圖：從現有立繪合成，存到 data/comic/。

    .venv-gpu/Scripts/python.exe art/comic_art.py

- open.webp、open-wide.webp：第一格的五個人，手機版站得近、寬螢幕版站得開
- jingcheng、fei、ying、zhixun：第二到第五格說話的人。畫布和立繪一樣寬，只留格子裡看得到的上半身

人物外面的白邊畫在圖裡，不用 CSS 的 filter：那個每次打開都要逐像素算，慢手機會卡將近一秒（12/25 量過）。
立繪換了要重跑。之後想替某一格畫專屬的姿勢，換掉那一張就好。
"""
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
CHARACTERS = ROOT / "data" / "characters"
OUT = ROOT / "data" / "comic"
CANVAS = 832  # 立繪的寬度
BUST = {  # data/characters.json 的胸像左上角
    "jingcheng": (277, 30), "yiqing": (320, 25), "ying": (307, 56), "zhixun": (314, 75), "fei": (324, 33),
}


def portrait(who: str, expression: str, width: float) -> Image.Image:
    im = Image.open(CHARACTERS / who / f"{expression}.webp").convert("RGBA")
    w = round(width)
    return im.resize((w, round(im.height * w / im.width)), Image.LANCZOS)


def outlined(im: Image.Image, radius: float) -> Image.Image:
    """人物外面加一圈白邊（剪紙的樣子）。四周先留空間，免得白邊被畫布切掉，回傳時尺寸不變"""
    pad = int(np.ceil(radius)) + 2
    alpha = np.pad(np.asarray(im)[..., 3], pad)
    k = 2 * int(round(radius)) + 1
    grown = cv2.dilate(alpha, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    grown = cv2.GaussianBlur(grown, (0, 0), max(0.6, radius / 5))[pad:-pad, pad:-pad]
    base = np.full((im.height, im.width, 4), 255, np.uint8)
    base[..., 3] = grown
    return Image.alpha_composite(Image.fromarray(base), im)


def group(name: str, size: tuple[int, int], scale: float, people: list[tuple[str, str, int, int, int]]) -> None:
    """people：由後到前的（誰、表情、立繪寬、胸像左、胸像上），單位是畫面上的 px；scale：一個畫面 px 存幾個像素"""
    canvas = Image.new("RGBA", (round(size[0] * scale), round(size[1] * scale)))
    for who, expression, s, x, y in people:
        bx, by = (v / CANVAS * s for v in BUST[who])
        layer = Image.new("RGBA", canvas.size)
        layer.paste(portrait(who, expression, s * scale), (round((x - bx) * scale), round((y - by) * scale)))
        canvas = Image.alpha_composite(canvas, outlined(layer, 1.6 * scale))
    save(canvas, name)


def single(who: str, expression: str, height: int, radius: float) -> None:
    """說話的人：height 是留到立繪的第幾個像素（下面在格子外面，看不到）"""
    im = Image.open(CHARACTERS / who / f"{expression}.webp").convert("RGBA").crop((0, 0, CANVAS, height))
    save(outlined(im, radius), who)


def save(im: Image.Image, name: str) -> None:
    path = OUT / f"{name}.webp"
    im.save(path, quality=86, method=6)
    print(f"{path.name:16} {im.width}×{im.height}  {path.stat().st_size / 1024:.0f} KB")


def main() -> None:
    OUT.mkdir(exist_ok=True)
    # 手機：格子寬 354，人從 -63 站到 417，超出格子的部分由網頁裁掉；螢幕寬一點就會多露出來
    m = 63
    group("open", (354 + 2 * m, 256), 2.5, [
        ("ying", "happy", 300, m, 12),
        ("fei", "normal", 300, m + 273, 12),
        ("jingcheng", "normal", 300, m + 67, 12),
        ("zhixun", "happy", 300, m + 205, 12),
        ("yiqing", "happy", 340, m + 127, 4),
    ])
    # 寬螢幕：格子寬 720，左右各多留 30
    w = 30
    group("open-wide", (720 + 2 * w, 272), 2, [
        ("ying", "happy", 370, w + 36, 28),
        ("fei", "normal", 370, w + 583, 28),
        ("jingcheng", "normal", 370, w + 173, 28),
        ("zhixun", "happy", 370, w + 446, 28),
        ("yiqing", "happy", 440, w + 274, 4),
    ])
    single("jingcheng", "normal", 420, 2.6)
    single("fei", "normal", 420, 2.4)
    single("ying", "happy", 800, 2.4)
    single("zhixun", "happy", 800, 2.4)


if __name__ == "__main__":
    main()
