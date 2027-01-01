"""把 out/ 裡算好的兩張圖換進網站：加筆觸、調色、縮小、壓成 webp，再更新 data/map.json 的尺寸、標記座標和漫畫說明的座標。

    python publish.py                    # 換進這個 repo
    python publish.py --root <資料夾>     # 先換進另一份網站試看

標記對準哪裡寫在 plan.py 的 SPOTS（公尺），圖上的百分比由相機算出來，不用自己量。
"""
import argparse
import json
import re
from pathlib import Path

import numpy as np
from PIL import Image

import finish
import plan
import render

HERE = Path(__file__).resolve().parent
ap = argparse.ArgumentParser()
ap.add_argument('--root', type=Path, default=HERE.parents[1])
ap.add_argument('--wide', type=int, default=1824, help='電腦版寬幾像素')
ap.add_argument('--tall', type=int, default=1248, help='手機版寬幾像素')
ap.add_argument('--quality', type=int, default=78)
a = ap.parse_args()

f = a.root / 'data/map.json'
conf = json.loads(f.read_text('utf-8'))
for layout, px in (('wide', a.wide), ('tall', a.tall)):
    out = finish.finish(np.load(HERE / f'out/{layout}.npy'), np.load(HERE / f'out/{layout}_leaf.npy'))
    im = Image.fromarray((out * 255 + .5).astype(np.uint8))
    im = im.resize((px, round(im.height * px / im.width)), Image.LANCZOS)
    w = a.root / f"data/backgrounds/{conf[layout]['image']}.webp"
    im.save(w, 'WEBP', quality=a.quality, method=6)
    cam = render.Camera(layout, 1000)
    spots = {k: [round(float(v)) for v in cam.project(plan.SPOTS[k])] for k in conf[layout]['spots']}
    conf[layout].update(width=im.width, height=im.height, spots=spots)
    print(w.name, im.size, f'{w.stat().st_size / 1024:.0f} KB', spots)
text = json.dumps(conf, ensure_ascii=False, indent=2)
f.write_text(re.sub(r'\[\s+(\d+),\s+(\d+)\s+\]', r'[\1, \2]', text) + '\n', 'utf-8', newline='\n')  # 座標一行一個

c = a.root / 'web/src/comicText.ts'
pins = conf['tall']['spots']


def pin(m):
    """漫畫說明的一行座標：地圖上有的地點換成新的，其他照舊"""
    return f'  {m[1]}: [{pins[m[1]][0]}, {pins[m[1]][1]}],' if m[1] in pins else m[0]


c.write_text(re.sub(r'(?m)^  (\w+): \[\d+, \d+\],', pin, c.read_text('utf-8')), 'utf-8', newline='\n')
