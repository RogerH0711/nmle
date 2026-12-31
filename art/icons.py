"""網站圖示：分頁的 favicon、加到手機主畫面的圖示（web manifest）、iPhone 的 apple-touch-icon。

原圖是 art/logo*.webp、logo-hearts.png（由 art/logo.mjs 產生）：大的用五位學姊的標誌，分頁太小、臉會糊掉，用同樣排列的五顆愛心。
輸出到 data/icons/，網站的 index.html 和 web manifest（web/vite.config.ts）會用到。

用法：python art/icons.py（需要 Pillow）
"""
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "art"
OUT = ROOT / "data" / "icons"


def icon(name: str, size: int, radius: float = 0.0) -> Image.Image:
    """縮到 size；radius 是圓角占邊長的比例，0 是滿版"""
    img = Image.open(SRC / name).convert("RGB")
    small = img.resize((size, size), Image.LANCZOS)
    if not radius:
        return small
    mask = Image.new("L", img.size, 0)  # 用原圖的大小畫圓角再縮小，邊緣比較平滑
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, img.width - 1, img.height - 1), radius=int(img.width * radius), fill=255)
    small.putalpha(mask.resize((size, size), Image.LANCZOS))
    return small


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name, img in {
        "icon-192": icon("logo.webp", 192, 0.22),
        "icon-512": icon("logo.webp", 512, 0.22),
        # Android 會裁成圓形或其他形狀：底圖鋪滿，花縮在中間 80% 的安全區內
        "maskable-512": icon("logo-maskable.webp", 512),
        # iPhone 自己會加圓角，給滿版的
        "apple-touch-icon": icon("logo.webp", 180),
        "favicon-48": icon("logo-hearts.png", 48, 0.18),
        "favicon-32": icon("logo-hearts.png", 32, 0.18),
    }.items():
        path = OUT / f"{name}.png"
        img.save(path, optimize=True)
        print(path.name, f"{path.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
