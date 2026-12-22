"""封面重畫成 Animagine 的畫風（11/15 Roger：還是覺得 10/22 的 art/bakeoff/cover/cover.png 風格好看）。

10/22 那張（方向 1）是 Animagine 一次畫五個人再整張 img2img，光線、線條、眼睛的細節都一致；但站位、道具、人設不對。
現在的封面（方向 2，art/cover_qwen.py）站位、道具、姿勢都對，但人是 Qwen-Image-Edit 分開重畫再合成的，線條粗、上色平。
Roger 決定：維持現在的構圖，只把畫風換成 Animagine；人站近一點（膝上、肩膀稍微重疊）。

    .venv-gpu\\Scripts\\python.exe art\\cover_restyle.py closer --scale 1.3 --squeeze 0.86 --lift -60 --shift ying=-110,0 zhixun=70,0 fei=40,0 --tag adj   # 步驟 1：把人放大、靠攏，重新合成（不用 GPU）

    （ComfyUI 開著：C:\\Users\\USER\\ComfyUI\\.venv\\Scripts\\python.exe C:\\Users\\USER\\ComfyUI\\main.py --port 8188 --disable-smart-memory）
    .venv-gpu\\Scripts\\python.exe art\\cover_restyle.py book --seeds 1-4   # 步驟 0：靜澄的書從腰間移到胸前（Qwen 局部重畫）
    .venv-gpu\\Scripts\\python.exe art\\cover_restyle.py book-apply 2        #         挑好的 seed 存成新的圖層

輸出在 art/bakeoff/cover/restyle/（不進 repo）。分層和光線合成沿用 cover_qwen.py 的 layout2 和 cmd_unify（"c" 那組，現在封面用的）。
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ART = Path(__file__).resolve().parent
sys.path.insert(0, str(ART))
import cover_qwen  # noqa: E402

SRC = cover_qwen.OUT / "layout2"
OUT = ART / "bakeoff" / "cover" / "restyle"


# ---- 步驟 0：靜澄的書移到胸前 ----
# 11/15 Roger：人站近之後書在腰間會被裁掉／擋住，「把書上面一點可能會比較好」。書拿在她的左手（畫面右邊），
# 只移書會和手臂接不起來，所以把左肩到腰這一塊連手臂一起重畫，改成把書抱在胸前。座標是 layout2 圖層（1463×2195）的像素
BOOK_CROP = (460, 360, 1200, 1400)  # 送進 Qwen 的範圍：上半身，臉在範圍上面不會動到
BOOK_MASK = (190, 110, 690, 940)  # 重畫的範圍（相對 BOOK_CROP）：她的左臂、腰間的書、胸前
BOOK_PROMPT = ("She is now hugging the plain dark red hardcover book against her chest with her left arm, the book held flat "
               "in front of her chest. Her left hand holds the book. Remove the book from her hip. Keep her right hand "
               "waving, the white lab coat, the blue turtleneck, her long black hair and the same anime art style. "
               "Plain white background.")
BOOK_DIR = OUT / "book"


def book_source():
    layer = Image.open(SRC / "layers" / "jingcheng.png").convert("RGBA")
    white = Image.new("RGBA", layer.size, (255, 255, 255, 255))
    white.alpha_composite(layer)
    return layer, white.convert("RGB")


def cmd_book(args):
    from PIL import ImageDraw, ImageFilter
    BOOK_DIR.mkdir(parents=True, exist_ok=True)
    _, white = book_source()
    crop = white.crop(BOOK_CROP)
    mask = Image.new("L", crop.size, 0)
    ImageDraw.Draw(mask).rectangle(BOOK_MASK, fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(cover_qwen.PROPS_FEATHER))
    crop.save(BOOK_DIR / "source.png")
    mask.save(BOOK_DIR / "mask.png")
    cover_qwen.upload(crop, "nmle_book_src.png")
    cover_qwen.upload(mask.convert("RGB"), "nmle_book_mask.png")
    for seed in cover_qwen.parse_seeds(args.seeds):
        path = BOOK_DIR / f"{seed}.png"
        if path.exists():
            continue
        g = cover_qwen.graph("nmle_book_src.png", seed, BOOK_PROMPT, cover_qwen.NEGATIVE, mask="nmle_book_mask.png")
        cover_qwen.download(cover_qwen.run(g), path)
        print(f"book seed {seed}：{path}", flush=True)


def patch_layer(layer, box, mask, new):
    """把一塊重畫結果（在白底上畫的）貼回透明圖層：mask（0–1，和 box 同尺寸）以內換成 new，透明度用「比白底暗多少」算
    （同 cover_qwen 的顏色轉透明），mask 以外用原本的"""
    import numpy as np
    from scipy import ndimage
    white = Image.new("RGBA", layer.size, (255, 255, 255, 255))
    white.alpha_composite(layer)
    mask = mask[..., None]
    src = np.asarray(white.convert("RGB").crop(box)).astype(np.float32) / 255
    rgb = src * (1 - mask) + new * mask
    a_old = np.asarray(layer.crop(box))[..., 3].astype(np.float32) / 255
    a_new = np.clip((1 - rgb.min(axis=2)) / 0.08, 0, 1)  # 比白底暗 8% 以上就是不透明
    alpha = a_old * (1 - mask[..., 0]) + a_new * mask[..., 0]
    # 11/19 Roger 看封面：靜澄胸口的白袍半透明，看得到後面的背景。白袍和白底只差一點點，上面那行把胸口、手臂到口袋
    # 整片判成半透明。輪廓裡面（填滿洞之後往內縮 3 px）一律不透明，只有最外圈用算出來的透明度
    full = np.asarray(layer)[..., 3].astype(np.float32) / 255
    x0, y0, x1, y1 = box
    full[y0:y1, x0:x1] = alpha
    solid = ndimage.binary_fill_holes(full > 0.5)
    inside = ndimage.binary_erosion(solid, iterations=3)
    inside = ndimage.gaussian_filter(inside.astype(np.float32), 1.5)[y0:y1, x0:x1]
    raised = np.maximum(alpha, inside)
    # Qwen 輸出的白底不是純白，輪廓外會留下一塊淡淡的長方形霧影：離輪廓 6 px 以外、重畫範圍裡的清成透明
    near = ndimage.binary_dilation(solid, iterations=6)[y0:y1, x0:x1]
    raised = np.where(near, raised, a_old * (1 - mask[..., 0]))
    # 預乘回去：半透明的地方原本混了白底，顏色要還原；被補成不透明的地方，在白底上看到的顏色就是白袍本身的顏色
    a = np.maximum(alpha, 1e-3)[..., None]
    color = np.clip((rgb - (1 - a)) / a, 0, 1)
    k = np.clip((raised - alpha) / np.maximum(raised, 1e-3), 0, 1)[..., None]
    color = color * (1 - k) + rgb * k
    patch = Image.fromarray(np.dstack([color, raised[..., None]]).__mul__(255).round().astype(np.uint8), "RGBA")
    result = layer.copy()
    result.paste(patch, box[:2])
    return result


def cmd_book_apply(args):
    """挑好的 seed 貼回圖層"""
    import numpy as np
    layer, _ = book_source()
    out = Image.open(BOOK_DIR / f"{args.seed}.png").convert("RGB").resize(
        (BOOK_CROP[2] - BOOK_CROP[0], BOOK_CROP[3] - BOOK_CROP[1]), Image.LANCZOS)
    mask = np.asarray(Image.open(BOOK_DIR / "mask.png")).astype(np.float32) / 255
    result = patch_layer(layer, BOOK_CROP, mask, np.asarray(out).astype(np.float32) / 255)
    path = BOOK_DIR / f"jingcheng_book{args.seed}.png"
    result.save(path)
    print(f"新的圖層：{path}（closer 加 --layer jingcheng={path.relative_to(ART.parent)}）", flush=True)


# ---- 步驟 0b：補完抱書的左手 ----
# 11/19 Roger：「左手部分被裁切掉了」。seed 4 把手畫到 BOOK_MASK 的左邊界外，邊界外是原本的白袍，
# 手指的關節和書背左緣被一條直線切掉、羽化成一片糊。把範圍往左擴大，只重畫手和書背這一塊，其他照 seed 4
HAND_CROP = (520, 610, 920, 1060)  # layout2 圖層的座標（BOOK_CROP 左上角往右 60、往下 250）
HAND_MASK = (60, 30, 270, 340)  # 重畫的範圍（相對 HAND_CROP）：被切掉的手、書背左緣和旁邊一條白袍
HAND_PROMPT = ("Her left hand grips the spine of the dark red hardcover book she hugs against her chest. Draw the complete "
               "hand with all four fingers and knuckles wrapped around the book's spine, and the full straight left edge "
               "of the book, in front of her white lab coat. Keep the book, the sleeve, the lab coat and the same anime "
               "art style exactly as they are.")


def hand_source(book_seed):
    layer = Image.open(BOOK_DIR / f"jingcheng_book{book_seed}.png").convert("RGBA")
    white = Image.new("RGBA", layer.size, (255, 255, 255, 255))
    white.alpha_composite(layer)
    return layer, white.convert("RGB")


def cmd_hand(args):
    from PIL import ImageDraw, ImageFilter
    cover_qwen.LIGHTNING = args.lightning  # 只補一小塊，用 Lightning 8 步（一張約 2 分鐘；40 步要 13 分鐘）
    _, white = hand_source(args.book)
    crop = white.crop(HAND_CROP)
    mask = Image.new("L", crop.size, 0)
    ImageDraw.Draw(mask).rectangle(HAND_MASK, fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(cover_qwen.PROPS_FEATHER))
    crop.save(BOOK_DIR / "hand_source.png")
    mask.save(BOOK_DIR / "hand_mask.png")
    cover_qwen.upload(crop, "nmle_hand_src.png")
    cover_qwen.upload(mask.convert("RGB"), "nmle_hand_mask.png")
    for seed in cover_qwen.parse_seeds(args.seeds):
        path = BOOK_DIR / f"hand_{seed}.png"
        if path.exists():
            continue
        g = cover_qwen.graph("nmle_hand_src.png", seed, HAND_PROMPT, cover_qwen.NEGATIVE, mask="nmle_hand_mask.png")
        cover_qwen.download(cover_qwen.run(g), path)
        print(f"hand seed {seed}：{path}", flush=True)


def cmd_hand_apply(args):
    import numpy as np
    layer, _ = hand_source(args.book)
    out = Image.open(BOOK_DIR / f"hand_{args.seed}.png").convert("RGB").resize(
        (HAND_CROP[2] - HAND_CROP[0], HAND_CROP[3] - HAND_CROP[1]), Image.LANCZOS)
    mask = np.asarray(Image.open(BOOK_DIR / "hand_mask.png")).astype(np.float32) / 255
    result = patch_layer(layer, HAND_CROP, mask, np.asarray(out).astype(np.float32) / 255)
    path = BOOK_DIR / f"jingcheng_book{args.book}_hand{args.seed}.png"
    result.save(path)
    print(f"新的圖層：{path}（closer 加 --layer jingcheng={path.relative_to(ART.parent)}）", flush=True)


def cmd_closer(args):
    """每個人以畫面頂端為基準放大 scale 倍（頭往下一點、腿出畫面），水平方向再往中間收 squeeze，肩膀才會重疊"""
    layout = json.loads((SRC / "layout.json").read_text(encoding="utf-8"))
    W, H = Image.open(SRC / "layers" / "bg.png").size
    cx = W / 2
    # 個別微調（畫布 px，畫布是 2688 寬，最後縮成 1920）：例如 ying=-90,0
    layers = {k: ART.parent / v for k, v in (a.split("=") for a in args.layer)}  # 換掉某個人的圖層（例如書移到胸前的靜澄）
    shifts = {k: tuple(int(v) for v in xy.split(",")) for k, xy in (a.split("=") for a in args.shift)}
    for scale in args.scale:
        tag = f"closer_s{scale}" + (f"_{args.tag}" if args.tag else "")
        folder = cover_qwen.OUT / tag
        (folder / "layers").mkdir(parents=True, exist_ok=True)
        shutil.copy(SRC / "layers" / "bg.png", folder / "layers" / "bg.png")
        figures = {}
        for char, info in layout["figures"].items():
            layer = Image.open(layers.get(char, SRC / "layers" / f"{char}.png"))
            w, h = layer.size
            nw, nh = round(w * scale), round(h * scale)
            layer.resize((nw, nh), Image.LANCZOS).save(folder / "layers" / f"{char}.png")
            x0, y0 = info["pos"]
            # 圖層中心的新位置：離畫面中心的距離乘上 squeeze（放大後整排會變寬，收回來才會重疊）
            center = x0 + w / 2
            ncenter = cx + (center - cx) * args.squeeze
            dx, dy = shifts.get(char, (0, 0))
            figures[char] = {**info, "pos": [round(ncenter - nw / 2 + dx), round(y0 * scale + args.lift + dy)], "size": [nw, nh]}
        (folder / "layout.json").write_text(json.dumps({**layout, "figures": figures}, ensure_ascii=False, indent=1),
                                            encoding="utf-8")
        cover_qwen.cmd_unify(argparse.Namespace(layout=folder.name, variants="c"))
        OUT.mkdir(parents=True, exist_ok=True)
        Image.open(folder / "unify" / "c.png").convert("RGB").resize((1920, 1080), Image.LANCZOS).save(
            OUT / f"{tag}.png")
        print(f"closer {scale}：{OUT / f'{tag}.png'}", flush=True)


# ---- 步驟 2：Animagine + tile ControlNet 重畫畫風 ----
#   .venv-gpu/Scripts/python.exe art/cover_restyle.py restyle closer_s1.3_adj --strength 0.45 0.55 0.65
# 10/23 試過整張 img2img 統一畫風：強度夠讓畫風變的時候，修好的臉、手、道具也一起被改掉（見 cover_qwen.py 的「統一光線不重畫」）。
# 這次加 tile ControlNet（xinsir/controlnet-tile-sdxl-1.0，Apache-2.0）把原圖的輪廓和配色鎖住，強度可以拉高、只換畫法。
# 提示詞照 10/22 那張（cover.py 的 GROUP_PROMPT）加上亮、柔和的光線
RESTYLE_SIZE = (1536, 864)
RESTYLE_PROMPT = ("5girls, multiple girls, group picture, labcoat, looking at viewer, smile, cowboy shot, outdoors, "
                  "university campus, cherry blossoms, falling petals, blue sky, soft lighting, bright, pastel colors, "
                  "detailed eyes, shiny hair")
# 11/19 Roger：「光線和色彩還是比較平」。soft lighting、pastel colors 把它往柔、淡的方向推（彩度也是這樣被吃掉的），
# --lit 換成逆光、輪廓光、鮮豔的顏色
RESTYLE_LIT = ("soft lighting, bright, pastel colors", "backlighting, sunlight, rim lighting, bright, vivid colors")
CONTROLNET = "xinsir/controlnet-tile-sdxl-1.0"


def load_restyle_pipe():
    import torch
    from diffusers import ControlNetModel, StableDiffusionXLControlNetImg2ImgPipeline
    import outfits
    base = outfits.load_pipe()
    controlnet = ControlNetModel.from_pretrained(CONTROLNET, torch_dtype=torch.float16)
    pipe = StableDiffusionXLControlNetImg2ImgPipeline(**base.components, controlnet=controlnet)
    pipe.enable_model_cpu_offload()
    pipe.vae.enable_tiling()
    return pipe


def cmd_restyle(args):
    import time
    import torch
    import outfits
    size = tuple(int(v) for v in args.size.split("x")) if args.size else RESTYLE_SIZE
    source = Image.open(cover_qwen.OUT / args.layout / "unify" / f"{args.variant}.png").convert("RGB").resize(size, Image.LANCZOS)
    folder = OUT / "restyle" / (args.layout + ("" if args.variant == "c" else f"_v{args.variant}") + ("_lit" if args.lit else ""))
    folder.mkdir(parents=True, exist_ok=True)
    pipe = load_restyle_pipe()
    prompt = RESTYLE_PROMPT.replace("cowboy shot", args.shot) + outfits.SUFFIX  # 手機版是全身：--shot "full body"
    if args.lit:
        prompt = prompt.replace(*RESTYLE_LIT)
    negative = outfits.NEGATIVE.replace("scenery, ", "")
    for strength in args.strength:
        for cn in args.control:
            for seed in cover_qwen.parse_seeds(args.seeds):
                path = folder / f"s{strength}_c{cn}_{seed}.png"
                if path.exists():
                    continue
                t = time.time()
                image = pipe(prompt=prompt, negative_prompt=negative, image=source, control_image=source,
                             strength=strength, controlnet_conditioning_scale=cn, guidance_scale=outfits.CFG,
                             num_inference_steps=outfits.STEPS, generator=torch.Generator("cpu").manual_seed(seed)).images[0]
                image.save(path)
                outfits.log(folder, {"kind": "restyle", "layout": args.layout, "strength": strength, "control": cn,
                                     "seed": seed, "prompt": prompt, "negative": negative, "size": size})
                print(f"restyle {path.name}：{time.time() - t:.0f} 秒", flush=True)


# ---- 步驟 2b：顏色換回原圖 ----
# 11/19 正式重畫（closer_s1.3_b4b、0.55／0.8）：提示詞的 pastel colors 把彩度吃掉，葉縈的綠毛衣、緞帶、試管和芷薰的
# 淡紫毛衣變灰，綠／紫眼睛變藍。Lab 色彩空間裡亮度（線條、光影）用重畫的，顏色（a、b）用原圖的，人設配色就回來了
def cmd_recolor(args):
    import numpy as np
    from PIL import ImageFilter
    from skimage import color
    src = Path(args.image)
    layout, _, variant = src.parent.name.removesuffix("_lit").partition("_v")  # restyle 的資料夾：<layout>[_v<光線那組>][_lit]
    out = Image.open(src).convert("RGB")
    ref = Image.open(cover_qwen.OUT / layout / "unify" / f"{variant or 'c'}.png").convert("RGB").resize(out.size, Image.LANCZOS)
    ref = ref.filter(ImageFilter.GaussianBlur(args.blur))
    lab = color.rgb2lab(np.asarray(out) / 255)
    ref_lab = color.rgb2lab(np.asarray(ref) / 255)
    lab[..., 1:] = lab[..., 1:] * (1 - args.weight) + ref_lab[..., 1:] * args.weight
    rgb = (color.lab2rgb(lab) * 255).round().clip(0, 255).astype(np.uint8)
    path = src.with_name(f"{src.stem}_rc{args.weight}.png")
    Image.fromarray(rgb).save(path)
    print(f"換回顏色：{path}", flush=True)


# ---- 步驟 3：放大 2 倍，分塊輕微重畫（細節、線條） ----
# 1536×864 直接放大線條會糊。整張 3072×1728 一次重畫 8 GB 放不下，切 1024 的塊（重疊 256、羽化接起來），
# 每塊用同一個 tile ControlNet 鎖住內容，強度低（0.3）只補細節；提示詞不寫人數（一塊裡只有局部）
UPSCALE_PROMPT = ("multiple girls, labcoat, cherry blossoms, soft lighting, bright, pastel colors, detailed eyes, shiny hair, "
                  "detailed hair, clean lineart")
TILE, OVERLAP = 1024, 256


def tile_starts(total):
    starts, x = [], 0
    while x + TILE < total:
        starts.append(x)
        x += TILE - OVERLAP
    return starts + [total - TILE]


def cmd_upscale(args):
    import numpy as np
    import torch
    import outfits
    src = Path(args.image)
    big = Image.open(src).convert("RGB")
    big = big.resize((big.width * 2, big.height * 2), Image.LANCZOS)
    pipe = load_restyle_pipe()
    negative = outfits.NEGATIVE.replace("scenery, ", "")
    acc = np.zeros((big.height, big.width, 3), np.float32)
    wsum = np.zeros((big.height, big.width, 1), np.float32)
    ramp = np.minimum(np.arange(TILE) + 1, OVERLAP) / OVERLAP
    ramp = np.minimum(ramp, ramp[::-1])
    weight = np.minimum.outer(ramp, ramp)[..., None].astype(np.float32)  # 塊的邊緣權重漸弱，接縫看不出來
    for y in tile_starts(big.height):
        for x in tile_starts(big.width):
            tile = big.crop((x, y, x + TILE, y + TILE))
            out = pipe(prompt=UPSCALE_PROMPT + outfits.SUFFIX, negative_prompt=negative, image=tile, control_image=tile,
                       strength=args.strength, controlnet_conditioning_scale=1.0, guidance_scale=outfits.CFG,
                       num_inference_steps=outfits.STEPS, generator=torch.Generator("cpu").manual_seed(args.seed)).images[0]
            acc[y:y + TILE, x:x + TILE] += np.asarray(out, np.float32) * weight
            wsum[y:y + TILE, x:x + TILE] += weight
            print(f"upscale 塊 ({x},{y})", flush=True)
    path = src.with_name(f"{src.stem}_x2.png")
    Image.fromarray((acc / wsum).round().clip(0, 255).astype(np.uint8)).save(path)
    print(f"放大：{path}", flush=True)


# ---- 步驟 4：逐臉修（各自的人設 tag，局部重畫） ----
# 臉的範圍用 --box 角色=x,y,w,h 給（放大後圖上的 px，看圖量）。每張臉切出來放大到約 1024 重畫，只換橢圓遮罩內
def cmd_faces(args):
    import torch
    import outfits
    src = Path(args.image)
    image = Image.open(src).convert("RGB")
    outfits.load_pipe(inpaint=True)
    folder = src.with_name(f"{src.stem}_faces")
    folder.mkdir(exist_ok=True)
    for spec in args.box:
        char, _, nums = spec.partition("=")
        x, y, w, h = (int(v) for v in nums.split(","))
        face_tags = outfits.LOOKS[char][1]
        o = {"face_box": (x, y, w, h), "face": face_tags, "keep_dark": [], "negative": outfits.LOOKS[char][2]}
        for seed in outfits.parse_seeds(args.seeds):
            result, prompt = outfits.inpaint_face(o, image, "smile", seed, args.strength, pad=args.pad)
            crop = result.crop((max(0, x - args.pad), max(0, y - args.pad), x + w + args.pad, y + h + args.pad))
            crop.save(folder / f"{char}_{seed}.png")
            print(f"臉 {char} seed {seed}", flush=True)
    # 選好的 seed 用 faces-apply 貼回


def cmd_faces_apply(args):
    import outfits
    src = Path(args.image)
    image = Image.open(src).convert("RGB")
    outfits.load_pipe(inpaint=True)
    for spec in args.pick:
        char, _, rest = spec.partition("=")
        box, _, seed = rest.rpartition(":")
        x, y, w, h = (int(v) for v in box.split(","))
        o = {"face_box": (x, y, w, h), "face": outfits.LOOKS[char][1], "keep_dark": [], "negative": outfits.LOOKS[char][2]}
        image, _ = outfits.inpaint_face(o, image, "smile", int(seed), args.strength, pad=args.pad)
        print(f"貼回 {char} seed {seed}", flush=True)
    path = src.with_name(f"{src.stem}_faces.png")
    image.save(path)
    print(f"逐臉修完：{path}", flush=True)


# ---- 步驟 4b：小細節局部重畫 ----
# 11/27 Roger 指出五處壞掉：靜澄眉心的灰白污痕、藍毛衣多一塊淺色、抱書的手黏成一團、芷薰口袋的藥錠變鬼影、芷薰交握的手。
# 原因是整張只用 1536×864 重畫，手和道具只有幾十 px 被糊掉，Real-ESRGAN 又把糊掉的形狀銳化。重畫前的 Qwen 排版這幾處都是對的，
# 所以從排版（unify/c.png，2688 寬）裁出那塊、放大到約 1024 再用同一套 Animagine + tile ControlNet 重畫，
# 顏色（Lab 的 a、b）用排版的、亮度的平均和對比對齊放大圖同一塊（光線和周圍一致），羽化貼回逐臉修完的放大圖
# 範圍是 1920×1080 上的座標
DETAIL = {
    "jc_face": ((350, 160, 570, 320), "1girl, solo, close-up, black hair, long hair, straight hair, side part, blue eyes, glasses, "
                "grey-framed eyewear, light smile, closed mouth, detailed eyes, eyebrows, labcoat"),
    "jc_sweater": ((320, 380, 500, 530), "1girl, close-up, upper body, white labcoat, open labcoat, lapels, blue sweater, "
                   "turtleneck, black hair, very long hair"),
    "jc_hand": ((320, 600, 470, 880), "1girl, close-up, holding book, dark red hardcover book, book spine, hand on book, "
                "detailed hand, fingers, white labcoat, sleeve, green hair strands"),
    "zx_pocket": ((1420, 500, 1670, 690), "1girl, close-up, white labcoat, breast pocket, blister pack, pills, tablets in pocket, "
                  "id card, lanyard, light purple sweater"),
    "zx_hands": ((1260, 720, 1500, 900), "2girls, close-up, own hands together, hands clasped, detailed hands, fingers, "
                 "white labcoat, purple skirt, light purple sweater"),
}
DETAIL_FEATHER = 0.12  # 羽化寬度（範圍短邊的比例）
# 局部重畫後仍保留原本放大圖的橢圓（1920 座標的中心 x、y 和半徑 rx、ry）：靜澄的眼睛照排版重畫會變回 Qwen 的畫法、
# 少了 Animagine 眼睛的反光，和其他四位不搭，所以只換眉毛、眉心、鏡框外圍，眼睛留著
# 書背的亂碼字（Qwen 補手 seed 3 就有）也留原本的：重畫後那裡只剩金色橫紋
DETAIL_KEEP = {"jc_face": [(381, 266, 34, 22), (480, 263, 34, 22)], "jc_hand": [(369, 688, 13, 30)]}


def detail_mask(size, feather):
    from PIL import ImageDraw, ImageFilter
    w, h = size
    f = round(min(w, h) * feather)
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).rectangle((f, f, w - 1 - f, h - 1 - f), fill=255)
    return mask.filter(ImageFilter.GaussianBlur(f / 2))


def cmd_detail(args):
    import numpy as np
    import torch
    from skimage import color
    import outfits
    source = Image.open(cover_qwen.OUT / args.layout / "unify" / "c.png").convert("RGB")
    base = Image.open(args.image).convert("RGB")
    sx, bx = source.width / 1920, base.width / 1920
    folder = Path(args.image).with_name(Path(args.image).stem + "_detail")
    folder.mkdir(exist_ok=True)
    pipe = load_restyle_pipe()
    negative = outfits.NEGATIVE.replace("scenery, ", "")
    for name in args.names or DETAIL:
        box, tags = DETAIL[name]
        crop = source.crop(tuple(round(v * sx) for v in box))
        k = 1024 / max(crop.size)
        size = (round(crop.width * k / 8) * 8, round(crop.height * k / 8) * 8)
        crop = crop.resize(size, Image.LANCZOS)
        ref = base.crop(tuple(round(v * bx) for v in box)).resize(size, Image.LANCZOS)
        src_lab, ref_lab = color.rgb2lab(np.asarray(crop) / 255), color.rgb2lab(np.asarray(ref) / 255)
        prompt = tags + ", " + RESTYLE_LIT[1] + outfits.SUFFIX
        for strength in args.strength:
            for seed in cover_qwen.parse_seeds(args.seeds):
                path = folder / f"{name}_s{strength}_{seed}.png"
                if path.exists():
                    continue
                out = pipe(prompt=prompt, negative_prompt=negative, image=crop, control_image=crop, strength=strength,
                           controlnet_conditioning_scale=args.control, guidance_scale=outfits.CFG,
                           num_inference_steps=outfits.STEPS, generator=torch.Generator("cpu").manual_seed(seed)).images[0]
                lab = color.rgb2lab(np.asarray(out.convert("RGB")) / 255)
                L = lab[..., 0]
                lab[..., 0] = (L - L.mean()) / (L.std() + 1e-6) * ref_lab[..., 0].std() + ref_lab[..., 0].mean()
                lab[..., 1:] = src_lab[..., 1:]
                Image.fromarray((color.lab2rgb(lab) * 255).round().clip(0, 255).astype(np.uint8)).save(path)
                print(f"細節 {path.name}", flush=True)


# 顏緋的白袍和芷薰的裙子之間露出一條背景的草地（黃綠色），在 Logo 下面看起來像污漬：範圍內黃綠色的像素換成兩人之間的陰影色
GAP_BOX = (1300, 840, 1390, 1020)  # 1920 座標
GAP_SHADE = (62, 56, 84)


def figure_mask(layout, size):
    """排版圖層的透明度照 layout.json 的位置疊起來：人物是白、背景是黑（Real-ESRGAN 的混合和 shade_gap 共用）"""
    from PIL import ImageChops
    folder = cover_qwen.OUT / layout
    info = json.loads((folder / "layout.json").read_text(encoding="utf-8"))
    canvas_size = Image.open(folder / "layers" / "bg.png").size
    mask = Image.new("L", canvas_size, 0)
    for char, fig in info["figures"].items():
        layer = Image.new("L", canvas_size, 0)
        layer.paste(Image.open(folder / "layers" / f"{char}.png").getchannel("A"), tuple(fig["pos"]))
        mask = ImageChops.lighter(mask, layer)
    return mask.resize(size, Image.LANCZOS)


def shade_gap(image, layout="closer_s1.3_fix_z140_h3"):
    from PIL import ImageFilter
    bx = image.width / 1920
    box = tuple(round(v * bx) for v in GAP_BOX)
    import numpy as np
    from PIL import ImageChops
    background = figure_mask(layout, image.size).point(lambda v: 255 - v).crop(box)
    crop = image.crop(box)
    # 重畫後的輪廓和排版圖層差幾個 px，背景附近（外擴約 10 px）的黃綠色像素也算進來
    hsv = np.asarray(crop.convert("HSV")).astype(np.float32)
    hue = hsv[..., 0] * 360 / 255
    yellow = Image.fromarray(((hue > 35) & (hue < 110) & (hsv[..., 1] > 50)).astype(np.uint8) * 255)
    near = background.point(lambda v: 255 if v > 128 else 0).filter(ImageFilter.MaxFilter(2 * round(5 * bx) + 1))
    background = ImageChops.lighter(background, ImageChops.multiply(yellow, near))
    background = background.filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.GaussianBlur(1.5 * bx))
    crop.paste(Image.new("RGB", crop.size, GAP_SHADE), (0, 0), background)
    image.paste(crop, box[:2])
    return image


def cmd_detail_apply(args):
    src = Path(args.image)
    image = Image.open(src).convert("RGB")
    bx = image.width / 1920
    folder = src.with_name(src.stem + "_detail")
    for pick in args.pick:  # 名稱=s強度_seed，例如 jc_hand=s0.4_1
        name, _, variant = pick.partition("=")
        box = tuple(round(v * bx) for v in DETAIL[name][0])
        size = (box[2] - box[0], box[3] - box[1])
        patch = Image.open(folder / f"{name}_{variant}.png").convert("RGB").resize(size, Image.LANCZOS)
        mask = detail_mask(size, DETAIL_FEATHER)
        if name in DETAIL_KEEP:
            from PIL import ImageChops, ImageDraw, ImageFilter
            keep = Image.new("L", size, 0)
            for cx, cy, rx, ry in DETAIL_KEEP[name]:
                x, y = (cx - DETAIL[name][0][0]) * bx, (cy - DETAIL[name][0][1]) * bx
                ImageDraw.Draw(keep).ellipse((x - rx * bx, y - ry * bx, x + rx * bx, y + ry * bx), fill=255)
            mask = ImageChops.subtract(mask, keep.filter(ImageFilter.GaussianBlur(4 * bx)))
        image.paste(patch, box[:2], mask)
        print(f"貼回 {name} {variant}", flush=True)
    image = shade_gap(image)
    path = src.with_name(f"{src.stem}_detail.png")
    image.save(path)
    print(f"細節修完：{path}", flush=True)


# ---- 實驗 A：單人放大重畫，加細節 ----
# 11/27 同學看了最新的封面：「人物細節太少，服裝皺褶、臉、頭髮」，拿一張單人桌布當標準。原因（見 docs/design.md）：
# 五個人擠在 1920 寬、臉只有約 160 px；人物是 Qwen 畫的平塗，重畫時 tile ControlNet 0.8 把明暗鎖住，Animagine 加不進皺褶。
# 這裡試不換模型能細到哪：一次只裁一個人、放大到 1536 高，ControlNet 降到 0.35～0.5、強度 0.45～0.55，提示詞加髮絲、皺褶
FIGURE = {
    "jingcheng": ((100, 80, 560, 1080), "black hair, very long hair, straight hair, blue eyes, glasses, grey-framed eyewear, "
                  "white labcoat, blue turtleneck sweater, holding book, waving, light smile"),
    "yiqing": ((690, 170, 1180, 1080), "orange hair, short hair, bob cut, hairclip, amber eyes, white labcoat, "
               "orange track jacket, stethoscope around neck, hands in pockets, smile"),
}
# 11/27 第一輪 A 的提示詞有 112 個 token，超過 CLIP 的 75，後面約 37 個（逆光、櫻花和品質 tag）被丟掉了；縮短並加檢查
FIGURE_DETAIL = "detailed hair, fabric folds, clothes wrinkles, rim lighting"


_tokenizer = None


def figure_prompt(tags, suffix):
    global _tokenizer
    from transformers import CLIPTokenizer
    _tokenizer = _tokenizer or CLIPTokenizer.from_pretrained("openai/clip-vit-large-patch14")
    prompt = "1girl, solo focus, cowboy shot, " + tags + ", " + FIGURE_DETAIL + suffix
    count = len(_tokenizer(prompt).input_ids) - 2
    if count > 75:
        raise ValueError(f"提示詞 {count} 個 token，超過 75：{prompt}")
    return prompt


def cmd_figure(args):
    import time
    import torch
    import outfits
    src = Path(args.image)
    image = Image.open(src).convert("RGB")
    bx = image.width / 1920
    folder = src.with_name(src.stem + "_figure")
    folder.mkdir(exist_ok=True)
    pipe = load_restyle_pipe()
    negative = outfits.NEGATIVE.replace("scenery, ", "") + ", flat color, simple shading"
    for char in args.chars:
        box, tags = FIGURE[char]
        crop = image.crop(tuple(round(v * bx) for v in box))
        k = args.height / crop.height
        crop = crop.resize((round(crop.width * k / 8) * 8, args.height), Image.LANCZOS)
        crop.save(folder / f"{char}_input.png")
        prompt = figure_prompt(tags, outfits.SUFFIX)
        for strength in args.strength:
            for cn in args.control:
                path = folder / f"{char}_s{strength}_c{cn}_{args.seed}.png"
                if path.exists():
                    continue
                t = time.time()
                out = pipe(prompt=prompt, negative_prompt=negative, image=crop, control_image=crop, strength=strength,
                           controlnet_conditioning_scale=cn, guidance_scale=outfits.CFG, num_inference_steps=outfits.STEPS,
                           generator=torch.Generator("cpu").manual_seed(args.seed)).images[0]
                out.save(path)
                outfits.log(folder, {"kind": "figure", "char": char, "strength": strength, "control": cn, "seed": args.seed,
                                     "prompt": prompt, "negative": negative, "size": list(crop.size)})
                print(f"{path.name}：{time.time() - t:.0f} 秒", flush=True)


# ---- 實驗 B：換模型比較 ----
# A 的結果：強度 0.45–0.55 時 Animagine 保留輸入的平塗，髮絲、皺褶加不上去。這裡同樣的提示詞換 Illustrious 系的模型比：
#   t2i：以晴單人直接畫（不參考原圖），看各模型預設畫風的細節上限
#   i2i：和 A 同一張以晴裁圖、同一套 tile ControlNet，看保留構圖時能加多少細節
# 品質 tag 用各模型頁面建議的。授權：NoobAI 是 FAIPL-1.0-SD 加禁止商用（含生成的作品）、要公開提示詞和流程；
# WAI 的 HF 檔是第三方轉傳，標的 CDLA 和基底模型的 FAIPL 對不上，採用前要到原作者的 Civitai 頁面確認
TEST_MODELS = {
    "animagine": (("cagliostrolab/animagine-xl-4.0", "animagine-xl-4.0-opt.safetensors"), None, None),
    "noobai": (("Laxhar/noobai-XL-1.1", "NoobAI-XL-v1.1.safetensors"),
               ", masterpiece, best quality, newest, absurdres, highres, safe",
               "nsfw, worst quality, old, early, low quality, lowres, signature, username, logo, bad hands, mutated hands, "
               "bad anatomy, text, blurry, child, loli, aged down"),
    "wai": (("LyliaEngine/waiIllustriousSDXL_v170", "waiIllustriousSDXL_v170.safetensors"),
            ", masterpiece, best quality, amazing quality, safe",
            "bad quality, worst quality, worst detail, sketch, censor, nsfw, nude, lowres, bad anatomy, bad hands, "
            "text, signature, watermark, blurry, child, loli, aged down"),
}
TEST_T2I = ("1girl, solo, cowboy shot, looking at viewer, " + FIGURE["yiqing"][1]
            + ", outdoors, cherry blossoms, detailed hair, fabric folds")


def cmd_model_test(args):
    import gc
    import time
    import torch
    from diffusers import (ControlNetModel, EulerAncestralDiscreteScheduler, StableDiffusionXLControlNetImg2ImgPipeline,
                           StableDiffusionXLPipeline)
    from huggingface_hub import hf_hub_download
    import outfits
    folder = OUT / "model_test"
    folder.mkdir(parents=True, exist_ok=True)
    crop = Image.open(Path(args.image).with_name(Path(args.image).stem + "_figure") / "yiqing_input.png").convert("RGB")
    for name in args.models:
        (repo, filename), suffix, negative = TEST_MODELS[name]
        suffix = suffix or outfits.SUFFIX
        negative = negative or outfits.NEGATIVE.replace("scenery, ", "")
        pipe = StableDiffusionXLPipeline.from_single_file(hf_hub_download(repo, filename), torch_dtype=torch.float16)
        pipe.scheduler = EulerAncestralDiscreteScheduler.from_config(pipe.scheduler.config)
        pipe.enable_model_cpu_offload()
        pipe.vae.enable_tiling()
        for seed in cover_qwen.parse_seeds(args.seeds):
            path = folder / f"{name}_t2i_{seed}.png"
            if not path.exists():
                t = time.time()
                pipe(prompt=TEST_T2I + suffix, negative_prompt=negative, width=832, height=1216, guidance_scale=outfits.CFG,
                     num_inference_steps=outfits.STEPS, generator=torch.Generator("cpu").manual_seed(seed)).images[0].save(path)
                print(f"{path.name}：{time.time() - t:.0f} 秒", flush=True)
        controlnet = ControlNetModel.from_pretrained(CONTROLNET, torch_dtype=torch.float16)
        i2i = StableDiffusionXLControlNetImg2ImgPipeline(**pipe.components, controlnet=controlnet)
        i2i.enable_model_cpu_offload()
        prompt = figure_prompt(FIGURE["yiqing"][1], suffix)
        for spec in args.i2i.get(name, []):
            strength, cn = spec
            path = folder / f"{name}_i2i_s{strength}_c{cn}.png"
            if path.exists():
                continue
            t = time.time()
            i2i(prompt=prompt, negative_prompt=negative + ", flat color, simple shading", image=crop, control_image=crop,
                strength=strength, controlnet_conditioning_scale=cn, guidance_scale=outfits.CFG,
                num_inference_steps=outfits.STEPS, generator=torch.Generator("cpu").manual_seed(1)).images[0].save(path)
            print(f"{path.name}：{time.time() - t:.0f} 秒", flush=True)
        del pipe, i2i, controlnet
        gc.collect()
        torch.cuda.empty_cache()


# ---- 方向 2：每個人直接畫，再排回封面 ----
# 11/28 同學看了以晴重畫（方向 1）後建議找畫師委託；Roger 決定繼續用 AI。B 的比較顯示 Animagine 不參考原圖直接畫時
# 光影、髮絲最豐富，所以改成每位學姊單獨照封面的姿勢和道具直接畫（背景用櫻花，光影才會出來），挑好再去背排版。
# 姿勢 tag 照封面：左邊兩位朝右、中間正面、右邊兩位朝左（docs/design.md「封面」）
DIRECT = {
    "yiqing": "white labcoat, orange track jacket, stethoscope around neck, hands in pockets, smile",
    "jingcheng": "white labcoat, blue turtleneck, waving, holding book",
    "ying": "white labcoat, green sweater, holding test tube, light smile",
    "fei": "white labcoat, red scrubs, crossed arms, pout, blush",
    "zhixun": "white labcoat, purple sweater, skirt, hands together",
    # 12/5 靜澄抱書的右手 24 張都畫不出拇指 → Roger：整個人重畫。揮手會被葉縈擋住，改成雙手抱書
    "jingcheng_hug": "white labcoat, blue turtleneck, book hug, smile",  # 75 token 上限：書的顏色不寫
}
# 葉縈的低雙馬尾、髮帶，芷薰的側馬尾、淚痣只在完整的外觀 tag（LOOKS[0]）裡，臉部用的精簡組沒有（11/28 第一批 seed 1–8 都畫成放下的長髮）
DIRECT_FULL_LOOK = {"ying", "zhixun"}
DIRECT_SCENE = "cherry blossoms, backlighting, detailed hair, fabric folds"


def cmd_direct(args):
    import time
    import torch
    import outfits
    pipe = outfits.load_pipe()
    folder = OUT / "direct"
    folder.mkdir(parents=True, exist_ok=True)
    for name in args.chars:  # DIRECT 的鍵：角色，或「角色_變體」（例如 jingcheng_hug）
        char = name.split("_")[0]
        prompt = ("1girl, solo, mature female, cowboy shot, looking at viewer, " + outfits.LOOKS[char][0 if char in DIRECT_FULL_LOOK else 1] + ", "
                  + DIRECT[name] + ", " + DIRECT_SCENE + outfits.SUFFIX)
        outfits.check_tokens(prompt, "prompt")
        negative = outfits.NEGATIVE.replace("scenery, ", "") + (", " + outfits.LOOKS[char][2] if outfits.LOOKS[char][2] else "")
        for seed in cover_qwen.parse_seeds(args.seeds):
            path = folder / f"{name}_{seed}.png"
            if path.exists():
                continue
            t = time.time()
            pipe(prompt=prompt, negative_prompt=negative, width=832, height=1216, guidance_scale=outfits.CFG,
                 num_inference_steps=outfits.STEPS, generator=torch.Generator("cpu").manual_seed(seed)).images[0].save(path)
            outfits.log(folder, {"kind": "direct", "char": name, "seed": seed, "prompt": prompt, "negative": negative})
            print(f"{path.name}：{time.time() - t:.0f} 秒", flush=True)


# 直接畫的圖局部重畫（832×1216 上的座標、提示詞、負向提示詞）。11/28 Roger 挑以晴 seed 7，指出聽診器壞掉
# （兩個聽診頭、右邊多垂一個環）、橘外套的下襬沒做好（垂到大腿、拉鍊和羅紋糊成一團）
DIRECT_FIX = {
    "yiqing_7": {
        "steth": ((270, 400, 530, 730), "1girl, close-up, white labcoat, orange track jacket, stethoscope around neck, "
                  "one stethoscope, black tubing, silver chestpiece", "multiple stethoscopes, extra chestpiece"),
        "hem": ((270, 930, 440, 1216), "1girl, close-up, white labcoat, orange track jacket, ribbed hem, jacket hem at waist, "
                "zipper, white t-shirt, black pants", "long jacket"),
    },
    # 12/5 Qwen 畫了 8 張都只有四指、沒有拇指（jc_hand2、jc_hand3），改用 Animagine 局部重畫
    "prep/jingcheng": {
        "hand": ((235, 705, 405, 860), "1girl, close-up, holding book, hand on book, thumb, fingernails, white labcoat, "
                 "blue sleeve, dark red book, gold ornament", "extra digits, fewer digits, missing thumb"),
    },
}


# Animagine 不懂聽診器的結構（局部重畫 8 張都還是兩個聽診頭、多垂一個環），改用 Qwen-Image-Edit 照文字指示修。
# 底圖是已經換好下襬的 yiqing_7_fix/hem_s0.6_3（Roger 挑的）
STETH_BASE = "yiqing_7_fix/hem_s0.6_3"
STETH_CROP = (220, 350, 600, 790)  # 832×1216 上的座標
STETH_MASK = (40, 40, 330, 400)  # 相對 STETH_CROP
STETH_PROMPT = ("Fix the stethoscope so that there is exactly one stethoscope. Its black tubing goes around the back of her neck; "
                "one end hangs down on the left side of her chest and ends in the two silver earpieces, the other end hangs "
                "down on the right side and ends in one round silver chestpiece. Remove the extra chestpiece and the extra "
                "loop. Keep her orange track jacket, the white lab coat, the lighting and the anime art style exactly as they are.")


JC_FACE_PROMPT = ("Redraw her face to look exactly like the woman in image 2: the same eyes, eyelashes, eyebrows, grey-framed "
                  "glasses, nose, lips and gentle smile. Keep her head angle, her long black hair, the lighting and the anime "
                  "art style of image 1.")


# 12/5 其他四位用 Qwen 修的地方（底圖是 direct-prep 的輸出，座標是 832×1216）：名稱 → (底圖, 裁切範圍, 重畫範圍（相對裁切）, 指示)
RELIGHT_PROMPT = ("Relight this anime illustration. Warm afternoon sunlight comes from the upper left, slightly behind her: "
                  "the left edges of her hair, face and shoulders get a bright rim light, the right side of her hair, face "
                  "and lab coat falls into soft cool shadow. Keep her face, expression, eyes, hairstyle, clothes, every "
                  "accessory, the pose, the framing, the background and the anime art style exactly the same; only the "
                  "lighting changes.")
RELIGHT2_PROMPT = ("Relight this anime illustration. Bright neutral white daylight (not orange, not golden) comes from the "
                   "upper left: the left side of her hair, face and lab coat is lit, the right side falls into soft cool "
                   "shadow. Her hair stays exactly {hair} in both the lit and the shadowed parts; her skin, eyes and "
                   "clothes keep their original colors. Keep her face, expression, hairstyle, clothes, every accessory, "
                   "the pose, the framing, the background and the anime art style exactly the same; only the direction "
                   "of the light changes.")
RELIGHT3_ZX_PROMPT = ("Relight this anime illustration. Soft, bright neutral white daylight (not orange, not golden) comes "
                      "from the upper left: the left side of her hair and lab coat is gently lit, the right side falls into "
                      "soft cool shadow. All of her hair, including the side ponytail on the left, stays lavender purple, "
                      "never white or pink. Her face is evenly lit with no hard shadow line across it. Keep the blister "
                      "pack of white and lavender capsules in her breast pocket, the pen, the lanyard and ID card, her "
                      "face, expression, hairstyle, clothes, pose, framing, background and the anime art style exactly "
                      "the same; only the direction of the light changes.")
RELIGHT_BASES = {"jingcheng": ("prep/qwen/jc_face3_4", "black"), "ying": ("prep/qwen/ying_sleeve_3", "dark green"),
                 "yiqing": ("prep/yiqing", "orange"), "fei": ("prep/fei", "crimson red"),
                 "zhixun": ("prep/qwen/zx_pen_3", "lavender purple")}
QWEN_EDITS = {
    "jc_book": ("prep/jingcheng", (180, 560, 460, 960), (70, 80, 170, 162),
                "Remove the gold ornament from the cover of the dark red hardcover book so that the cover is plain dark red "
                "leather with only a thin border. Keep her hand, the book's shape, the lab coat and the anime art style "
                "exactly as they are."),
    "ying_sleeve": ("prep/ying", (0, 880, 360, 1216), (0, 170, 180, 336),
                    "Her right lab coat sleeve is long and hangs down past her fingers, completely covering her right hand so "
                    "that no skin is visible. Keep the lab coat, her black pants and the anime art style exactly as they are."),
    "zx_props": ("prep/zhixun", (120, 330, 700, 760), (80, 40, 500, 370),
                 "Add a thin blue lanyard around her neck that holds a small white hospital ID card on the front of her "
                 "purple sweater, and put a silver blister pack of white pills into the breast pocket of her white lab coat. "
                 "Keep her hair, face, hands, sweater, the lab coat and the anime art style exactly as they are."),
    # 12/5 Roger：靜澄的右手（抱書那隻）有點壞掉、芷薰右胸口袋的筆亂掉。書用 jc_book seed 4、道具用 zx_props seed 1 當底圖
    "jc_hand": ("prep/qwen/jc_book_4", (180, 560, 460, 960), (55, 145, 220, 270),
                "Redraw her right hand holding the book: her four fingers wrap around the right edge of the dark red "
                "hardcover book and her thumb rests on the front cover, a natural relaxed hand with five fingers. Keep the "
                "book, her blue sleeve, the lab coat and the anime art style exactly as they are."),
    # 12/5 Roger：jc_hand seed 3 沒有拇指，jc_book 去紋留下的塗抹也很怪。書封面留一點圖案可以，改用原圖當底圖
    "jc_hand2": ("prep/jingcheng", (180, 560, 460, 960), (55, 150, 220, 270),
                 "Redraw her right hand holding the book: her thumb is clearly visible lying on the front cover of the "
                 "dark red hardcover book, and her other four fingers curl around the right edge of the book. A natural "
                 "hand with exactly five fingers. Keep the gold ornament on the cover, her blue sleeve, the lab coat and "
                 "the anime art style exactly as they are."),
    # jc_hand2 四張都只畫四指、沒有拇指 → 寫明拇指的位置，範圍往下加大留空間
    "jc_hand3": ("prep/jingcheng", (180, 560, 460, 960), (55, 150, 220, 300),
                 "Redraw her right hand holding the book against her chest. The palm presses flat on the front cover. "
                 "Her four fingers curl around the right edge of the book. Her thumb is clearly visible below the index "
                 "finger, lying flat on the dark red cover and pointing to the right, with a visible thumbnail. Exactly "
                 "five fingers. Keep the gold ornament on the cover, her blue sleeve, the lab coat and the anime art style "
                 "exactly as they are."),
    # Animagine 8 張也沒有拇指（拇指被手背擋住）→ Roger 同意換姿勢：拇指壓在封面、四指繞到書背後
    "jc_hand4": ("prep/jingcheng", (180, 560, 460, 960), (55, 150, 220, 300),
                 "Change her right hand pose: she grips the right edge of the dark red hardcover book from the side. Only "
                 "her thumb is on the front cover, pressing down near the right edge with a visible thumbnail, and her "
                 "other four fingers are hidden behind the book. Keep the gold ornament on the cover, her blue sleeve, the "
                 "lab coat and the anime art style exactly as they are."),
    # jc_hand4 Qwen 照著原本手的輪廓畫，姿勢沒變 → 先把手抹掉（prep/jingcheng_nohand，見 make_nohand），再從袖口畫出新的手
    "jc_hand5": ("prep/jingcheng_nohand", (180, 560, 460, 960), (55, 150, 220, 300),
                 "Draw her right hand coming out of her blue sleeve and gripping the right edge of the dark red hardcover "
                 "book from the side. Only her thumb is on the front cover, pressing down near the right edge with a "
                 "visible thumbnail; her other four fingers are hidden behind the book. Keep the gold ornament on the "
                 "cover, her blue sleeve, the lab coat and the anime art style exactly as they are."),
    # 12/5 Roger：先用沒拇指的版本排版，同時試「手的參考圖」。hand-ref 畫了 12 張，ref_11 五指數得清楚、拇指明顯
    # （手從右上伸過來，左右翻轉後和靜澄從左邊伸過來的手同方向），當 image 2 給 Qwen
    "jc_hand6": ("prep/jingcheng_nohand", (180, 560, 460, 960), (55, 150, 220, 300),
                 "Draw her right hand coming out of her blue sleeve and resting on the front cover of the dark red "
                 "hardcover book in image 1, posed exactly like the hand in image 2: the palm flat on the cover, the "
                 "fingers lying on the cover and the thumb clearly visible with its thumbnail. Exactly five fingers. Keep "
                 "the gold ornament on the cover, her blue sleeve, the lab coat and the anime art style of image 1."),
    # 12/5 Roger：抱書的 seed 3、9 姿勢蠻好，但臉不夠好看 → 臉照 jingcheng_1（Roger 原本挑的臉）重畫，頭髮、角度不動
    "jc_face3": ("jingcheng_hug_3", (239, 90, 679, 590), (80, 90, 360, 400), JC_FACE_PROMPT),
    "jc_face9": ("jingcheng_hug_9", (203, 117, 643, 617), (80, 90, 360, 400), JC_FACE_PROMPT),
    "zx_pen": ("prep/qwen/zx_props_1", (160, 460, 420, 700), (70, 60, 170, 180),
               "Tidy the breast pocket on the left side of the image: it holds one neat black pen clipped on the pocket edge, "
               "nothing else. Keep the lab coat, her hair, the lanyard and the anime art style exactly as they are."),
    # 12/7 同學說芷薰口袋的藥片像 iPhone、遙控器：深灰圓角框 + 2×2 一樣大的圓 = 手機背面鏡頭。
    # 改成亮銀色鋁箔、長條、雙色膠囊（白配淡紫）
    "zx_capsule": ("prep/qwen/zx_pen_3", (440, 440, 700, 680), (75, 50, 165, 152),
                   "Replace the dark grey object sticking out of the breast pocket on the right side of the image with a "
                   "blister pack of medicine: a narrow, shiny silver aluminium foil strip, standing upright and half "
                   "inside the pocket, with two columns of clear plastic bubbles, each bubble holding one two-tone "
                   "capsule, white and lavender. Keep the pocket, the lab coat, her hair and the anime art style "
                   "exactly as they are."),
    # 第一輪 4 張都照原本的方形輪廓畫（2×2、深色框），先抹掉原本的方塊（make_nopill）、重畫範圍拉高
    # 12/21 Roger：芷薰翻轉後兩眼大小不一樣，左眼（畫面右邊）下緣是鋸齒、睫毛不自然，淚痣有一條黑線穿過去
    "zx_eye": ("prep/qwen/zx_capsule_short6_flip", (380, 170, 640, 430), (65, 55, 150, 145),  # 不含耳朵
               "Redraw her left eye, the one on the right side of the image, so that it matches her other eye: the same "
               "size and shape, a clean smooth lower eyelid line, natural soft eyelashes, a purple iris looking at the "
               "viewer. Below the outer corner of that eye there is one small dark beauty mole on clean, smooth skin, "
               "with no line or hair strand passing through it. Keep her other eye, face, hair, skin tone and the anime "
               "art style exactly as they are."),
    # 12/21 Roger：左眼用 zx_eye_1（「現在左眼很好」），右眼也跟著修，兩邊要協調 → 以 zx_eye_1 為底重畫右眼（畫面左邊）
    "zx_eye2": ("prep/qwen/zx_eye_1", (220, 140, 480, 400), (100, 90, 190, 165),  # 不含鼻子
                "Redraw her right eye, the one on the left side of the image, so that both eyes match: the same size, "
                "shape and openness as her other eye on the right side of the image, with the same purple iris and "
                "highlights, smooth eyelid lines and soft natural eyelashes. Her bangs may slightly overlap the top of "
                "this eye. No mole under this eye. Keep her other eye, the small beauty mole under it, her face, hair, "
                "skin tone and the anime art style exactly as they are."),
    # 12/21 Roger：兩隻眼睛分開畫，高光、虹膜不一樣；頭髮、眉毛、耳朵被動到 → 以翻轉圖（沒重畫過）為底，兩眼和淚痣一次重畫，
    # 貼回去只用貼著眼睛的橢圓（QWEN_PASTE）
    "zx_eyes": ("prep/qwen/zx_capsule_short6_flip", (280, 150, 600, 470),
                [(55, 82, 132, 128), (160, 86, 245, 134), (210, 130, 232, 150)],
                "Redraw both of her eyes together so that they match each other: the same size, almond shape and "
                "openness, the same purple iris with the same highlights, smooth clean eyelid lines and soft natural "
                "eyelashes, both looking at the viewer. Her bangs slightly overlap the top of the eye on the left side "
                "of the image. Under the eye on the right side of the image there is one small dark beauty mole on "
                "clean smooth skin with no line through it, and there is no mole under the other eye. Keep her "
                "eyebrows, bangs, hair, ears, nose and the anime art style exactly as they are."),
    # 12/21 Roger：合照裡芷薰的手壞了。原圖兩手交握、手指疊在一起，中間有深色的三角縫；翻轉後左半被顏緋擋住，剩下的糊成一團
    "zx_hands": ("prep/qwen/zx_eyes_1_mole", (200, 560, 520, 880), (40, 140, 320, 275),
                 "Redraw her two hands, which are lightly clasped in front of her waist: her hand on the right side of "
                 "the image rests on top of the back of her other hand. Draw natural anatomy with clearly separated "
                 "slender fingers, smooth skin and clean line art, with no dark gaps or extra fingers between the hands. "
                 "Keep the white coat sleeves, the purple sweater, the coat button, the coat and the anime art style "
                 "exactly as they are."),
    # 12/21 Roger：葉縈、以晴手臂和身體之間的縫，補成陰影後糊成一團（inpaint 把周圍的衣褶抹掉了）→ 重畫成貼著身體的袖子
    "relight2_ying_2_gap": ("prep/qwen/relight2_ying_2", (90, 640, 346, 960), (80, 80, 190, 240),
                            "Close the small gap between her arm and the side of her body: the white lab coat sleeve rests against the coat, separated only by one clean dark fold line, with smooth fabric shading and no holes or white spots. Keep the stethoscope, the other folds, the lighting and the anime art style exactly as they are."),
    "relight2_yiqing_2_gap": ("prep/qwen/relight2_yiqing_2", (420, 660, 676, 916), (80, 80, 170, 190),
                              "Close the small gap between her arm and the side of her body: the white lab coat sleeve rests against the coat, separated only by one clean dark fold line, with smooth fabric shading and no holes or white spots. Keep the stethoscope, the other folds, the lighting and the anime art style exactly as they are."),
    # 12/21 重新檢查：靜澄重打光後下半段的髮尾畫成灰色細枝分岔、中間有空洞（去背再準也還是樹枝狀）→ 重畫成整束的黑髮
    "relight2_jingcheng_4_hair": ("prep/qwen/relight2_jingcheng_4", (0, 480, 384, 1104), [(0, 60, 195, 450), (0, 450, 110, 530)],
                                  "Redraw the lower part of her long black hair that flows to the left in the wind: thick, "
                                  "smooth, glossy black locks with soft blue-gray highlights and clean tapered ends, on the "
                                  "plain white background. No thin gray branching strands and no gaps or holes inside the "
                                  "locks. Keep her white lab coat, her arm and the anime art style exactly as they are."),
    "zx_capsule2": ("prep/qwen/zx_pen_3_nopill", (440, 400, 700, 680), (80, 60, 160, 192),
                    "Draw a blister pack of medicine tucked in the breast pocket on the right side of the image: a tall, "
                    "narrow strip of shiny silver aluminium foil standing upright, about twice as tall as it is wide, its "
                    "lower part inside the pocket. It has two columns of clear plastic bubbles in several rows, each "
                    "bubble holding one two-tone capsule, white and lavender. Keep the pocket, the lab coat, her hair "
                    "and the anime art style exactly as they are."),
    # 12/6 Roger：每個人的亮暗面不一樣。背景的太陽在左上，以晴原圖的亮面在右上（最不一致）→ 整張重新打光試試
    "relight_yiqing": ("prep/yiqing", (0, 0, 832, 1216), (0, 0, 832, 1216), RELIGHT_PROMPT),
    # 以晴 seed 2 排進合照，Roger：全部重打光看看
    **{f"relight_{char}": (base, (0, 0, 832, 1216), (0, 0, 832, 1216), RELIGHT_PROMPT)
       for char, (base, _) in RELIGHT_BASES.items() if char != "yiqing"},
    # 暖光把髮色染掉（靜澄黑髮變棕、顏緋紅髮變橘、芷薰紫髮變粉白），後製把顏色拉回來會錯位、臉泛藍綠
    # → 改成中性白光，並寫明髮色
    **{f"relight2_{char}": (base, (0, 0, 832, 1216), (0, 0, 832, 1216), RELIGHT2_PROMPT.format(hair=hair))
       for char, (base, hair) in RELIGHT_BASES.items()},
    # 12/18 芷薰：relight2 的 seed 1、4 臉被硬陰影切成兩半，seed 2、3 側馬尾被照成白色。
    # 底圖換成口袋改成膠囊的 zx_capsule_short6，提示詞加強馬尾的顏色、不要硬陰影、保留泡殼片
    "relight3_zhixun": ("prep/qwen/zx_capsule_short6", (0, 0, 832, 1216), (0, 0, 832, 1216), RELIGHT3_ZX_PROMPT),
    # 12/21 Roger：以晴左上的頭髮很奇怪（重打光畫成米白色的逆光、外緣一條黃線、一根往外岔的長飛髮）。
    # 調色把米白拉回橘色會在邊緣泛出一圈橘色光暈 → 只重畫頭髮外緣（臉在範圍外）
    "yq_hairedge": ("prep/qwen/relight2_yiqing_2", (40, 20, 400, 460), (30, 40, 260, 440),
                    "Redraw the outer left edge of her orange bob haircut so the hair is a uniformly saturated orange with "
                    "a soft natural sheen, darker orange toward the ends, and one clean thin dark outline along the edge. "
                    "No pale cream or white glow on the hair, no yellow rim line and no stray long hairs sticking out. "
                    "Keep the haircut shape, the hairclip, her face, the background and the anime art style exactly as they are."),
    # 12/21 Roger：zx_hands_4 的右手壞掉（指節的紅色痕跡、手指結構不對）→ 提示詞寫清楚每隻手的結構
    "zx_hands2": ("prep/qwen/zx_eyes_1_mole", (200, 560, 520, 880), (40, 140, 320, 275),
                  "Redraw her two hands, relaxed and lightly overlapping in front of her waist: the hand on the right side "
                  "of the image rests on top of the back of the other hand. Each hand has one thumb and four slender "
                  "fingers with natural proportions and joints. Smooth even skin with no red marks, no scratches and no "
                  "extra lines on the back of the hand, simple clean anime line art. Keep the white coat sleeves, the "
                  "purple sweater, the coat button, the coat and the anime art style exactly as they are."),
    # 12/21 Roger：zx_hands2_4 的右手有兩層，拇指和食指之間多一根手指（合照裡左半被顏緋擋住，只看得到上面那隻手的拇指附近）
    # → 上面那隻手完整蓋住下面那隻，拇指和食指之間不露出別的手指
    "zx_hands3": ("prep/qwen/zx_eyes_1_mole", (200, 560, 520, 880), (40, 140, 320, 275),
                  "Redraw her two hands, relaxed in front of her waist. The hand on the right side of the image lies on top "
                  "and completely covers the back of her other hand. The top hand is drawn clearly: its four slender "
                  "fingers lie side by side pointing to the left, and its thumb lies along the upper edge of the hand, "
                  "also pointing to the left. Between the thumb and the index finger there is only the top hand itself, "
                  "with no fingers of the other hand showing through. Only the fingertips of the lower hand peek out "
                  "below the top hand. Natural anatomy, smooth even skin with no red marks, simple clean anime line art. "
                  "Keep the white coat sleeves, the purple sweater, the coat button, the coat and the anime art style "
                  "exactly as they are."),
    # zx_hands3 排進合照：上面那隻手的拇指和食指之間，露出底下那隻手淺色的手背（底下那隻的手腕被顏緋擋住）
    # → 以 seed 6（手背最乾淨）為底，只重畫拇指到食指那塊：拇指貼著食指，中間不留縫；手背上的白色刮痕順便去掉
    "zx_hands4": ("prep/qwen/zx_hands3_6", (200, 560, 520, 880), (130, 140, 270, 230),
                  "Redraw the hand on top so that its thumb lies snugly along the upper side of its index finger, both "
                  "pointing to the left, with no gap between the thumb and the index finger: the area between them is the "
                  "smooth skin of the top hand itself, and no part of the other hand shows there. Smooth even skin on the "
                  "back of the hand with no white streaks, no red marks and no scratches, simple clean anime line art. Keep "
                  "the fingertips below, the white coat sleeves, the purple sweater, the coat and the anime art style "
                  "exactly as they are."),
    # zx_hands4 還是在拇指下面露出一條淺色（底下那隻手的手背，左邊連到被顏緋擋住的手腕，Qwen 會接著畫）
    # → 底下那隻手整個藏在上面那隻手下面，拇指和食指之間露出紫色毛衣。以手背最乾淨的 seed 2 為底，範圍往左延伸到顏緋後面
    "zx_hands5": ("prep/qwen/zx_hands4_2", (200, 560, 520, 880), (100, 130, 270, 240),
                  "Her other hand is completely hidden underneath the hand on top, so only one hand is visible here. The "
                  "top hand's thumb points to the left above its index finger, and between the thumb and the index finger "
                  "you can see her purple sweater, not skin. Smooth even skin with no red marks, simple clean anime line "
                  "art. Keep the fingertips at the bottom, the back of the top hand, the white coat sleeves, the purple "
                  "sweater, the coat and the anime art style exactly as they are."),
    # 12/22 Roger：手背補成一片還是很奇怪。兩手交疊的右手腕、袖口都被顏緋擋住，剩下一塊沒有來源的皮膚，怎麼補都讀不懂
    # → 改姿勢：A 手插白袍口袋（沒有露出手指）、B 只留一隻手
    "zx_pocket": ("prep/qwen/zx_eyes_1_mole", (132, 500, 832, 1216), (0, 185, 580, 530),
                  "Change her pose: both arms now hang down relaxed at her sides, with both hands completely hidden inside "
                  "the side pockets of her white lab coat. No hands and no fingers are visible. The long white coat sleeves "
                  "reach down to the coat pockets, elbows slightly bent. The front of her purple sweater is fully visible "
                  "with nothing in front of it. Keep the ID badge, the capsule blister pack, the purple sweater, the dark "
                  "skirt, the coat buttons, the open lab coat, her hair, the background, the lighting and the anime art "
                  "style exactly as they are."),
    "zx_onehand": ("prep/qwen/zx_eyes_1_mole", (132, 500, 832, 1216), (30, 195, 440, 345),
                   "Remove her arm and hand on the left side of the image completely, showing the white lab coat and the "
                   "purple sweater there instead. Only one hand remains: the hand coming from the sleeve on the right side "
                   "of the image, resting lightly on the front of her purple sweater, with one thumb and four slender "
                   "relaxed fingers, natural anatomy and clean anime line art. No other fingers anywhere. Keep the ID "
                   "badge, the sweater, the coat buttons, the lab coat, the lighting and the anime art style exactly as they are."),
    # 12/21 Roger：摳圖還是很粗糙（毛邊、耳朵旁的色塊）。原圖背景是深藍夜空加櫻花，髮絲、縫隙都混著背景色，用規則挖補不乾淨
    # → 背景換成純綠（綠幕），算透明度、扣背景色都準；人物內部之後仍用原本那張（眼睛、淚痣、膠囊不換）
    "zx_greenbg": ("prep/qwen/zx_eyes_1_mole", (0, 0, 832, 1216), (0, 0, 832, 1216),
                   "Replace the entire background with a flat, uniform, pure bright green color (#00FF00), like a chroma key "
                   "green screen, with no cherry blossoms, no tree, no sky, no shadows and no gradients. Every gap between "
                   "the curls and strands of her hair must show the same flat green. Keep the woman exactly as she is: her "
                   "face, eyes, lavender hair and every curl, ears, lab coat, ID badge, capsule blister pack, hands, pose, "
                   "lighting and the anime art style unchanged."),
}


# Qwen 的第二張參考圖（direct 底下的路徑, 是否左右翻轉, 裁切範圍）
QWEN_REFS = {"jc_hand6": ("hand_ref/ref_11", True, (300, 0, 1024, 620)),
             "jc_face3": ("jingcheng_1", False, (142, 124, 528, 530)), "jc_face9": ("jingcheng_1", False, (142, 124, 528, 530))}


# 貼回去的範圍：{名稱: (橢圓 [(cx, cy, rx, ry)], 保留原本頭髮的長方形)}，整張圖座標
QWEN_PASTE = {"zx_eyes": ([(373, 254, 34, 18), (482, 260, 38, 19), (501, 290, 9, 9)], [(335, 230, 415, 252), (508, 236, 532, 300)])}


def qwen_edit(src, crop_box, mask_box, prompt, tag, seeds, out_name, ref=None, paste=None):
    """Qwen-Image-Edit（Lightning 8 步）只重畫 mask_box（一個或多個長方形），羽化貼回整張；out_name(seed) 是輸出路徑。
    ref 是第二張參考圖。paste 是貼回去用的範圍（paste_mask 的參數），沒給就用 mask_box 羽化"""
    from PIL import ImageDraw, ImageFilter, ImageOps
    cover_qwen.LIGHTNING = 8
    image = Image.open(src).convert("RGB")
    crop = image.crop(crop_box)
    mask = Image.new("L", crop.size, 0)
    for box in (mask_box if isinstance(mask_box[0], (tuple, list)) else [mask_box]):
        ImageDraw.Draw(mask).rectangle(box, fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(cover_qwen.PROPS_FEATHER))
    paste_m = paste_mask(crop, crop_box, *paste) if paste else mask
    cover_qwen.upload(crop, f"nmle_{tag}_src.png")
    cover_qwen.upload(mask.convert("RGB"), f"nmle_{tag}_mask.png")
    image2 = None
    if ref:
        name, flip, box = ref
        r = Image.open(OUT / "direct" / f"{name}.png").convert("RGB")
        r = ImageOps.mirror(r) if flip else r
        cover_qwen.upload(r.crop((r.width - box[2], box[1], r.width - box[0], box[3]) if flip else box), f"nmle_{tag}_ref.png")
        image2 = f"nmle_{tag}_ref.png"
    for seed in seeds:
        path = out_name(seed)
        raw = path.with_name(path.stem.replace("_qwen", "_qwen_raw") if "_qwen" in path.stem else path.stem + "_raw").with_suffix(".png")
        if not raw.exists():
            g = cover_qwen.graph(f"nmle_{tag}_src.png", seed, prompt, cover_qwen.NEGATIVE, image2=image2, mask=f"nmle_{tag}_mask.png")
            cover_qwen.download(cover_qwen.run(g), raw)
        out = Image.open(raw).convert("RGB").resize(crop.size, Image.LANCZOS)
        result = image.copy()
        result.paste(Image.composite(out, crop, paste_m), crop_box[:2])
        result.save(path)
        print(f"{tag} Qwen seed {seed}", flush=True)


def paste_mask(crop, crop_box, ellipses, keep_hair):
    """貼回去的範圍：橢圓（整張圖座標 (cx, cy, rx, ry)），羽化 2 px。
    keep_hair：這些長方形（整張圖座標）裡原本的淡紫色頭髮不貼（眼睛上面的瀏海）。
    12/21 Roger：重畫眼睛時頭髮、眉毛、耳朵被動到 → 長方形羽化會往外擴，改成貼著眼睛的橢圓"""
    import numpy as np
    from PIL import ImageDraw, ImageFilter
    x0, y0 = crop_box[:2]
    m = Image.new("L", crop.size, 0)
    d = ImageDraw.Draw(m)
    for cx, cy, rx, ry in ellipses:
        d.ellipse((cx - rx - x0, cy - ry - y0, cx + rx - x0, cy + ry - y0), fill=255)
    m = np.asarray(m.filter(ImageFilter.GaussianBlur(2))).astype(np.float32)
    hsv = np.asarray(crop.convert("HSV")).astype(np.float32)
    hue = hsv[..., 0] * 360 / 255
    hair = (hue > 245) & (hue < 325) & (hsv[..., 1] > 35) & (hsv[..., 1] < 115) & (hsv[..., 2] > 185)
    region = np.zeros(hair.shape, bool)
    for bx0, by0, bx1, by1 in keep_hair:
        region[max(0, by0 - y0):by1 - y0, max(0, bx0 - x0):bx1 - x0] = True
    import cv2
    protect = cv2.GaussianBlur((hair & region).astype(np.float32), (0, 0), 0.8)
    return Image.fromarray((m * (1 - protect)).round().clip(0, 255).astype(np.uint8))


# 12/5 靜澄的右手 Qwen 4 輪、Animagine 1 輪都畫不出拇指 → Roger：先用沒拇指的 hand_s0.6_3 排版，同時試
# 「先畫手的參考圖，再讓 Qwen 照參考圖改」。參考圖用 Animagine 直接畫特寫，挑五指正確、拇指在封面上的
HAND_REF_PROMPT = ("1girl, close-up, hand focus, book hug, holding book, dark red book, hardcover, thumb, fingernails, "
                   "white labcoat, blue sleeve, out of frame, head out of frame")


def cmd_hand_ref(args):
    import torch
    import outfits
    pipe = outfits.load_pipe()
    folder = OUT / "direct" / "hand_ref"
    folder.mkdir(parents=True, exist_ok=True)
    prompt = HAND_REF_PROMPT + outfits.SUFFIX
    outfits.check_tokens(prompt, "prompt")
    negative = outfits.NEGATIVE.replace("scenery, ", "") + ", extra digits, fewer digits, missing thumb"
    for seed in cover_qwen.parse_seeds(args.seeds):
        path = folder / f"ref_{seed}.png"
        if path.exists():
            continue
        pipe(prompt=prompt, negative_prompt=negative, width=1024, height=1024, guidance_scale=outfits.CFG,
             num_inference_steps=outfits.STEPS, generator=torch.Generator("cpu").manual_seed(seed)).images[0].save(path)
        print(f"hand_ref {seed}", flush=True)


NOHAND_BOX = (230, 700, 410, 835)  # 靜澄原本的右手（832×1216）
NOHAND_REF_Y = 840  # 手下方那一列：書封、書緣的線條都是直的，往上填就接得起來
NOHAND_SPLIT = (366, 695)  # 書右緣以右是白袍，手下方那裡露出深藍上衣，改用手上方那一列往下填


def make_nohand():
    """把靜澄的右手抹掉，讓 Qwen 不會照著舊的手的輪廓畫（cv2.inpaint 大範圍會糊成 X 形，改用同一欄往上填）"""
    import cv2
    import numpy as np
    path = OUT / "direct" / "prep" / "jingcheng_nohand.png"
    image = np.array(Image.open(OUT / "direct" / "prep" / "jingcheng.png").convert("RGB"))
    x0, y0, x1, y1 = NOHAND_BOX
    hsv = cv2.cvtColor(image[y0:y1, x0:x1], cv2.COLOR_RGB2HSV_FULL).astype(int)
    hue, sat, val = hsv[..., 0] * 360 / 256, hsv[..., 1], hsv[..., 2]
    skin = (((hue < 40) | (hue > 340)) & (sat > 40) & (val > 150)).astype(np.uint8)
    skin = cv2.dilate(cv2.morphologyEx(skin, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8)), np.ones((15, 15), np.uint8))
    region = image[y0:y1, x0:x1]
    ref = image[NOHAND_REF_Y, x0:x1].copy()
    split = NOHAND_SPLIT[0] - x0
    ref[split:] = image[NOHAND_SPLIT[1], NOHAND_SPLIT[0]:x1]
    fill = np.broadcast_to(ref, region.shape)
    region[skin > 0] = fill[skin > 0]
    Image.fromarray(image).save(path)


NOPILL_BOX = (533, 548, 579, 587)  # 芷薰口袋露出來的藥片（zx_pen_3，832×1216）


def make_nopill():
    """把口袋的方形藥片抹掉（範圍小，cv2.inpaint 不會糊成 X 形），讓 Qwen 不照方形輪廓畫"""
    import cv2
    import numpy as np
    image = np.array(Image.open(OUT / "direct" / "prep" / "qwen" / "zx_pen_3.png").convert("RGB"))
    mask = np.zeros(image.shape[:2], np.uint8)
    x0, y0, x1, y1 = NOPILL_BOX
    mask[y0:y1, x0:x1] = 255
    out = cv2.inpaint(image, mask, 7, cv2.INPAINT_TELEA)
    Image.fromarray(out).save(OUT / "direct" / "prep" / "qwen" / "zx_pen_3_nopill.png")


# 12/7 Roger 挑 zx_capsule2_3 的畫法，但 6 排 12 顆太多，「露出 4~6 顆最剛好」：整條往口袋裡推（不重新生成）
CAPSULE_SRC = "zx_capsule2_3"
CAPSULE_BOX = (533, 496, 575, 586)  # 泡殼片露在口袋外的部分；y 586 是口袋上緣（上緣的線留著不蓋）
CAPSULE_STRIP = (535, 497, 574)  # 泡殼片本身的左、上、右緣（外框描線算在內）
CAPSULE_SHIFTS = {"6": 43, "4": 57}  # 排距約 14 px：推 43 露出 3 排，推 57 露出 2 排（2×2 又像手機鏡頭，Roger 選 6）
# Roger：顏色不整齊，左上那顆左右相反（左紫右白），左下那顆四個色塊。中排兩顆是乾淨的「左白右紫」，當樣本複製到上、下排
# （樣本格子：左欄、右欄；上排在中排上方 16 px、下排在下方 14 px）
CAPSULE_UNIFORM = {"6": ([(538, 561, 558, 573), (555, 561, 575, 573)], [-16, 14])}


def make_capsule_short():
    """把 zx_capsule2_3 的泡殼片往下推進口袋，空出來的地方用抹掉藥片的底圖（zx_pen_3_nopill）補"""
    import numpy as np
    folder = OUT / "direct" / "prep" / "qwen"
    src = Image.open(folder / f"{CAPSULE_SRC}.png").convert("RGB")
    x0, y0, x1, y1 = CAPSULE_BOX
    # 只貼泡殼片本身（圓角矩形），長方形會把兩側的白袍邊角一起帶過去
    sx0, sy0, sx1 = CAPSULE_STRIP
    for label, shift in CAPSULE_SHIFTS.items():
        out = np.array(Image.open(folder / "zx_pen_3_nopill.png").convert("RGB"))
        # 抹藥片留下的模糊區（NOPILL_BOX）露出來的部分：用正上方那一列白袍往下填（這裡的布紋是直的）
        nx0, ny0, nx1, _ = NOPILL_BOX
        top = sy0 + shift
        if top > ny0:
            out[ny0:top, nx0:nx1] = out[ny0 - 1, nx0:nx1]
        image = Image.fromarray(out)
        mask = Image.new("L", (sx1 - sx0, y1 - shift - sy0), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, mask.width - 1, mask.height + 4), radius=3, fill=255)
        image.paste(src.crop((sx0, sy0, sx1, y1 - shift)), (sx0, top), mask)
        if label in CAPSULE_UNIFORM:
            image = uniform_capsules(image, *CAPSULE_UNIFORM[label], bottom=y1)
        image.save(folder / f"zx_capsule_short{label}.png")


def uniform_capsules(image, cells, offsets, bottom):
    """把樣本膠囊（含泡殼的光影）複製到其他排，六顆的顏色方向一致。圓角遮罩羽化 1 px，口袋上緣以下不貼"""
    from PIL import ImageFilter
    for x0, y0, x1, y1 in cells:
        cell = image.crop((x0, y0, x1, y1))
        mask = Image.new("L", cell.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle((1, 1, cell.width - 2, cell.height - 2), radius=5, fill=255)
        mask = mask.filter(ImageFilter.GaussianBlur(0.8))
        for dy in offsets:
            keep = max(0, min(cell.height, bottom - (y0 + dy)))
            image.paste(cell.crop((0, 0, cell.width, keep)), (x0, y0 + dy), mask.crop((0, 0, cell.width, keep)))
    return image


# 12/18 Roger：芷薰的光從右邊來，其他人都從左邊。後製漸層看起來怪，原本的打光比較好看、只是方向反了 → 整個人左右翻轉。
# （只翻頭試過：馬尾上半段換邊、下半段的捲髮還在原邊，肩膀兩邊都有重影）
# 翻轉後淚痣會跑到右眼下；設定是左眼下（characters.md，立繪用 KEEP_DARK 固定），塗掉再照原本那顆點回去
ZX_MOLE = (472, 290, 4)  # 原圖座標，半徑
ZX_FACE_AXIS = 401  # 臉中心 x（anime_face 270 + 262/2）
ZX_EYES_MOLE = (496, 294)  # zx_eyes_1 那顆淡痣的中心（旁邊的髮絲更暗，不能用找最暗點）
ZX_EYES_MOLE_R = 1.4
ZX_EYES_CREASE_BOX = (446, 245, 466, 257)  # 雙眼皮線往眼頭拖出去的那段
ZX_EYES_CREASE_END = 462  # 這個 x 以左的線完全補成皮膚，往右 6 px 漸變回原本的線
ZX_EYES_MOLE_COLOR = (50, 30, 42)
ZX_FLIP_STRIP = (535, 540, 575, 586)  # 沒翻的圖裡膠囊片的範圍（只取鋁箔，不含下面口袋上緣的白布）
ZX_FLIP_STRIP_SHIFT = (5, 8)  # 貼到翻轉圖時的位移：下緣插進這邊口袋的線（y 595）


def make_zx_flip(name="zx_capsule_short6"):
    import cv2
    import numpy as np
    folder = OUT / "direct" / "prep" / "qwen"
    src = np.asarray(Image.open(folder / f"{name}.png").convert("RGB"))
    W = src.shape[1]
    out = np.ascontiguousarray(src[:, ::-1])
    mx, my, r = ZX_MOLE
    old_x = W - 1 - mx  # 翻過去的那顆
    hole = np.zeros(out.shape[:2], np.uint8)
    cv2.circle(hole, (old_x, my), r + 2, 255, -1)
    out = cv2.inpaint(out, hole, 5, cv2.INPAINT_TELEA)
    # 新位置：翻轉後臉中心在 W-1-axis，痣在臉中心右邊同樣距離
    new_x = (W - 1 - ZX_FACE_AXIS) + (mx - ZX_FACE_AXIS)
    patch = src[my - r - 2:my + r + 3, mx - r - 2:mx + r + 3].astype(np.float32)
    lum = patch.mean(2)
    k = np.clip((np.median(lum) - lum) / 60, 0, 1)[..., None]  # 比周圍皮膚暗的部分才是痣
    dst = out[my - r - 2:my + r + 3, new_x - r - 2:new_x + r + 3].astype(np.float32)
    out[my - r - 2:my + r + 3, new_x - r - 2:new_x + r + 3] = (patch * k + dst * (1 - k)).round().astype(np.uint8)
    # 膠囊口袋翻到左胸會被顏緋的肩膀擋住；露出來的是插筆的口袋（兩邊口袋位置幾乎對稱）→ 筆塗掉，貼上沒翻的膠囊片
    # （顏色方向不變），下緣接到這邊口袋的上緣（y 588，原本 596）
    pen = np.zeros(out.shape[:2], np.uint8)
    pen[540:592, 545:572] = (out[540:592, 545:572].astype(np.float32).mean(2) < 120) * 255
    out = cv2.inpaint(out, cv2.dilate(pen, np.ones((5, 5), np.uint8)), 5, cv2.INPAINT_TELEA)
    x0, y0, x1, y1 = ZX_FLIP_STRIP
    dx, dy = ZX_FLIP_STRIP_SHIFT
    mask = Image.new("L", (x1 - x0, y1 - y0), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, x1 - x0 - 1, y1 - y0 - 1), radius=4, fill=255)
    from PIL import ImageFilter
    m = np.asarray(mask.filter(ImageFilter.GaussianBlur(0.8))).astype(np.float32)[..., None] / 255
    region = out[y0 + dy:y1 + dy, x0 + dx:x1 + dx].astype(np.float32)
    out[y0 + dy:y1 + dy, x0 + dx:x1 + dx] = (src[y0:y1, x0:x1] * m + region * (1 - m)).round().astype(np.uint8)
    Image.fromarray(out).save(folder / f"{name}_flip.png")
    return f"prep/qwen/{name}_flip"


def make_zx_eyes_mole(name="zx_eyes_1"):
    """zx_eyes_1 的兩眼最一致，修兩個小地方：
    1. 有淚痣那隻眼的雙眼皮線，靠眼頭那段往左下多拖了一截、還分成兩條（飄掉）→ 補回皮膚，線收在眼頭上方
    2. 淚痣畫得太淡 → 畫一顆深色圓點（4 倍超取樣再縮小，邊緣乾淨）。
       不從原圖複製：原圖的淚痣有一條髮絲線穿過去，複製會把線一起帶過來"""
    import cv2
    import numpy as np
    folder = OUT / "direct" / "prep" / "qwen"
    out = np.asarray(Image.open(folder / f"{name}.png").convert("RGB")).copy()
    # 1. 雙眼皮線的內側尾端
    x0, y0, x1, y1 = ZX_EYES_CREASE_BOX
    lum = out.astype(np.float32).mean(2)
    yy, xx = np.mgrid[0:out.shape[0], 0:out.shape[1]]
    hair = np.abs(xx - (450 - (yy - 244) * 0.75)) < 2  # 左上那根斜的髮絲，不碰
    m = np.zeros(lum.shape, np.uint8)
    box = (xx >= x0) & (xx < x1) & (yy >= y0) & (yy < y1)
    m[box & (lum < 216) & (lum > 120) & ~hair] = 255
    m = cv2.dilate(m, np.ones((2, 2), np.uint8))
    fill = cv2.inpaint(out, m, 3, cv2.INPAINT_TELEA)
    w = np.clip((ZX_EYES_CREASE_END - xx) / 6, 0, 1) * (m > 0)
    w = cv2.GaussianBlur(w.astype(np.float32), (0, 0), 0.6)[..., None]
    out = (fill * w + out * (1 - w)).round().astype(np.uint8)
    # 2. 淚痣
    cx, cy = ZX_EYES_MOLE
    k = 4
    big = Image.new("L", (out.shape[1] * k, out.shape[0] * k), 0)
    from PIL import ImageDraw
    r = ZX_EYES_MOLE_R * k
    ImageDraw.Draw(big).ellipse(((cx + 0.5) * k - r, (cy + 0.5) * k - r, (cx + 0.5) * k + r, (cy + 0.5) * k + r), fill=255)
    a = np.asarray(big.resize((out.shape[1], out.shape[0]), Image.BOX)).astype(np.float32)[..., None] / 255
    out = out * (1 - a) + np.array(ZX_EYES_MOLE_COLOR, np.float32) * a
    Image.fromarray(out.round().astype(np.uint8)).save(folder / f"{name}_mole.png")
    print(f"淚痣：{(cx, cy)}", flush=True)


def cmd_direct_qwen(args):
    seeds = cover_qwen.parse_seeds(args.seeds)
    if any(QWEN_EDITS.get(n, ("",))[0] == "prep/qwen/zx_pen_3_nopill" for n in args.names):
        make_nopill()
    if any(QWEN_EDITS.get(n, ("",))[0] == "prep/jingcheng_nohand" for n in args.names):
        make_nohand()
    for name in args.names:
        if name == "steth":  # 以晴的聽診器（Roger 挑 seed 4）
            folder = OUT / "direct" / "yiqing_7_fix"
            qwen_edit(OUT / "direct" / f"{STETH_BASE}.png", STETH_CROP, STETH_MASK, STETH_PROMPT, "steth", seeds,
                      lambda s: folder / f"steth_qwen_{s}.png")
            continue
        base, crop_box, mask_box, prompt = QWEN_EDITS[name]
        folder = OUT / "direct" / "prep" / "qwen"
        folder.mkdir(exist_ok=True)
        qwen_edit(OUT / "direct" / f"{base}.png", crop_box, mask_box, prompt, name, seeds,
                  lambda s, n=name: folder / f"{n}_{s}.png", ref=QWEN_REFS.get(name), paste=QWEN_PASTE.get(name))


def cmd_direct_fix(args):
    import torch
    from PIL import ImageDraw, ImageFilter
    import outfits
    pipe = outfits.load_pipe(inpaint=True)
    src = OUT / "direct" / f"{args.image}.png"
    image = Image.open(src).convert("RGB")
    folder = OUT / "direct" / f"{args.image}_fix"
    folder.mkdir(exist_ok=True)
    for name in args.names or DIRECT_FIX[args.image]:
        box, tags, neg = DIRECT_FIX[args.image][name]
        pad = 64
        crop_box = (max(0, box[0] - pad), max(0, box[1] - pad), min(image.width, box[2] + pad), min(image.height, box[3] + pad))
        crop = image.crop(crop_box)
        k = 1024 / max(crop.size)
        big = (round(crop.width * k / 8) * 8, round(crop.height * k / 8) * 8)
        mask = Image.new("L", crop.size, 0)
        ImageDraw.Draw(mask).rectangle((box[0] - crop_box[0], box[1] - crop_box[1], box[2] - crop_box[0], box[3] - crop_box[1]), fill=255)
        mask = mask.filter(ImageFilter.GaussianBlur(12))
        prompt = tags + outfits.SUFFIX
        outfits.check_tokens(prompt, "prompt")
        negative = outfits.NEGATIVE.replace("scenery, ", "") + ", " + neg
        for strength in args.strength:
            for seed in cover_qwen.parse_seeds(args.seeds):
                path = folder / f"{name}_s{strength}_{seed}.png"
                if path.exists():
                    continue
                out = pipe(prompt=prompt, negative_prompt=negative, image=crop.resize(big, Image.LANCZOS),
                           mask_image=mask.resize(big, Image.LANCZOS), width=big[0], height=big[1], strength=strength,
                           guidance_scale=outfits.CFG, num_inference_steps=outfits.STEPS,
                           generator=torch.Generator("cpu").manual_seed(seed)).images[0]
                patch = Image.composite(out.resize(crop.size, Image.LANCZOS), crop, mask)
                result = image.copy()
                result.paste(patch, crop_box[:2])
                result.save(path)
                print(f"{name} s{strength} seed {seed}", flush=True)


# 12/5 Roger 挑靜澄 1、葉縈 13、顏緋 2、芷薰 13（以晴是 yiqing_7_fix/steth_qwen_4）。不用 GPU 的修正：
#   顏緋、芷薰的側編髮／側馬尾和立繪在相反邊 → 整張左右翻轉（Roger 同意）
#   芷薰翻轉後淚痣跑到另一邊 → 擦掉，把原圖的淚痣貼到翻轉後畫面右眼的內下方（和立繪同側）
#   葉縈的髮帶畫成紅色（立繪是綠色）、以晴的髮夾畫成銀色（立繪是粉紅色）→ 換色相
PREP_SRC = {"jingcheng": "jingcheng_1", "ying": "ying_13", "fei": "fei_2", "zhixun": "zhixun_13",
            "yiqing": "yiqing_7_fix/steth_qwen_4"}
PREP_FLIP = {"fei", "zhixun"}
MOLE = (489, 286)  # 芷薰原圖淚痣的位置（832×1216，找暗點量的；目測的 (482, 288) 差了 7 px 擦不掉）
MOLE_EYE = ((370, 262), (478, 258))  # 原圖畫面左、右眼的中心（2 倍放大的格線量的）；翻轉後畫面右眼＝原圖畫面左眼的鏡像
YING_RIBBON_HUE = 145  # 立繪的綠色髮帶
# 只在髮帶範圍內換：整張換會把背景的木門、櫻花枝、指尖都染綠（12/5 第一次）
YING_RIBBONS = [(215, 350, 335, 500), (5, 500, 100, 700), (400, 380, 480, 450)]
YIQING_CLIP = (462, 200, 510, 238)  # 髮夾範圍（下緣到 238，再往下是耳廓的白色反光，會被染粉）
YIQING_CLIP_HUE, YIQING_CLIP_SAT = 350, 110


def cmd_direct_prep(args):
    import cv2
    import numpy as np
    from PIL import ImageOps
    folder = OUT / "direct" / "prep"
    folder.mkdir(exist_ok=True)
    for char, name in PREP_SRC.items():
        image = Image.open(OUT / "direct" / f"{name}.png").convert("RGB")
        w = image.width
        if char in PREP_FLIP:
            image = ImageOps.mirror(image)
        if char == "zhixun":
            orig = Image.open(OUT / "direct" / f"{name}.png").convert("RGB")
            arr = np.asarray(image).copy()
            old = (w - 1 - MOLE[0], MOLE[1])
            hole = np.zeros(arr.shape[:2], np.uint8)
            cv2.circle(hole, old, 6, 255, -1)
            arr = cv2.inpaint(arr, hole, 5, cv2.INPAINT_TELEA)
            image = Image.fromarray(arr)
            eye = (w - 1 - MOLE_EYE[0][0], MOLE_EYE[0][1])  # 翻轉後畫面右眼
            dx, dy = MOLE[0] - MOLE_EYE[1][0], MOLE[1] - MOLE_EYE[1][1]  # 原圖淚痣在畫面右眼的外下方
            new = (eye[0] + dx, eye[1] + dy)
            r = 7
            patch = orig.crop((MOLE[0] - r, MOLE[1] - r, MOLE[0] + r + 1, MOLE[1] + r + 1))
            # 淚痣的方塊貼到新位置前，先換成新位置周圍的膚色底，只留暗點
            base = image.crop((new[0] - r, new[1] - r, new[0] + r + 1, new[1] + r + 1))
            p, b = np.asarray(patch).astype(np.float32), np.asarray(base).astype(np.float32)
            dark = np.clip((p.mean(-1) < p.mean() - 25).astype(np.float32), 0, 1)[..., None]
            dark = cv2.GaussianBlur(dark, (3, 3), 0)[..., None]
            image.paste(Image.fromarray((p * dark + b * (1 - dark)).round().astype(np.uint8)), (new[0] - r, new[1] - r))
            print(f"芷薰淚痣：{old} → {new}", flush=True)
        if char == "ying":
            total = 0
            for box in YING_RIBBONS:
                crop = image.crop(box)
                hsv = np.asarray(crop.convert("HSV")).astype(np.float32)
                hue = hsv[..., 0] * 360 / 255
                # 白袍上的粉色反光彩度約 60–100，只抓高彩度的紅；右邊的髮帶在陰影裡偏暗，暗的放寬
                red = ((hue < 20) | (hue > 330)) & ((hsv[..., 1] > 110) | ((hsv[..., 1] > 60) & (hsv[..., 2] < 130)))
                hsv[..., 0] = np.where(red, YING_RIBBON_HUE / 360 * 255, hsv[..., 0])
                image.paste(Image.fromarray(hsv.round().astype(np.uint8), "HSV").convert("RGB"), box[:2])
                total += int(red.sum())
            print(f"葉縈髮帶換色：{total} px", flush=True)
        if char == "yiqing":
            crop = image.crop(YIQING_CLIP)
            hsv = np.asarray(crop.convert("HSV")).astype(np.float32)
            hue = hsv[..., 0] * 360 / 255
            # 只換人物上的（範圍上緣有白色背景，12/5 第一次被染成粉紅）；遮罩是 bria-rmbg 算的
            alpha = np.asarray(Image.open(OUT / "direct" / "yiqing_7_final_mask.png").convert("L").crop(YIQING_CLIP)) > 128
            silver = alpha & (hsv[..., 1] < 70) & (hsv[..., 2] > 110) & ~((hue > 5) & (hue < 45) & (hsv[..., 1] > 40))
            hsv[..., 0] = np.where(silver, YIQING_CLIP_HUE / 360 * 255, hsv[..., 0])
            hsv[..., 1] = np.where(silver, np.maximum(hsv[..., 1], YIQING_CLIP_SAT), hsv[..., 1])
            image.paste(Image.fromarray(hsv.round().astype(np.uint8), "HSV").convert("RGB"), YIQING_CLIP[:2])
            print(f"以晴髮夾換色：{int(silver.sum())} px", flush=True)
        image.save(folder / f"{char}.png")


# ---- 方向 2 排版：五位直接畫的圖去背，排在乾淨背景上 ----
# 12/5 Roger 挑好的五張（靜澄的手先用沒有拇指的 hand_s0.6_3，參考圖做法成功再換）
# 12/18 目前的版本：四個人重新打光（relight2），芷薰不重打光、口袋換成膠囊、整個人左右翻轉（光線方向跟其他人一致）
DIRECT_PICK = {"jingcheng": "prep/qwen/relight2_jingcheng_4_hair_2", "ying": "prep/qwen/relight2_ying_2",
               "yiqing": "prep/qwen/yq_hairedge_1", "fei": "prep/qwen/relight2_fei_4",
               "zhixun": "prep/qwen/zx_pocket_2"}  # 12/21 以晴：重畫左上髮緣（seed 1）；芷薰：手重畫第二輪（seed 4）
# 芷薰的演變：兩眼一起重畫（zx_eyes_1 + 淚痣、雙眼皮修正）→ 雙手（zx_hands_4、zx_hands2_4，Roger 說壞掉）→ zx_hands5_1_fix（手背補成一片，還是奇怪）→ 改成手插口袋 zx_pocket_2
DIRECT_LAYOUT_REF = "closer_s1.3_fix_z140_h3"  # 站位、臉的大小沿用舊封面（Roger 定過的身高差、肩膀重疊）
# 對齊臉之後的微調（畫布 px）。靜澄：揮手被葉縈的頭擋住 → 往左（還是擋住，Roger 說這樣的排版可以）
# 12/5 一開始也往下移 90 px 把圖層下緣推出畫面，但這樣她矮了約 3.5 cm（舊排版 1 cm = 臉寬/14），改成拉長下緣（DIRECT_EXTEND）
DIRECT_SHIFT = {"jingcheng": (-110, 0)}
DIRECT_EXTEND = {"jingcheng": (240, 120)}  # 圖層最下面 240 px（白袍、裙子，直的布料）往下拉長 120 px，補到畫面底
# 臉的大小微調：偵測框有的把頭髮框進去，量「眼睛到下巴」（受轉頭影響最小）以晴、顏緋小了約 7%（Roger 問比例有沒有跑掉）
DIRECT_FACE = {"yiqing": 1.07, "fei": 1.07}
# 芷薰側馬尾和頭之間的縫隙，深色背景被 bria-rmbg 當成頭髮留下來。紫髮最暗的陰影也比背景亮，範圍內越暗越透明
# （範圍是原圖 832×1216 的座標；裙子也是暗的，所以只限頭部左側）
# 靜澄抱書 seed 3 的髮尾是逆光，髮絲之間的白色背景被 bria-rmbg 留下來，排上去變成米色的「樹枝」。
# 照來源圖（不是角色）設定，範圍是白袍左邊的髮尾；又亮又沒彩度的越透明
# 範圍是多邊形：12/6 原本用長方形 (0,380)–(185,1216)，白袍左下襬也是又亮又沒彩度，被一起挖掉（Roger：下襬不見了）。
# 沿著白袍左緣（約 (200,940) 斜到 (0,1140)）往內收
JC_HAIR_GAPS = [([(0, 380), (190, 380), (192, 920), (120, 1020), (40, 1080), (0, 1100)], 160)]
DIRECT_LIGHT_HOLES = {"jingcheng_hug_3": JC_HAIR_GAPS}
# 只局部重畫過（輪廓沒變）的圖，去背遮罩、臉的位置沿用原圖：12/6 換臉的 jc_face3_4 自己跑 bria-rmbg，背景留下一層半透明，
# 臉的偵測框也變了（縮放跑掉、下緣切邊又露出來）
DIRECT_GEOMETRY = {"prep/qwen/jc_face3_4": "jingcheng_hug_3",  # 縫隙亮度中位數 197、彩度 53
                   # 12/6 重新打光：構圖沒變，但 Qwen 輸出和原圖差 4–5 px，先對齊回原圖（align_to）再沿用原圖的遮罩、臉的位置
                   **{f"prep/qwen/relight2_{c}_{s}": base for c, (base, _) in RELIGHT_BASES.items() for s in range(1, 9)},
                   # 12/18 芷薰的口袋改成膠囊（只改口袋，輪廓沒變）→ 遮罩沿用 zx_pen_3
                   "prep/qwen/zx_capsule_short6": "prep/qwen/zx_pen_3",
                   **{f"prep/qwen/relight3_zhixun_{s}": "prep/qwen/zx_capsule_short6" for s in range(1, 9)},
                   # 12/21 芷薰的左眼重畫（只改眼睛）→ 遮罩、臉框沿用翻轉圖
                   **{f"prep/qwen/zx_eye_{s}": "prep/qwen/zx_capsule_short6_flip" for s in range(1, 9)},
                   **{f"prep/qwen/zx_eye2_{s}": "prep/qwen/zx_capsule_short6_flip" for s in range(1, 9)},
                   **{f"prep/qwen/zx_eyes_{s}": "prep/qwen/zx_capsule_short6_flip" for s in range(1, 9)},
                   "prep/qwen/zx_eyes_1_mole": "prep/qwen/zx_capsule_short6_flip",
                   **{f"prep/qwen/zx_hands_{s}": "prep/qwen/zx_capsule_short6_flip" for s in range(1, 9)},
                   **{f"prep/qwen/relight2_{c}_2_gap_{s}": RELIGHT_BASES[c][0] for c in ("ying", "yiqing") for s in range(1, 9)},
                   **{f"prep/qwen/relight2_jingcheng_4_hair_{s}": RELIGHT_BASES["jingcheng"][0] for s in range(1, 9)},
                   **{f"prep/qwen/zx_hands2_{s}": "prep/qwen/zx_capsule_short6_flip" for s in range(1, 9)},
                   **{f"prep/qwen/zx_hands3_{s}": "prep/qwen/zx_capsule_short6_flip" for s in range(1, 9)},
                   **{f"prep/qwen/zx_hands4_{s}": "prep/qwen/zx_capsule_short6_flip" for s in range(1, 9)},
                   **{f"prep/qwen/zx_hands5_{s}": "prep/qwen/zx_capsule_short6_flip" for s in range(1, 9)},
                   "prep/qwen/zx_hands5_1_fix": "prep/qwen/zx_capsule_short6_flip",
                   **{f"prep/qwen/zx_{p}_{s}": "prep/qwen/zx_capsule_short6_flip" for p in ("pocket", "onehand") for s in range(1, 9)},
                   **{f"prep/qwen/yq_hairedge_{s}": RELIGHT_BASES["yiqing"][0] for s in range(1, 9)}}


def geometry_of(name):
    """沿用誰的遮罩、臉的位置（可以連鎖：重打光 → 換臉 → 原圖）"""
    while name in DIRECT_GEOMETRY:
        name = DIRECT_GEOMETRY[name]
    return name


def align_to(image, ref):
    """把 image 對齊到 ref（仿射，ECC）。光線不同，用梯度強度比對"""
    import cv2
    import numpy as np

    def grad(im):
        g = cv2.GaussianBlur(np.asarray(im.convert("L")).astype(np.float32) / 255, (0, 0), 2)
        return cv2.magnitude(cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1))
    warp = np.eye(2, 3, dtype=np.float32)
    _, warp = cv2.findTransformECC(grad(ref), grad(image), warp, cv2.MOTION_AFFINE,
                                   (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 200, 1e-6), None, 5)
    out = cv2.warpAffine(np.asarray(image), warp, ref.size, flags=cv2.INTER_LANCZOS4 | cv2.WARP_INVERSE_MAP,
                         borderMode=cv2.BORDER_REPLICATE)
    # 12/18 Roger：靜澄左側頭髮壞了。對齊時圖往右移約 17 px，左邊空出來的那條被最邊緣的像素複製成橫條紋 → 改用原圖補，羽化 4 px
    valid = cv2.warpAffine(np.ones(image.size[::-1], np.float32), warp, ref.size,
                           flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderValue=0)
    valid = cv2.GaussianBlur(cv2.erode(valid, np.ones((5, 5), np.uint8)), (0, 0), 2)[..., None]
    # 12/21 其他模型檢查：靜澄左下角有 L 形藍灰框線 → 補邊的原圖和重打光的顏色不同（原圖的白袍偏藍）。
    # 原圖先加上兩張圖的局部色差（只在有效範圍內算，normalized convolution 往外延伸）
    refa = np.asarray(ref).astype(np.float32)
    w = valid[..., 0] > 0.99
    diff = np.where(w[..., None], out.astype(np.float32) - refa, 0)
    num = cv2.GaussianBlur(diff, (0, 0), 15)
    den = cv2.GaussianBlur(w.astype(np.float32), (0, 0), 15)[..., None]
    refa = refa + num / np.maximum(den, 1e-3)
    out = (out * valid + refa * (1 - valid)).round().clip(0, 255).astype(np.uint8)
    print(f"  對齊：{np.round(warp, 3).tolist()}", flush=True)
    return Image.fromarray(out)
# 左：馬尾和頭的縫隙；右：捲髮末端。12/18 Roger 要修小瑕疵：馬尾縫隙還有褐色殘影（深藍背景留了一部分）→ 門檻 55 → 90
# （120 會連耳朵下面的陰影一起挖掉；只挖成塊暗區的做法會把馬尾邊緣啃成鋸齒）
DIRECT_DARK_HOLES = {"zhixun": [((100, 40, 330, 400), 90), ((480, 180, 700, 520), 55)]}
# 12/21 Roger：合照裡淚痣那隻眼的眼尾睫毛變色。上面第一個框翻轉後蓋到眼尾，睫毛夠暗被挖透明 → 眼睛附近不挖（座標同上，未翻轉）
DIRECT_DARK_KEEP = {"zhixun": [(295, 222, 340, 290)]}


def guided_alpha(alpha, image, radius=3, eps=1e-3):
    """遮罩的邊緣貼齊圖裡的輪廓（guided filter，He et al. 2010，以灰階圖為引導）。
    12/18 Roger：芷薰的捲髮邊緣鋸齒化。bria-rmbg 的遮罩在細捲髮上本身就是階梯狀，放大 1.38 倍後很明顯；
    引導濾波讓遮罩沿著線稿走，細髮絲在圖上看得到所以會留下來（單純模糊會讓細髮絲變透明）"""
    import cv2
    import numpy as np
    g = np.asarray(image.convert("L")).astype(np.float32) / 255
    p = np.asarray(alpha).astype(np.float32) / 255
    k = (2 * radius + 1,) * 2
    mean = lambda x: cv2.blur(x, k)  # noqa: E731
    mg, mp = mean(g), mean(p)
    a = (mean(g * p) - mg * mp) / (mean(g * g) - mg * mg + eps)
    b = mp - a * mg
    q = mean(a) * g + mean(b)
    # 確定是人物內部或背景的地方不動，只修邊緣附近
    edge = cv2.dilate((np.abs(p - 0.5) < 0.49).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    out = np.where(edge, q, p)
    return Image.fromarray((out.clip(0, 1) * 255).round().astype(np.uint8))


# ---- 12/21 其他模型檢查後的修正（座標都是原圖 832×1216） ----
# 葉縈左邊馬尾的緞帶尾巴從手臂後面露出來，垂在靜澄的袖子上（三份報告都提到）→ 白袍左邊的綠色去掉
DIRECT_ERASE_GREEN = {"prep/qwen/ying_sleeve_3": (0, 460, 140, 740)}
# 手臂和身體之間的縫：邊緣留著原圖的白色背景，疊上去變成白邊和碎塊 → 補成白袍的陰影
# 第 5 個值（可省略）：比框內中位數亮多少也算縫，只有重打光的圖（key_gaps）用。以晴的縫中間被重打光畫成一塊淡藍 (135,150,195)，
# 跟白色差太多抓不到，留在縫裡會被統一光線的 bloom 照成一個發光的粉色亮點
DIRECT_FILL_GAPS = {"prep/qwen/ying_sleeve_3": [(150, 700, 290, 910)], "prep/yiqing": [(490, 720, 610, 890, 30)]}
# 白袍色溫：五件的中位數 (176,179,195)～(209,192,213)，以晴偏洋紅、葉縈偏暗偏藍、芷薰和顏緋偏紫 → 往同一個中性白拉
COAT_TARGET = (198, 195, 208)
# 芷薰頭頂離上緣只有約 18 px（1920 寬），放 Logo、裁手機版會被切到（Roger：往下移一點）→ 五個人一起往下（畫布 px，×0.71 是 1920 寬）。
# 五個圖層的下緣都超出畫布，往下移不會露出下緣
DIRECT_ALL_SHIFT = (0, 42)
DIRECT_UNIFY = "g"  # cover_qwen.UNIFY 的哪一組
# 白袍描線被畫成淡灰的是葉縈、以晴。靜澄被照成灰白、米色的髮絲也符合「淡灰白」，套上去會被削掉（12/21 Roger：頭髮壞了）
# 12/21 重新檢查：灰圈其實是 cover_qwen.cmd_unify 多乘一次透明度（已修）；削掉最外圈淺灰反而把白袍和描線之間挖空，
# 以晴白袍右緣留下一條斷斷續續的透明縫（點線）→ 不削，只留柔化邊緣（拿掉的話葉縈白袍疊在書上的邊又變成鋸齒）
DIRECT_TRIM_RIM = {"ying", "yiqing"}
COAT_STRENGTH = 0.8
DIRECT_COAT_TARGET_SKIP = set()
# 背景右下角的大片失焦花瓣，形狀偏圓像污漬（兩份報告提到）。畫布 2688×1512 的座標
def erase_green(alpha, image, box):
    """緞帶尾巴在白袍左邊：逐列找白袍的左緣（連續 8 px 以上的亮、低彩度），左緣往左 3 px 以外全部刪掉（留白袍的輪廓線）。
    12/21 第一版把綠色往外擴 5 px 刪，連白袍邊緣也刪掉，出現階梯缺口；只刪綠色又留下緞帶的高光和輪廓線"""
    import numpy as np
    from scipy.ndimage import median_filter
    x0, y0, x1, y1 = box
    hsv = np.asarray(image.convert("HSV")).astype(np.float32)
    hue = hsv[..., 0] * 360 / 255
    a = np.asarray(alpha).copy()
    coat = (a > 200) & (hsv[..., 2] > 170) & (hsv[..., 1] < 45)
    green = (hue > 80) & (hue < 190) & (hsv[..., 1] > 40)
    edges = np.full(y1 - y0, x1, np.float32)
    for i, y in enumerate(range(y0, y1)):
        run = 0
        for x in range(x0, a.shape[1]):
            run = run + 1 if coat[y, x] else 0
            if run >= 8:
                edges[i] = x - 7
                break
    edges = median_filter(edges, size=9)
    rows = np.convolve(green[y0:y1, x0:x1].any(1), np.ones(21), "same") > 0  # 有緞帶的列（上下各 10 列）
    for i, y in enumerate(range(y0, y1)):
        if rows[i]:
            e = int(edges[i])
            a[y, x0:max(x0, e - 3)] = 0
            a[y, max(x0, e - 3):e + 3][green[y, max(x0, e - 3):e + 3]] = 0  # 白袍輪廓線旁邊的綠色
    return Image.fromarray(a)


def fill_gaps(rgba, alpha, boxes, paint=True):
    """框內被白袍包住的透明洞（不碰框邊的）補成不透明，洞和周圍 3 px 的顏色用 inpaint 從白袍補"""
    import cv2
    import numpy as np
    a = np.asarray(alpha).copy()
    rgb = np.ascontiguousarray(np.asarray(rgba.convert("RGB")))
    for x0, y0, x1, y1, *_ in boxes:
        sub = (a[y0:y1, x0:x1] < 160).astype(np.uint8)
        n, labels, stats, _ = cv2.connectedComponentsWithStats(sub, connectivity=4)
        hole = np.zeros_like(sub)
        for i in range(1, n):
            x, y, w, h = stats[i, :4]
            if x > 0 and y > 0 and x + w < x1 - x0 and y + h < y1 - y0:
                hole[labels == i] = 1
        if not hole.any():
            continue
        if not paint:  # 縫已經用 Qwen 重畫成布料，只把原圖遮罩的洞補起來
            full = np.zeros(a.shape, np.uint8); full[y0:y1, x0:x1] = cv2.dilate(hole, np.ones((5, 5), np.uint8))
            a[full > 0] = 255
            continue
        grow = cv2.dilate(hole, np.ones((15, 15), np.uint8))  # 7 px 時葉縈的縫補到白邊，變成一團白
        full = np.zeros(a.shape, np.uint8); full[y0:y1, x0:x1] = grow
        rgb = cv2.inpaint(rgb, full * 255, 5, cv2.INPAINT_TELEA)
        a[full > 0] = 255
        # 洞本身是手臂和身體之間的縫，畫成深色陰影，接上縫上下兩段的線（12/21 Roger：補成白袍色時線在中間斷掉，有斷層）
        ring = (cv2.dilate(grow, np.ones((31, 31), np.uint8)) > 0) & (grow == 0)
        sub_rgb = rgb[y0:y1, x0:x1].astype(np.float32)
        dark = np.percentile(sub_rgb[ring], 3, axis=0)
        k = cv2.GaussianBlur(hole.astype(np.float32), (0, 0), 1.2)[..., None]
        rgb[y0:y1, x0:x1] = (sub_rgb * (1 - k) + dark * k).round().astype(np.uint8)
    out = Image.fromarray(rgb).convert("RGBA")
    return out, Image.fromarray(a)


def key_gaps(rgba, alpha, image, boxes, offset=6, width=25, fill_width=70):
    """重打光圖的縫是近純白的背景：框內被白袍包住的白色區塊，透明度照「跟白色差多少」算，邊緣把白扣掉。
    12/21 重新檢查：補成陰影色會把周圍衣褶抹成一團；Qwen 重畫 4 張都還是留著縫。
    透明的話合照裡透出後面的粉色、藍色，像破洞 → 縫裡壓成白袍最深的陰影色，並設成不透明（原圖遮罩在這裡是挖空的）"""
    import cv2
    import numpy as np
    p = np.asarray(rgba.convert("RGB")).astype(np.float32)
    a = np.asarray(alpha).astype(np.float32) / 255
    for x0, y0, x1, y1, *opt in boxes:
        # 縫的顏色：框裡最亮的 0.4%（葉縈是純白 253；以晴的縫被重打光畫成淡藍白 (222,231,241)）
        box = p[y0:y1, x0:x1].reshape(-1, 3)
        lum = box.mean(1)
        white = np.median(box[lum >= np.percentile(lum, 99.6)], 0)
        key = np.clip((np.abs(p - white).max(2) - offset) / width, 0, 1)
        sub = key[y0:y1, x0:x1] < 0.5
        if opt:
            sub |= lum.reshape(y1 - y0, x1 - x0) > np.median(lum) + opt[0]
        sub = sub.astype(np.uint8)
        n, lab, st, _ = cv2.connectedComponentsWithStats(sub, connectivity=4)
        hole = np.zeros(sub.shape, np.uint8)
        for i in range(1, n):
            x, y, w, h, area = st[i]
            if area > 20 and x > 0 and y > 0 and x + w < x1 - x0 and y + h < y1 - y0:
                hole[lab == i] = 1
        if not hole.any():
            continue
        zone = np.zeros(a.shape, np.float32)
        zone[y0:y1, x0:x1] = cv2.dilate(hole, np.ones((11, 11), np.uint8))  # 縫邊的白色高光在縫外 3–5 px
        # 透明的話會透出背景的粉色、藍色，在白袍中間像破洞（合照裡試過）→ 縫填白袍最深的陰影色，不透明
        sub_rgb = p[y0:y1, x0:x1].reshape(-1, 3)
        shade = np.percentile(sub_rgb[sub_rgb.mean(1) < 200], 3, axis=0) * 0.85
        # 依「離縫多近」壓暗、只變暗不變亮：縫和描線之間的抗鋸齒像素（白黑混色）用色差判斷會被留下來，填黑後變成一圈亮邊
        near = np.zeros(a.shape, np.float32)
        near[y0:y1, x0:x1] = cv2.dilate(hole, np.ones((5, 5), np.uint8))
        w = np.clip(cv2.GaussianBlur(near, (0, 0), 1.2) * 1.6, 0, 1)[..., None]
        # 整塊同一個顏色像貼上去的平面 → 越往縫的中間越暗（深處照不到光）
        depth = np.zeros(a.shape, np.float32)
        depth[y0:y1, x0:x1] = cv2.distanceTransform(hole, cv2.DIST_L2, 5)
        depth = cv2.GaussianBlur(np.clip(depth / 6, 0, 1), (0, 0), 1.5)[..., None]
        p = np.minimum(p, p * (1 - w) + shade * (1 - 0.35 * depth) * w)
        a = np.maximum(a, zone)
        print(f"  縫：{int(hole.sum())} px 填成陰影 {shade.round().tolist()}（縫的顏色 {white.round().tolist()}）", flush=True)
    out = Image.fromarray(p.round().astype(np.uint8)).convert("RGBA")
    return out, Image.fromarray((a * 255).round().astype(np.uint8))


def coat_outline(rgba, color=(118, 120, 140)):
    """白袍外緣畫一條連續的灰藍描線（縮放後的圖層上做）。
    12/21 重新檢查：以晴白袍的描線被重打光畫成淺灰，縮放後變成一點一點的。遮罩已經柔化，沿著遮罩邊緣畫就是連續的"""
    import cv2
    import numpy as np
    arr = np.asarray(rgba).astype(np.float32)
    rgb, a = arr[..., :3], arr[..., 3] / 255
    hsv = np.asarray(rgba.convert("RGB").convert("HSV")).astype(np.float32)
    coat = np.clip((60 - hsv[..., 1]) / 25, 0, 1) * np.clip((hsv[..., 2] - 110) / 40, 0, 1)
    inner = cv2.GaussianBlur(a, (0, 0), 1.5)
    band = np.clip((a - 0.5) / 0.5, 0, 1) * np.clip((1 - inner) / 0.25, 0, 1)
    band = cv2.GaussianBlur(band, (0, 0), 0.7) * cv2.GaussianBlur(coat, (0, 0), 2)
    k = np.clip(band * 1.2, 0, 0.85)[..., None]
    rgb = rgb * (1 - k) + np.array(color, np.float32) * k
    return Image.fromarray(np.dstack([rgb, arr[..., 3]]).round().clip(0, 255).astype(np.uint8), "RGBA")


def trim_gray_rim(alpha, image, width=2, cut=True):
    """最外圈 width px 的淡灰白像素去掉（Qwen 重打光把白袍的描線畫成淡灰，12/21 Roger：葉縈、以晴邊緣有一圈很奇怪的灰色）。
    只動灰白色（白袍），頭髮、皮膚的邊緣不動，細髮絲不會少。加深成深色描線試過：遮罩邊緣是階梯狀，變成斷斷續續的點線"""
    import cv2
    import numpy as np
    a = np.asarray(alpha).astype(np.float32)
    inside = (a > 128).astype(np.uint8)
    rim = inside & (1 - cv2.erode(inside, np.ones((2 * width + 1,) * 2, np.uint8)))
    hsv = np.asarray(image.convert("HSV")).astype(np.float32)
    gray = np.clip((60 - hsv[..., 1]) / 25, 0, 1) * np.clip((hsv[..., 2] - 110) / 40, 0, 1)
    if cut:
        k = cv2.GaussianBlur((rim * gray).astype(np.float32), (0, 0), 0.8)
        a = a * (1 - np.clip(k * 1.5, 0, 1))
    # 白袍的遮罩邊緣是階梯狀（每幾 px 跳一格），疊在深色上變成一串灰點 → 白袍邊緣附近先模糊再收邊，輪廓變成平順的曲線
    band = cv2.dilate(rim, np.ones((5, 5), np.uint8)).astype(np.float32) * gray
    t = np.clip((cv2.GaussianBlur(a / 255, (0, 0), 1.6) - 0.3) / 0.4, 0, 1)
    smooth = t * t * (3 - 2 * t) * 255
    g = cv2.GaussianBlur(band, (0, 0), 1.0)
    a = a * (1 - g) + smooth * g
    return Image.fromarray(a.round().clip(0, 255).astype(np.uint8))


def defringe(rgba, alpha, skip=None):
    """邊緣半透明那圈的顏色換成往內一點的實心顏色，透明度不動（12/21 Roger：葉縈、以晴邊緣有一圈灰色）。
    灰色是去背時邊緣像素混到原圖的背景色；只換顏色不縮遮罩，細髮絲不會少"""
    import cv2
    import numpy as np
    rgb = np.asarray(rgba.convert("RGB")).astype(np.float32)
    a = np.asarray(alpha).astype(np.float32) / 255
    solid = (a > 0.97).astype(np.float32)
    num = cv2.GaussianBlur(rgb * solid[..., None], (0, 0), 2.5)
    den = cv2.GaussianBlur(solid, (0, 0), 2.5)[..., None]
    fill = num / np.maximum(den, 1e-4)
    band = ((a > 0.01) & (a <= 0.97))[..., None] & (den > 0.05)
    if skip is not None:  # hair_key 已經把背景扣掉的範圍
        band &= (skip < 0.5)[..., None]
    rgb = np.where(band, fill, rgb)
    out = Image.fromarray(rgb.round().clip(0, 255).astype(np.uint8)).convert("RGBA")
    out.putalpha(alpha)
    return out


def coat_balance(rgba):
    """白袍（低彩度的亮部、下面三分之二）的中位數往 COAT_TARGET 拉；彩度越低、越亮套得越多，皮膚頭髮不動"""
    import numpy as np
    arr = np.asarray(rgba).astype(np.float32)
    rgb, al = arr[..., :3], arr[..., 3]
    hsv = np.asarray(rgba.convert("RGB").convert("HSV")).astype(np.float32)
    sat, val = hsv[..., 1], hsv[..., 2]
    m = (al > 250) & (sat < 45) & (val > 150)
    m[:m.shape[0] // 3] = False
    if m.sum() < 1000:
        return rgba
    gain = np.array(COAT_TARGET, np.float32) / np.median(rgb[m], 0)
    w = (np.clip((70 - sat) / 25, 0, 1) * np.clip((val - 90) / 40, 0, 1))[..., None] * COAT_STRENGTH
    # 12/22：芷薰的增益是減紅加綠，套到近白的高光（頭髮、白袍、臉緣）變成薄荷綠 → 越接近白色套得越少
    w = w * np.clip((250 - rgb.min(axis=2)) / 45, 0, 1)[..., None]
    rgb = rgb * (1 + (gain - 1) * w)
    print(f"  白袍：增益 {np.round(gain, 3).tolist()}", flush=True)
    return Image.fromarray(np.dstack([rgb.round().clip(0, 255), al]).astype(np.uint8), "RGBA")


BG_PETAL = [(2325, 1225), (2395, 1225), (2400, 1170), (2688, 1170), (2688, 1512), (2480, 1512), (2400, 1470), (2350, 1370)]


def clean_bg(path):
    """右下角的大片失焦花瓣抹掉：樹幹的部分補上面那段樹幹的紋理，草地的部分補左邊的草地。
    之前用 inpaint 補，範圍從 x=2400 開始，花瓣尖端沒蓋到 → 芷薰口袋旁一團白光（12/22 才發現），樹幹也變成一片霧"""
    import cv2
    import numpy as np
    bg = np.asarray(Image.open(path).convert("RGB")).astype(np.float32)
    H, W = bg.shape[:2]
    hsv = cv2.cvtColor(bg.astype(np.uint8), cv2.COLOR_RGB2HSV)
    area = region_mask((W, H), BG_PETAL, 0) > 0.5
    petal = ((hsv[..., 2] > 125) & (hsv[..., 1] < 115) & area).astype(np.uint8)
    mask = cv2.dilate(petal, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (31, 31)))
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    trunk = cv2.remap(bg, 2415 + (xx - 2400) * 0.6, yy - 260, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    lum = trunk.mean(axis=2, keepdims=True)
    trunk *= np.minimum(1, 62 / np.maximum(lum, 1))  # 樹皮的反光壓掉，不要又變成一塊亮的
    grass = cv2.remap(bg, xx - 95, yy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    t = np.clip((xx - 2392) / 16, 0, 1)[..., None]
    k = cv2.GaussianBlur(mask.astype(np.float32), (0, 0), 6)[..., None]
    bg = bg * (1 - k) + (grass * (1 - t) + trunk * t) * k
    Image.fromarray(bg.round().clip(0, 255).astype(np.uint8)).save(path)


# 12/21 Roger：靜澄的頭髮壞了（破洞、一截一截的樹枝、米色碎片）。重打光把髮絲畫成和原圖不同的形狀，原圖的遮罩對不上；
# trim_gray_rim 又把被照成灰白、米色的髮絲削掉。重打光圖的背景是近純白 → 頭髮範圍內改用「跟背景色差多少」當透明度，
# 再把混到的白扣掉（細髮絲是半透明的深色，不是被切斷的灰白）。範圍是對齊後的圖的座標：頭左側到白袍左緣以外，不含臉、白袍
DIRECT_HAIR_KEY = {"jingcheng": {
    "poly": [(0, 180), (240, 30), (300, 10), (290, 120), (255, 190), (240, 250), (235, 330), (215, 425), (205, 600),
             (195, 800), (198, 920), (120, 1020), (40, 1080), (0, 1100)],
    "base_only": [(190, 0, 275, 330)],  # 背景的窗框（淡灰直條）：只留原本遮罩有的
    "neutral": 0.8,
}}


def hair_key(rgba, alpha, image, poly, base_only=(), neutral=0.0):
    """範圍內：透明度 = 跟背景色（範圍內又亮又沒彩度的中位數）的最大色差 / 120；顏色把背景扣掉（unmix）。
    髮上被包住的小亮塊（高光、花瓣）補回不透明、補成周圍頭髮的顏色。回傳 rgba、alpha、範圍（defringe 不動範圍內）"""
    import cv2
    import numpy as np
    region = Image.new("L", image.size, 0)
    ImageDraw.Draw(region).polygon(poly, fill=255)
    reg = cv2.GaussianBlur(np.asarray(region).astype(np.float32) / 255, (0, 0), 2)
    p = np.asarray(image).astype(np.float32)
    hsv = np.asarray(image.convert("HSV")).astype(np.float32)
    bgc = np.median(p[(reg > 0.99) & (hsv[..., 1] < 20) & (hsv[..., 2] > 235)], 0)
    key = np.clip((np.abs(p - bgc).max(2) - 8) / 120, 0, 1)
    base = np.asarray(alpha).astype(np.float32) / 255
    for x0, y0, x1, y1 in base_only:
        key[y0:y1, x0:x1] = np.minimum(key[y0:y1, x0:x1], base[y0:y1, x0:x1])
    # 被頭髮包住的小亮塊
    n, lab, st, _ = cv2.connectedComponentsWithStats((key < 0.5).astype(np.uint8), connectivity=4)
    holes = np.zeros(key.shape, np.uint8)
    for i in range(1, n):
        x, y, w, h, area = st[i]
        # 只補圓圓的一顆（高光、花瓣）：髮絲之間的細縫是長條的，補起來會糊成一片（12/21 第一版補了 3228 px）
        if 20 < area < 400 and area / (w * h) > 0.55 and max(w, h) / min(w, h) < 2.5:
            comp = lab == i
            ring = (cv2.dilate(comp.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0) & ~comp
            if (reg[comp] > 0.99).all() and np.median(key[ring]) > 0.8:
                holes[comp] = 1
    # 12/21 重新檢查：補成周圍頭髮的顏色（inpaint、中位數、偏暗的色）都會變成一塊平的灰紫色糊塊。
    # 原圖這裡本來就畫了一顆高光 → 保留重打光畫的高光，連外圍光暈一起設成不透明、不扣白
    keep = np.zeros(key.shape, np.float32)
    if holes.any():
        grow = cv2.dilate(holes, np.ones((9, 9), np.uint8))
        keep = cv2.GaussianBlur(grow.astype(np.float32), (0, 0), 2.0)
        key = np.maximum(key, keep)
    # 原本人物附近才算（背景其他地方的花、樹枝不要）
    near = cv2.GaussianBlur(cv2.dilate((base > 0.25).astype(np.uint8), np.ones((31, 31), np.uint8)).astype(np.float32), (0, 0), 4)
    key *= near
    a = base * (1 - reg) + key * reg
    unmix = (bgc + (p - bgc) / np.maximum(key, 0.03)[..., None]).clip(0, 255)
    if neutral:  # 黑髮：米色高光扣掉白之後會變橘褐 → 半透明的髮絲往同亮度的灰拉
        gray = unmix.mean(2, keepdims=True)
        w = (neutral * np.clip((0.95 - key) / 0.3, 0, 1))[..., None]
        unmix = unmix * (1 - w) + gray * w
    rgb = np.where((key > 0.03)[..., None], unmix * reg[..., None] + p * (1 - reg[..., None]), p)
    out = Image.fromarray(rgb.round().astype(np.uint8)).convert("RGBA")
    print(f"  頭髮：背景色 {bgc.tolist()}，{int(holes.sum())} px 的高光設成不透明", flush=True)
    return out, Image.fromarray((a * 255).round().clip(0, 255).astype(np.uint8)), reg


# 12/21 Roger：芷薰耳朵下方、馬尾捲髮之間壞了。原圖這些縫是深藍背景，挖成半透明後透出櫻花、樹幹，剩下的細髮絲描線像破蕾絲。
# 被頭髮包住（沒有連到外面背景）的深色縫改成頭髮暗面的深紫色、不透明（後面那層頭髮的陰影）；連到外面的才透明。
# 座標是翻轉後的圖；眼睛也夠暗，排除
# 第二個框：12/21 重新檢查，右下的捲髮之間也有被包住的空洞，合照裡變成只剩描線的空心圈（白袍、膠囊在框外）
ZX_ENCLOSED = {"box": [(470, 40, 760, 560), (600, 480, 832, 760)], "protect": [(440, 200, 535, 300)], "shade": 0.82}


def enclosed_dark(alpha, image, box, protect):
    """被頭髮包住的深色區域：深色或遮罩低的地方，從圖的上、右、左上緣連不到的部分"""
    import cv2
    import numpy as np
    a = np.asarray(alpha).astype(np.float32) / 255
    val = np.asarray(image.convert("HSV"))[..., 2].astype(np.float32)
    bgl = ((a < 0.4) | (val < 80)).astype(np.uint8)
    _, lab = cv2.connectedComponents(bgl, connectivity=4)
    edge = set(np.unique(np.concatenate([lab[0], lab[:, -1], lab[:600, 0]]))) - {0}
    out = (bgl > 0) & ~np.isin(lab, list(edge))
    inside = np.zeros_like(out)
    for x0, y0, x1, y1 in box:
        inside[y0:y1, x0:x1] = True
    for px0, py0, px1, py1 in protect:
        inside[py0:py1, px0:px1] = False
    return out & inside


def fill_shade(rgba, alpha, image, region, shade_k):
    """region 補成頭髮暗面的顏色（同一區頭髮的第 8 百分位 × shade_k）、不透明"""
    import cv2
    import numpy as np
    p = np.asarray(rgba.convert("RGB")).astype(np.float32)
    a = np.asarray(alpha).astype(np.float32) / 255
    hsv = np.asarray(image.convert("HSV")).astype(np.float32)
    hue = hsv[..., 0] * 360 / 255
    near = cv2.dilate(region.astype(np.uint8), np.ones((41, 41), np.uint8)) > 0
    hair = near & (a > 0.9) & (hue > 230) & (hue < 300) & (hsv[..., 2] > 90)
    shade = np.percentile(p[hair], 8, axis=0) * shade_k
    k = cv2.GaussianBlur(region.astype(np.float32), (0, 0), 0.8)[..., None]
    rgb = p * (1 - k) + shade * k
    a = np.maximum(a, k[..., 0])
    print(f"  縫隙補成 {np.round(shade).tolist()}（{int(region.sum())} px）", flush=True)
    return Image.fromarray(rgb.round().clip(0, 255).astype(np.uint8)).convert("RGBA"), Image.fromarray((a * 255).round().astype(np.uint8))


# 12/21 重新檢查：顏緋、以晴的頭髮朝光那側被重打光畫得很淡（接近白），疊到藍天上像漂白過。
# 頭髮範圍（原圖的色相、彩度）內：顏色（Lab 的 a、b）用原圖的，明暗用重打光的，但最多比原圖亮 10（L 0–100）
DIRECT_HAIR_COLOR = {"yiqing": ((8, 40), 0.35)}
# 顏緋用上面的做法，頭頂出現暗綠色的髒紋（原圖和重打光的髮流對不準，原圖的暗色髮線被套上去）→ 只用重打光自己的色相，
# 太淡的紅髮彩度拉到 0.5。臉（含腮紅、瀏海間的額頭）和下半身（紅色上衣）不動。座標是對齊後的圖
DIRECT_HAIR_SAT = {"fei": {"hue": (330, 10), "target": 0.5, "max_y": 480, "base_hue": 352,
                           "protect": [(300, 240), (380, 190), (535, 190), (525, 330), (485, 405), (490, 480), (360, 480), (330, 405), (295, 330)]}}


def boost_hair_sat(image, hue, target, max_y, protect, base_hue):
    import cv2
    import numpy as np
    a = np.asarray(image)
    hsv = cv2.cvtColor(a, cv2.COLOR_RGB2HSV_FULL).astype(np.float32)
    h, sat, val = hsv[..., 0] * 360 / 256, hsv[..., 1] / 255, hsv[..., 2] / 255
    face = Image.new("L", image.size, 0)
    ImageDraw.Draw(face).polygon(protect, fill=255)
    region = np.zeros(sat.shape, np.float32)
    region[:max_y] = 1
    region *= 1 - np.asarray(face).astype(np.float32) / 255
    lo, hi = hue
    in_hue = ((h >= lo) | (h <= hi)) if lo > hi else ((h >= lo) & (h <= hi))
    sat_soft = cv2.GaussianBlur(sat, (0, 0), 2.0)  # 逐點的彩度在接近白的地方忽高忽低，遮罩會一點開一點關
    m = cv2.GaussianBlur(in_hue.astype(np.float32) * region * np.clip((sat_soft - 0.03) / 0.05, 0, 1), (0, 0), 2.0)
    s2 = sat + (np.maximum(sat_soft, target) - sat) * m
    v2 = val - (val - np.minimum(val, 0.96)) * m
    # 接近白色的地方色相不穩（每點不一樣），彩度一拉高變成雜色點 → 越淡越用紅髮的色相
    w = np.clip((0.3 - sat) / 0.2, 0, 1) * m
    d = (base_hue - h + 180) % 360 - 180
    h2 = (h + d * w) % 360
    out = np.dstack([h2 * 256 / 360, s2 * 255, v2 * 255]).clip(0, 255).astype(np.uint8)
    return Image.fromarray(cv2.cvtColor(out, cv2.COLOR_HSV2RGB_FULL))


def restore_hair_color(geo, image, hue_range, min_sat, cap=10, inside=None):
    import cv2
    import numpy as np
    g = np.asarray(geo)
    a = np.asarray(image)
    hsv = cv2.cvtColor(g, cv2.COLOR_RGB2HSV_FULL).astype(np.float32)
    h, sat = hsv[..., 0] * 360 / 256, hsv[..., 1] / 255
    lo, hi = hue_range
    in_hue = ((h >= lo) | (h <= hi)) if lo > hi else ((h >= lo) & (h <= hi))
    hair = cv2.morphologyEx((in_hue & (sat > min_sat)).astype(np.float32), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    m = cv2.GaussianBlur(cv2.dilate(hair, np.ones((5, 5), np.uint8)), (0, 0), 2)[..., None]
    if inside is not None:
        # 12/21 Roger：以晴髮緣外多一小坨橘色。原圖那裡有一根往外岔的飛髮，顏色被套到重畫後圖的背景上，摳圖又把它留下來
        # → 只在這張圖自己的人物範圍內套原圖的顏色
        m = m * (np.asarray(inside).astype(np.float32) / 255)[..., None]
    lg = cv2.cvtColor(g, cv2.COLOR_RGB2LAB).astype(np.float32)
    la = cv2.cvtColor(a, cv2.COLOR_RGB2LAB).astype(np.float32)
    ab_g = cv2.GaussianBlur(lg[..., 1:], (0, 0), 1.0)
    # 12/21 重新檢查：原圖頭髮外緣有幾條近白的高光，遮罩擴張後把「無色」套到重打光的橘髮上，變成灰色髮絲
    # → 原圖比重打光鮮豔的地方才用原圖的顏色
    chroma = lambda ab: np.hypot(ab[..., 0] - 128, ab[..., 1] - 128)
    ab = np.where((chroma(ab_g) >= chroma(la[..., 1:]))[..., None], ab_g, la[..., 1:])
    lab = np.dstack([np.minimum(la[..., 0], lg[..., 0] + cap * 2.55), ab])
    out = cv2.cvtColor(lab.clip(0, 255).astype(np.uint8), cv2.COLOR_LAB2RGB).astype(np.float32)
    return Image.fromarray((out * m + a * (1 - m)).round().astype(np.uint8))


# 12/21 Roger：摳圖還是很粗糙（芷薰耳朵旁的色塊、毛邊，以晴左上頭髮發白）。之前沿用原圖的 bria 遮罩，再用一條條規則
# 挖洞、補色（hair_key、key_gaps、enclosed_dark…），背景是深藍夜空或近白時都補不乾淨。
# 改成標準的摳圖：birefnet-general 抓輪廓 → 邊緣 3 px 內用 closed-form matting 逐根算透明度 → foreground estimation
# 把邊緣混到的背景色扣掉（pymatting）。直接在要用的那張圖上算（重打光的圖先對齊），不再沿用原圖的遮罩。
# 試過：isnet-anime 捲髮邊緣糊、縫裡留深藍；birefnet 單獨用細髮絲變虛線；trimap 留 7 px 會在捲髮裡留下背景殘影
DIRECT_MATTE = True


def fine_matte(image):
    """回傳（扣掉背景色的 RGBA、alpha）。結果依圖的內容快取在 direct/matte_cache"""
    import hashlib
    import cv2
    import numpy as np
    from pymatting import estimate_alpha_cf, estimate_foreground_ml
    from rembg import new_session, remove
    cache = OUT / "direct" / "matte_cache" / f"{hashlib.sha1(image.tobytes()).hexdigest()[:16]}.png"
    if cache.exists():
        out = Image.open(cache).convert("RGBA")
        return out, out.getchannel("A")
    global _BIREFNET
    if "_BIREFNET" not in globals():
        _BIREFNET = new_session("birefnet-general")
    img = np.asarray(image.convert("RGB")).astype(np.float64) / 255
    base = np.asarray(remove(image.convert("RGB"), session=_BIREFNET, only_mask=True)).astype(np.float64) / 255
    tri = np.full(base.shape, 0.5)
    tri[cv2.erode((base > 0.9).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0] = 1
    tri[cv2.erode((base < 0.1).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0] = 0
    a = np.clip(estimate_alpha_cf(img, tri), 0, 1)
    f = np.clip(estimate_foreground_ml(img, a), 0, 1)
    out = Image.fromarray((np.dstack([f, a]) * 255).round().astype(np.uint8), "RGBA")
    cache.parent.mkdir(parents=True, exist_ok=True)
    out.save(cache)
    return out, out.getchannel("A")


def fill_pinholes(rgba, image, max_area=600):
    """被不透明區域完全包住的圓形小洞補回原圖的像素、不透明。
    12/21：靜澄頭髮上的白色高光在近白的背景上，摳圖把它當成背景，合照裡變成一顆半透明的粉色點。
    只補「很圓、本身很亮、周圍是深色頭髮」的（高光）。條件放寬時（填滿率 0.45、不看亮度）把芷薰捲髮之間的深藍、
    靜澄髮絲之間的白色背景、顏緋的縫都補回來了"""
    import cv2
    import numpy as np
    arr = np.asarray(rgba).astype(np.float32)
    a = arr[..., 3] / 255
    n, lab, st, _ = cv2.connectedComponentsWithStats((a < 0.6).astype(np.uint8), connectivity=4)
    fill = np.zeros(a.shape, np.uint8)
    lum = np.asarray(image.convert("L")).astype(np.float32)
    for i in range(1, n):
        x, y, w, h, area = st[i]
        if 15 < area < max_area and area / (w * h) > 0.65 and max(w, h) / min(w, h) < 1.6:
            win = (slice(max(y - 4, 0), y + h + 4), slice(max(x - 4, 0), x + w + 4))
            comp = (lab[win] == i).astype(np.uint8)
            ring = (cv2.dilate(comp, np.ones((7, 7), np.uint8)) > 0) & (comp == 0)
            if np.median(a[win][ring]) > 0.9 and lum[win][comp > 0].mean() > 200 and np.median(lum[win][ring]) < 130:
                fill[lab == i] = 1
    if not fill.any():
        return rgba
    k = cv2.GaussianBlur(cv2.dilate(fill, np.ones((5, 5), np.uint8)).astype(np.float32), (0, 0), 1.0)
    src = np.asarray(image.convert("RGB")).astype(np.float32)
    arr[..., :3] = arr[..., :3] * (1 - k[..., None]) + src * k[..., None]
    arr[..., 3] = np.maximum(arr[..., 3], k * 255)
    print(f"  補了 {int(fill.sum())} px 被包住的小洞", flush=True)
    return Image.fromarray(arr.round().clip(0, 255).astype(np.uint8), "RGBA")


# 12/21 Roger：靜澄髮梢右邊「櫻花被裁掉，空了一個洞」。原圖有一片櫻花花瓣蓋在髮梢上，摳圖把整片花瓣當背景扣掉，
# 被花瓣蓋住的那段頭髮也跟著沒了 → 花瓣留下來、不透明（{圖: (找粉紅色的範圍, 花瓣淡色尖端的多邊形)}，對齊後的座標）。
# 淡色尖端的顏色和天空一樣（約 190,197,224），分不開，只能用多邊形
DIRECT_KEEP_PETAL = {"prep/qwen/relight2_jingcheng_4_hair_2":
                     ((595, 320, 670, 400), [(606, 348), (611, 341), (624, 342), (638, 347), (646, 354), (640, 358), (612, 358)])}


def keep_petal(rgba, image, box, poly):
    """box 裡最大的一塊粉紅色加上 poly，換回原圖的像素、不透明，邊緣羽化 1 px"""
    import cv2
    import numpy as np
    from PIL import ImageDraw
    a = np.asarray(image.convert("RGB")).astype(np.int32)
    x0, y0, x1, y1 = box
    pink = np.zeros(a.shape[:2], np.uint8)
    pink[y0:y1, x0:x1] = ((a[..., 0] - a[..., 1] > 8) & (a[..., 0] > 140))[y0:y1, x0:x1]
    pink = cv2.morphologyEx(pink, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(pink, connectivity=8)
    m = (lab == 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))).astype(np.uint8) if n > 1 else pink
    tip = Image.new("L", image.size, 0)
    ImageDraw.Draw(tip).polygon(poly, fill=1)
    m = np.maximum(m, np.asarray(tip))
    k = cv2.GaussianBlur(m.astype(np.float32), (0, 0), 0.8)
    out = np.asarray(rgba).astype(np.float32)
    # 羽化的那一圈原本是透明的，摳圖在那裡的「前景顏色」是從頭髮外推的深色，混進去會變成一圈灰邊 → 顏色整個用原圖
    out[..., :3] = np.where((k > 0.004)[..., None], a, out[..., :3])
    out[..., 3] = np.maximum(out[..., 3], k * 255)
    return Image.fromarray(out.round().clip(0, 255).astype(np.uint8), "RGBA")


# 12/21 重新檢查：芷薰右側一根捲髮尖端有一團黑點，是原圖的深藍背景（亮度約 25）被摳圖當成不透明。
# 頭髮 160–190、描線 100 以上，所以只在右側捲髮的範圍內把很暗的像素去掉（耳朵後、脖子的深色是陰影，不在範圍內）
DIRECT_DARK_CUT = {"zhixun": [((715, 550, 760, 585), 45)]}  # 範圍放大到整片捲髮時，白袍和頭髮之間的深藍陰影也被挖掉、透出背景的白光


def cut_dark(alpha, image, boxes):
    import numpy as np
    a = np.asarray(alpha).astype(np.float32)
    lum = np.asarray(image.convert("L")).astype(np.float32)
    for (x0, y0, x1, y1), limit in boxes:
        a[y0:y1, x0:x1] *= np.clip((lum[y0:y1, x0:x1] - limit * 0.6) / (limit * 0.4), 0, 1)
    return Image.fromarray(a.round().clip(0, 255).astype(np.uint8))


def drop_islands(alpha, min_area=400):
    """遮罩裡沒有連到身體的小塊（髮絲末端的描線碎片、被留下來的花瓣）去掉"""
    import cv2
    import numpy as np
    a = np.asarray(alpha).copy()
    n, labels, stats, _ = cv2.connectedComponentsWithStats((a > 24).astype(np.uint8), connectivity=8)
    small = [i for i in range(1, n) if stats[i, cv2.CC_STAT_AREA] < min_area]
    a[np.isin(labels, small)] = 0
    return Image.fromarray(a)


def make_zx_hands_fix():
    """12/22 芷薰的手：左手疊在右手上，拇指和食指之間該看到一整片右手手背，但重畫五輪都被縫和描線切成一條一條，像多一根手指。
    先試過整塊塗成毛衣 → Roger：右手掌不見了，只剩四根手指頭（指尖還在下面）。
    → 以 zx_hands5_1 為底，補成連續的手背：上緣一條輪廓線、拇指下方和虎口有陰影，中間沒有縫"""
    import cv2
    import numpy as np
    d = OUT / "direct" / "prep" / "qwen"
    a = np.asarray(Image.open(d / "zx_hands5_1.png").convert("RGB")).astype(np.float32)
    w, y0, h, z = a.shape[1], 690, 100, 8
    thumb = [(371.5, 714), (373, 717.5), (376, 720.5), (382, 723), (390, 725), (398, 725.5), (406, 727), (414, 729)]
    index = [(413, 730), (393, 743.5), (370, 757), (350, 769.5), (339.5, 778)]
    top = [(325, 723), (340, 720.5), (355, 718.8), (366, 718), (373.5, 718)]  # 右手手背的上緣

    def draw(kind, ps, **kw):
        m = Image.new("L", (w * z, h * z), 0)
        getattr(ImageDraw.Draw(m), kind)([((x + 0.5) * z, (y - y0 + 0.5) * z) for x, y in ps], fill=255, **kw)
        return np.asarray(m.resize((w, h), Image.BOX)).astype(np.float32)[..., None] / 255

    line = lambda ps, t: draw("line", ps, width=int(t * z), joint="curve")
    soft = lambda m, sig: cv2.GaussianBlur(m, (0, 0), sig)[..., None]
    region = draw("polygon", thumb + index + [(325, 778), (325, 712), (371.5, 712)])
    hand = draw("polygon", top + thumb[2:] + index + [(325, 778)])
    sweater = np.repeat(a[706:711, 348:372].mean((0, 1))[None, None], h, 0) * 0.9
    skin, shade = np.array([227, 186, 183], np.float32), np.array([211, 143, 138], np.float32)
    # 左手投在右手上的陰影：拇指下方一條、虎口較寬
    sh = np.clip(np.maximum(line([(x, y + 3) for x, y in thumb[1:]], 7),
                            draw("polygon", [(386, 724), (414, 729), (394, 743), (388, 738)])), 0, 1)
    sh = soft(sh, 0.9)
    palm = skin * (1 - sh) + shade * sh
    rim = line([(x, y + 1.6) for x, y in top[:-1]], 1.6) * 0.8  # 上緣的亮邊，跟左手一致
    palm = palm * (1 - rim) + np.array([250, 240, 234], np.float32) * rim
    win = a[y0:y0 + h]
    win = win * (1 - region) + sweater * region
    win = win * (1 - hand) + palm * hand
    ln = np.maximum(np.maximum(line(thumb, 1.3), line(top, 1.2)), line(index, 1.0) * 0.85)
    a[y0:y0 + h] = win * (1 - ln) + np.array([62, 36, 48], np.float32) * ln
    Image.fromarray(a.round().clip(0, 255).astype(np.uint8)).save(d / "zx_hands5_1_fix.png")


# ---- 12/22 三份 AI 檢查報告逐條放大核對後的局部修正 ----
# 都在圖層的原圖座標上做（摳圖之後、縮放之前），只動列出來的範圍

def region_mask(size, poly, feather=1.0):
    """多邊形 → 0–1 的遮罩（四倍大小畫再縮回來，邊緣平順）"""
    import cv2
    import numpy as np
    big = Image.new("L", (size[0] * 4, size[1] * 4), 0)
    ImageDraw.Draw(big).polygon([(x * 4, y * 4) for x, y in poly], fill=255)
    m = np.asarray(big.resize(size, Image.BOX)).astype(np.float32) / 255
    return cv2.GaussianBlur(m, (0, 0), feather) if feather else m


def smooth_edge(a, mask, sigma=2.0):
    """遮罩邊緣的鋸齒、毛邊：模糊後重新收邊，變成平順的線"""
    import cv2
    import numpy as np
    t = np.clip((cv2.GaussianBlur(a / 255, (0, 0), sigma) - 0.35) / 0.3, 0, 1)
    return a * (1 - mask) + t * t * (3 - 2 * t) * 255 * mask


def draw_curve(rgb, a, pts, width, color):
    """二次曲線描線（四倍大小畫再縮回來）"""
    import numpy as np
    (x0, y0), (x1, y1), (x2, y2) = pts
    t = np.linspace(0, 1, 60)
    xs = (1 - t) ** 2 * x0 + 2 * t * (1 - t) * x1 + t ** 2 * x2
    ys = (1 - t) ** 2 * y0 + 2 * t * (1 - t) * y1 + t ** 2 * y2
    h, w = a.shape
    big = Image.new("L", (w * 4, h * 4), 0)
    ImageDraw.Draw(big).line([(x * 4, y * 4) for x, y in zip(xs, ys)], fill=255, width=round(width * 4), joint="curve")
    m = np.asarray(big.resize((w, h), Image.BOX)).astype(np.float32) / 255
    # 原本透明的地方，底下的顏色是外推出來的 → 顏色直接用描線的
    k = np.where(a > 128, m, (m > 0).astype(np.float32))[..., None]
    return rgb * (1 - k) + np.array(color, np.float32) * k, np.maximum(a, m * 255)


JC_GLINT = (187, 451, 26, -14)  # 白點中心、取樣的位移
JC_BLUE_LINE = [(207, 597), (190, 628), (167, 660), (143, 687), (127, 717), (113, 745)]  # 圖層座標（×1.0974）


def touch_up(char, rgba):
    import cv2
    import numpy as np
    arr = np.asarray(rgba).astype(np.float32)
    rgb, a = arr[..., :3].copy(), arr[..., 3].copy()
    size = rgba.size
    lum = rgb @ np.array([0.299, 0.587, 0.114], np.float32)
    ramp = lambda v, lo, hi: np.clip((v - lo) / (hi - lo), 0, 1)
    mix = lambda base, color, k: base * (1 - k[..., None]) + color * k[..., None]
    if char == "jingcheng":
        # 左下髮尾被重打光畫成灰紫色，像樹枝 → 壓回黑髮的顏色；往下岔出去的兩根去掉
        yy = np.mgrid[0:size[1], 0:size[0]][0].astype(np.float32)
        k = region_mask(size, [(0, 800), (215, 800), (200, 930), (155, 980), (128, 1010), (100, 1026), (0, 1058)], 3) * ramp(yy, 800, 900)
        rgb = mix(rgb, rgb * np.array([0.44, 0.47, 0.56], np.float32), k)
        a *= 1 - region_mask(size, [(60, 994), (74, 992), (100, 1040), (90, 1050), (66, 1020)], 0.8)
        # 最左邊約 20 px 是對齊時補的，髮絲、衣褶的顏色都不連續 → 用右邊的像素拉過去；到 x=70 平順地接回原本的位置
        yy, xx = np.mgrid[0:size[1], 0:size[0]].astype(np.float32)
        src_x = np.where(xx < 70, 23 + 0.343 * xx + 0.00469 * xx ** 2, xx).astype(np.float32)
        wide = cv2.remap(np.dstack([rgb, a]), src_x, yy, cv2.INTER_CUBIC).clip(0, 255)
        t = ramp(yy, 440, 520)
        rgb, a = mix(rgb, wide[..., :3], t), a * (1 - t) + wide[..., 3] * t
        # 頭髮上那顆白色反光在整張圖上像沾到東西 → 用同一束頭髮旁邊的一段蓋掉
        m = np.array([[1, 0, JC_GLINT[2]], [0, 1, JC_GLINT[3]]], np.float32)
        moved = cv2.warpAffine(np.dstack([rgb, a]), m, size, flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)
        d = np.hypot((xx - JC_GLINT[0]) / 15, (yy - JC_GLINT[1]) / 13)
        k = np.clip((1.25 - d) / 0.35, 0, 1)
        rgb, a = mix(rgb, moved[..., :3], k), np.maximum(a, moved[..., 3] * k)
        a = smooth_edge(a, region_mask(size, [(0, 1080), (165, 985), (190, 1005), (0, 1140)], 2), 2.2)
        # 黑髮裡一條藍色的細線，縮小後變成藍色虛線 → 線上偏藍的像素換成附近髮絲的顏色（灰色的髮絲不動）
        line = Image.new("L", size, 0)
        ImageDraw.Draw(line).line([(x / 1.0974, y / 1.0974) for x, y in JC_BLUE_LINE], fill=255, width=9)
        near = cv2.GaussianBlur(np.asarray(line).astype(np.float32) / 255, (0, 0), 1)
        base = cv2.medianBlur(rgb.round().clip(0, 255).astype(np.uint8), 21).astype(np.float32)
        rgb = mix(rgb, base, near * ramp(rgb[..., 2] - rgb[..., 0], 10, 24))
    if char == "ying":
        # 手臂旁的縫：縫留著，旁邊的白塊和半透明碎點補成周圍的布料
        x0, y0, x1, y1 = 188, 742, 240, 862
        box = np.zeros(a.shape, np.uint8)
        box[y0:y1, x0:x1] = 1
        n, lab, st, _ = cv2.connectedComponentsWithStats((a < 128).astype(np.uint8) * box, connectivity=4)
        hole = np.isin(lab, [i for i in range(1, n) if st[i, cv2.CC_STAT_AREA] > 120]).astype(np.uint8)  # 真正的縫，形狀不動
        near = cv2.dilate(hole, np.ones((5, 5), np.uint8))
        bad = (((lum > 194) | (a < 250)) & (box > 0) & (near == 0)).astype(np.uint8)
        bad = cv2.dilate(bad, np.ones((5, 5), np.uint8)) * box * (1 - cv2.dilate(hole, np.ones((3, 3), np.uint8)))
        fixed = cv2.inpaint(rgb.round().clip(0, 255).astype(np.uint8), bad, 5, cv2.INPAINT_TELEA).astype(np.float32)
        rgb = mix(rgb, fixed, np.maximum(bad.astype(np.float32), cv2.GaussianBlur(bad.astype(np.float32), (0, 0), 0.8) * (hole == 0)))
        a = np.where((box > 0) & (near == 0), 255, a)
        # 透出後面的粉色、藍色像兩個破洞（三份報告都有提）；填深色又變成一塊有形狀的灰斑
        # → 整塊補成布料，只留一條把上下接起來的衣褶線，線的右邊有一點柔和的陰影
        patch = cv2.dilate(np.maximum(bad, near), np.ones((5, 5), np.uint8)) * box
        cloth = cv2.inpaint(rgb.round().clip(0, 255).astype(np.uint8), patch, 9, cv2.INPAINT_TELEA)
        cloth = cv2.GaussianBlur(cloth, (0, 0), 3).astype(np.float32)
        rgb = mix(rgb, cloth, cv2.GaussianBlur(patch.astype(np.float32), (0, 0), 1.5))
        a = np.where(box > 0, 255, a)
        fold = region_mask(size, [(210, 742), (219, 768), (217, 795), (210, 830), (198, 856), (197, 825), (203, 800), (201, 772)], 3)
        rgb = rgb * (1 - 0.3 * fold[..., None] * np.array([1, 1, 0.88], np.float32))
        rgb, a = draw_curve(rgb, a, [(209, 742), (199, 774), (204, 803)], 2.0, (74, 74, 90))
        rgb, a = draw_curve(rgb, a, [(204, 802), (200, 826), (196, 854)], 2.0, (74, 74, 90))
    if char == "yiqing":
        hsv = np.asarray(rgba.convert("RGB").convert("HSV")).astype(np.float32)
        a = smooth_edge(a, region_mask(size, [(645, 860), (690, 860), (690, 930), (640, 985), (605, 985)], 3), 2.2)
        # 袖子外緣的橘色細邊（恢復髮色時染到的）→ 換成白袍的描線色
        k = region_mask(size, [(610, 855), (690, 855), (690, 990), (600, 990)], 2) * ramp(rgb[..., 0] - rgb[..., 2], -12, 4)
        rgb = mix(rgb, np.array([92, 100, 130], np.float32), cv2.GaussianBlur(cv2.dilate(k, np.ones((3, 3))), (0, 0), 0.7))
        # 右側頭髮夾著灰橘、橄欖色的髮絲 → 色相統一成橘色，彩度補到跟其他頭髮一樣
        k = region_mask(size, [(498, 150), (575, 150), (575, 400), (478, 400), (488, 335), (510, 288), (512, 250), (500, 215)], 4)
        full = cv2.cvtColor(rgb.round().clip(0, 255).astype(np.uint8), cv2.COLOR_RGB2HSV_FULL).astype(np.float32)
        full[..., 0] = 19 * 256 / 360
        full[..., 2] = np.where(full[..., 1] < 200, full[..., 2] * (1 + 0.14 * ramp(200 - full[..., 1], 0, 80)), full[..., 2])
        full[..., 1] = np.maximum(full[..., 1], 205)
        rgb = mix(rgb, cv2.cvtColor(full.clip(0, 255).astype(np.uint8), cv2.COLOR_HSV2RGB_FULL).astype(np.float32), k)
        # 臉頰旁頭髮的內側是一片平塗的淺橘，下緣破碎帶白邊 → 壓成頭髮內側的陰影色，下緣收平順、描一條線
        inner = [(298, 318), (309, 326), (329, 351), (343, 371), (364, 383), (386, 392), (388, 403), (356, 409), (330, 416), (300, 414), (292, 395), (300, 380)]
        k = region_mask(size, inner, 0.8) * ramp(lum, 112, 150)
        rgb = mix(rgb, np.array([190, 88, 36], np.float32), cv2.GaussianBlur(k, (0, 0), 0.5))
        # 髮絲和內側交界留了一條亮線（抗鋸齒的混色）→ 緊鄰內側的亮像素一起壓暗
        near = cv2.dilate((k > 0.9).astype(np.uint8), np.ones((5, 5), np.uint8)).astype(np.float32) * region_mask(size, inner, 0.8)
        now = rgb @ np.array([0.299, 0.587, 0.114], np.float32)
        rgb = mix(rgb, np.array([176, 78, 32], np.float32), near * ramp(now, 114, 126))
        low = region_mask(size, [(322, 396), (392, 384), (392, 408), (322, 422)], 1.5)
        a = smooth_edge(a, low, 2.0)
        edge = np.clip(1 - cv2.GaussianBlur(a / 255, (0, 0), 1.5), 0, 0.5) * 2 * (a / 255) * low
        rgb = mix(rgb, np.array([140, 58, 26], np.float32), np.clip(edge * 1.2, 0, 0.85))
        # 白袍偏藍偏暗：陰影提亮、減藍，亮部不動
        h, sat, val = hsv[..., 0] * 360 / 255, hsv[..., 1], hsv[..., 2]
        k = ramp(h, 195, 205) * ramp(-h, -290, -270) * ramp(-sat, -125, -95) * ramp(val, 70, 115) * ramp(-lum, -205, -150)
        k[:430] = 0
        k = cv2.GaussianBlur(k.astype(np.float32), (0, 0), 1.0) * 0.9
        rgb = mix(rgb, rgb * np.array([1.23, 1.18, 1.07], np.float32), k)
    if char == "fei":
        # 右手臂外緣的描線有鋸齒
        a = smooth_edge(a, region_mask(size, [(605, 640), (650, 640), (650, 690), (580, 830), (535, 830)], 3), 2.2)
    if char == "zhixun":
        # 右側捲髮尖端一排黑色碎點 → 去掉，補一根平順的髮絲接起來
        a *= 1 - region_mask(size, [(723, 559), (733, 560.5), (744, 565), (742.5, 571), (738, 573), (735, 574), (729, 567), (723, 563)], 0.5)
        rgb, a = draw_curve(rgb, a, [(719, 562), (733, 562), (742, 573)], 2.0, (150, 112, 176))
        # 袖口和口袋之間的黑色碎點
        a *= 1 - region_mask(size, [(618.5, 967.2), (640, 966.5), (630, 976), (626.5, 975)], 0.4)
        # 手臂外側一小撮沒有接到其他頭髮的捲髮
        a *= 1 - region_mask(size, [(672, 722), (715, 722), (715, 756), (685, 756), (679, 747), (674, 739)], 0.5)
        # 頸後、耳朵旁接近黑色的深藍 → 深紫，像頭髮的陰影
        for poly in ([(440, 338), (528, 338), (548, 330), (556, 225), (650, 225), (650, 432), (440, 432)], [(326, 285), (347, 294), (363, 318), (368, 402), (326, 402)]):
            k = region_mask(size, poly, 2) * ramp(-lum, -75, -40)
            rgb = mix(rgb, np.array([66, 48, 92], np.float32) + (rgb - lum[..., None]) * 0.3 + lum[..., None] * 0.3, k)
        # 膠囊片像貼在外面 → 往上移 10 px，下緣插進口袋的布邊後面
        foil = np.zeros(a.shape, np.float32)
        big = Image.new("L", (size[0] * 4, size[1] * 4), 0)
        ImageDraw.Draw(big).rounded_rectangle((539.5 * 4, 548.5 * 4, 580.5 * 4, 595 * 4), radius=14, fill=255)
        foil = np.asarray(big.resize(size, Image.BOX)).astype(np.float32) / 255
        up = 10
        rgb = mix(rgb, np.roll(rgb, -up, axis=0), np.roll(foil, -up, axis=0))
        welt = region_mask(size, [(538.5, 579.5), (560, 582), (581, 581.5), (581.5, 597), (560, 597.5), (538.5, 596)], 0.4)
        cloth = np.median(rgb[584:592, 530:537].reshape(-1, 3), 0)
        side = np.median(rgb[602:612, 574:579].reshape(-1, 3), 0)
        xx = np.mgrid[0:size[1], 0:size[0]][1].astype(np.float32)
        t = ramp(xx, 566, 574)[..., None]
        rgb = mix(rgb, cloth * (1 - t) + side * t, welt)
        rgb, a = draw_curve(rgb, a, [(531, 578.6), (556, 583), (581, 581)], 1.3, (128, 98, 128))
    return Image.fromarray(np.dstack([rgb, a]).round().clip(0, 255).astype(np.uint8), "RGBA")


def cmd_direct_layout(args):
    """每個人的臉對齊舊封面同一個人的臉（中心、寬度），去背後疊在舊封面的乾淨背景上，再跑 cover_qwen 的統一光線。
    直接畫的圖背景是櫻花不是白底，cover_qwen.edge_colors（顏色轉透明）不能用，直接用 bria-rmbg 的柔邊遮罩"""
    from functools import cache
    from rembg import new_session
    session = cache(lambda: new_session("bria-rmbg"))
    ref = cover_qwen.OUT / DIRECT_LAYOUT_REF
    ref_layout = json.loads((ref / "layout.json").read_text(encoding="utf-8"))
    folder = cover_qwen.OUT / ("direct_layout" + (f"_{args.tag}" if args.tag else ""))
    (folder / "layers").mkdir(parents=True, exist_ok=True)
    shutil.copy(ref / "layers" / "bg.png", folder / "layers" / "bg.png")
    clean_bg(folder / "layers" / "bg.png")
    picks = {**DIRECT_PICK, **dict(a.split("=") for a in args.pick)}
    figures = {}
    for char, name in picks.items():
        old = Image.open(ref / "layers" / f"{char}.png").convert("RGBA")
        white = Image.new("RGBA", old.size, (255, 255, 255, 255))
        white.alpha_composite(old)
        ox, oy, ow, oh = cover_qwen.anime_face(white.convert("RGB"))
        if geometry_of(name) == "prep/qwen/zx_capsule_short6_flip" and not (OUT / "direct" / "prep" / "qwen" / "zx_capsule_short6_flip.png").exists():
            make_zx_flip()
        image = Image.open(OUT / "direct" / f"{name}.png").convert("RGB")
        geo_name = geometry_of(name)
        geo = Image.open(OUT / "direct" / f"{geo_name}.png").convert("RGB")
        if name.startswith(("prep/qwen/relight", "prep/qwen/yq_hairedge")):  # 重打光圖（和在它上面局部重畫的）
            image = align_to(image, geo)
            if char in DIRECT_HAIR_COLOR:
                image = restore_hair_color(geo, image, *DIRECT_HAIR_COLOR[char],
                                           inside=fine_matte(image)[1] if DIRECT_MATTE else None)
            if char in DIRECT_HAIR_SAT:
                image = boost_hair_sat(image, **DIRECT_HAIR_SAT[char])
        nx, ny, nw, nh = cover_qwen.anime_face(geo)
        if geo_name.endswith("_flip"):  # 翻轉後偵測框會變（芷薰 262 → 254，放大 3%）→ 用沒翻的臉框，x 鏡像
            nx, ny, nw, nh = cover_qwen.anime_face(Image.open(OUT / "direct" / f"{geometry_of(geo_name[:-len('_flip')])}.png").convert("RGB"))
            nx = geo.width - nx - nw
        s = ow / nw * {**DIRECT_FACE, **args.face}.get(char, 1.0)
        if DIRECT_MATTE:
            rgba, alpha = fine_matte(image)
            rgba = fill_pinholes(rgba, image)
            if name in DIRECT_KEEP_PETAL:
                rgba = keep_petal(rgba, image, *DIRECT_KEEP_PETAL[name])
            alpha = drop_islands(rgba.getchannel("A"))
            if char in DIRECT_DARK_CUT:
                alpha = cut_dark(alpha, image, DIRECT_DARK_CUT[char])
            if geo_name in DIRECT_ERASE_GREEN:  # 緞帶尾巴
                alpha = erase_green(alpha, image, DIRECT_ERASE_GREEN[geo_name])
            if char in DIRECT_TRIM_RIM:  # 白袍在近白的背景上，邊緣抓不準、起毛 → 白袍邊緣柔化收邊，縮放後再描線
                alpha = trim_gray_rim(alpha, image, cut=False)
            rgba.putalpha(alpha)
            rgba = touch_up(char, rgba)
        else:
            rgba, alpha = legacy_mask(image, geo, geo_name, name, char, session)
        rgba = rgba.resize((round(image.width * s), round(image.height * s)), Image.LANCZOS)
        if char in DIRECT_EXTEND:
            strip, extra = DIRECT_EXTEND[char]
            longer = Image.new("RGBA", (rgba.width, rgba.height + extra))
            longer.paste(rgba, (0, 0))
            longer.paste(rgba.crop((0, rgba.height - strip, rgba.width, rgba.height)).resize((rgba.width, strip + extra), Image.LANCZOS),
                         (0, rgba.height - strip))
            rgba = longer
        if char in DIRECT_COAT_TARGET_SKIP:
            pass
        else:
            rgba = coat_balance(rgba)
        if (DIRECT_MATTE or name.startswith("prep/qwen/relight")) and char in DIRECT_TRIM_RIM:
            rgba = coat_outline(rgba)
        rgba.save(folder / "layers" / f"{char}.png")
        px, py = ref_layout["figures"][char]["pos"]
        # 舊臉中心（畫布座標）= 新臉中心 × s + 新圖層左上角
        dx, dy = DIRECT_SHIFT.get(char, (0, 0))
        pos = [round(px + ox + ow / 2 - (nx + nw / 2) * s) + dx + DIRECT_ALL_SHIFT[0],
               round(py + oy + oh / 2 - (ny + nh / 2) * s) + dy + DIRECT_ALL_SHIFT[1]]
        figures[char] = {"src": name, "pos": pos, "size": list(rgba.size)}
        print(f"{char}：臉寬 {nw} → {ow}（×{s:.2f}），位置 {pos}", flush=True)
    (folder / "layout.json").write_text(json.dumps({**ref_layout, "figures": figures}, ensure_ascii=False, indent=1),
                                        encoding="utf-8")
    cover_qwen.cmd_unify(argparse.Namespace(layout=folder.name, variants=DIRECT_UNIFY))
    Image.open(folder / "unify" / f"{DIRECT_UNIFY}.png").convert("RGB").resize((1920, 1080), Image.LANCZOS).save(OUT / f"{folder.name}.png")
    print(f"排版：{OUT / f'{folder.name}.png'}", flush=True)


def legacy_mask(image, geo, geo_name, name, char, session):
    """12/21 以前的做法：沿用原圖的 bria 遮罩，再用規則挖洞、補色（DIRECT_MATTE = False 時用）"""
    if True:
        rgba = image.convert("RGBA")
        alpha = cover_qwen.figure_mask(geo, session)
        flip = geo_name.endswith("_flip")
        if flip:  # 左右翻轉的圖：遮罩用沒翻的那張（調過的）翻過去
            unflipped = Image.open(OUT / "direct" / f"{geometry_of(geo_name[:-len('_flip')])}.png").convert("RGB")
            alpha = cover_qwen.figure_mask(unflipped, session).transpose(Image.FLIP_LEFT_RIGHT)
        if image is not geo and name.startswith("prep/qwen/relight"):
            # 12/18 Roger：以晴右側頭髮變透明。原圖髮絲間有縫，遮罩挖了細黑線；重打光把那裡畫成實心頭髮，被挖空後透出背景。
            # 重打光圖自己的遮罩只取有把握的部分補進來（低信心的值是背景殘留，例如靜澄的半透明框）
            import numpy as np
            own = np.asarray(cover_qwen.figure_mask(image, session)).astype(np.float32)
            own = np.where(own > 200, own, 0)
            alpha = Image.fromarray(np.maximum(np.asarray(alpha).astype(np.float32), own).astype(np.uint8))
        alpha = guided_alpha(alpha, image)
        enclosed = None
        if char == "zhixun" and flip:
            enclosed = enclosed_dark(alpha, image, ZX_ENCLOSED["box"], ZX_ENCLOSED["protect"])
        if char in DIRECT_DARK_HOLES:
            import cv2
            import numpy as np
            a = np.asarray(alpha).astype(np.float32)
            val = np.asarray(image.convert("HSV"))[..., 2].astype(np.float32)
            for (x0, y0, x1, y1), limit in DIRECT_DARK_HOLES[char]:
                if flip:
                    x0, x1 = image.width - x1, image.width - x0
                # 越暗越透明（硬挖洞的話馬尾邊緣會變成鋸齒、點狀的殘線），再羽化 1 px
                keep = np.clip((val[y0:y1, x0:x1] - limit * 0.6) / (limit * 0.6), 0, 1)
                keep = cv2.GaussianBlur(keep, (3, 3), 0)
                for kx0, ky0, kx1, ky1 in DIRECT_DARK_KEEP.get(char, []):
                    if flip:
                        kx0, kx1 = image.width - kx1, image.width - kx0
                    keep[max(ky0 - y0, 0):max(ky1 - y0, 0), max(kx0 - x0, 0):max(kx1 - x0, 0)] = 1
                a[y0:y1, x0:x1] *= keep
            alpha = Image.fromarray(a.round().clip(0, 255).astype(np.uint8))
        key_region = None
        if name.startswith("prep/qwen/relight") and char in DIRECT_HAIR_KEY:
            rgba, alpha, key_region = hair_key(rgba, alpha, image, **DIRECT_HAIR_KEY[char])
        elif geo_name in DIRECT_LIGHT_HOLES:
            import cv2
            import numpy as np
            a = np.asarray(alpha).astype(np.float32)
            hsv = np.asarray(image.convert("HSV")).astype(np.float32)
            val, sat = hsv[..., 2], hsv[..., 1]
            for polygon, limit in DIRECT_LIGHT_HOLES[geo_name]:
                region = Image.new("L", image.size, 0)
                ImageDraw.Draw(region).polygon(polygon, fill=1)
                if name.startswith("prep/qwen/relight"):
                    # 12/18 Roger：靜澄的頭髮壞了。重打光把左上的髮絲照成米色高光，原本的門檻（亮度 >160、彩度 <90）連它們一起挖掉。
                    # 重打光圖的背景是近純白（亮度 ≥250、彩度 ≤3），只挖這種；被頭髮包住的小白點（髮上的亮點）不挖
                    light = np.clip((val - 235) / 15, 0, 1) * np.clip((25 - sat) / 10, 0, 1) * np.asarray(region)
                    n, labels, stats, _ = cv2.connectedComponentsWithStats((light > 0.5).astype(np.uint8), connectivity=8)
                    light[np.isin(labels, [i for i in range(1, n) if stats[i, cv2.CC_STAT_AREA] < 300])] = 0
                else:
                    light = np.clip((val - limit) / 30, 0, 1) * np.clip((90 - sat) / 30, 0, 1) * np.asarray(region)
                a *= cv2.GaussianBlur(1 - light, (3, 3), 0)
            alpha = Image.fromarray(a.round().clip(0, 255).astype(np.uint8))
        alpha = drop_islands(alpha)
        if geo_name in DIRECT_ERASE_GREEN:  # 緞帶尾巴
            alpha = erase_green(alpha, image, DIRECT_ERASE_GREEN[geo_name])
        if geo_name in DIRECT_FILL_GAPS:  # 衣縫
            if name.startswith("prep/qwen/relight"):
                rgba, alpha = key_gaps(rgba, alpha, image, DIRECT_FILL_GAPS[geo_name])
            else:
                rgba, alpha = fill_gaps(rgba, alpha, DIRECT_FILL_GAPS[geo_name])
        if enclosed is not None:
            rgba, alpha = fill_shade(rgba, alpha, image, enclosed, ZX_ENCLOSED["shade"])
        if name.startswith("prep/qwen/relight") and char in DIRECT_TRIM_RIM:  # 刪緞帶之後做，切邊也會被柔化
            alpha = trim_gray_rim(alpha, image, cut=False)
        rgba.putalpha(alpha)
        rgba = defringe(rgba, alpha, key_region)
    return rgba, alpha


# ---- 方向 2 的放大：Real-ESRGAN（ncnn-vulkan 執行檔，這台 -g 0 = 3070） ----
# 人物用 anime 模型（線條乾淨），背景用 x4plus（anime 會把失焦的櫻花做成硬邊色塊），照圖層的透明度混合。
# 輸入用統一光線後的 2688 寬原圖，放大 4 倍再縮到 1920；先縮成 1920 再放大的話，櫻花邊緣會長出白色硬邊（12/23 比較過）
ESRGAN = Path("C:/Tools/realesrgan/realesrgan-ncnn-vulkan.exe")


def cmd_direct_portrait(args):
    """手機版（1080×2340）：用電腦版修好的圖層重新排兩排。12/23
    新的圖只畫到大腿，不能像舊手機版站在草地上 → 半身構圖，下緣用淡粉色的霧淡出（cmd_final --mobile），「開始」落在那裡。
    畫布是成品的 PORTRAIT_UP 倍，圖層不用縮小，陰影、輪廓光的參數也跟電腦版一致；最後和放大一起縮回 1080"""
    import numpy as np
    src = cover_qwen.OUT / f"direct_layout_{args.tag}"
    folder = cover_qwen.OUT / f"direct_portrait_{args.tag}"
    (folder / "layers").mkdir(parents=True, exist_ok=True)
    W, H = (round(v * PORTRAIT_UP) for v in cover_qwen.PORTRAIT_SIZE)
    bg = Image.open(src / "layers" / "bg.png").convert("RGB")
    bg = bg.resize((round(bg.width * H / bg.height), H), Image.LANCZOS)
    x0 = round(bg.width * PORTRAIT_BG_X - W / 2)
    bg = np.asarray(bg.crop((x0, 0, x0 + W, H))).astype(np.float32)
    # 背景下半部（黃色草地、地磚）先化成霧，不然人物淡出的地方會透出黃色
    t = np.clip((np.arange(H, dtype=np.float32) / PORTRAIT_UP - 1480) / 340, 0, 1)
    k = (t * t * (3 - 2 * t) * 0.92)[:, None, None]
    bg = bg * (1 - k) + np.array(PORTRAIT_HAZE[3]) * k
    Image.fromarray(bg.round().astype(np.uint8)).save(folder / "layers" / "bg.png")
    figures = {}
    for char, (fx, fy) in PORTRAIT_FACE_AT.items():
        layer = Image.open(src / "layers" / f"{char}.png").convert("RGBA")
        cx, cy = PORTRAIT_FACE_IN[char]
        layer = portrait_fix(char, layer)
        k = PORTRAIT_SCALE * PORTRAIT_UP
        layer = layer.resize((round(layer.width * k), round(layer.height * k)), Image.LANCZOS)
        pos = [round(fx * PORTRAIT_UP - cx * k), round(fy * PORTRAIT_UP - cy * k)]
        if char in PORTRAIT_ORDER[:2]:
            y = (np.arange(layer.height, dtype=np.float32)[:, None] + pos[1]) / PORTRAIT_UP
            lo, hi = PORTRAIT_FADE_BACK
            t = np.clip((hi - y) / (hi - lo), 0, 1)
            alpha = np.asarray(layer.getchannel("A")).astype(np.float32) * t * t * (3 - 2 * t)
            layer.putalpha(Image.fromarray(alpha.round().astype(np.uint8)))
        layer.save(folder / "layers" / f"{char}.png")
        figures[char] = {"pos": pos, "size": list(layer.size)}
        print(f"{char}：下緣 y={(figures[char]['pos'][1] + layer.height) / PORTRAIT_UP:.0f}", flush=True)
    (folder / "layout.json").write_text(json.dumps({"order": PORTRAIT_ORDER, "figures": figures}, ensure_ascii=False, indent=1),
                                        encoding="utf-8")
    cover_qwen.cmd_unify(argparse.Namespace(layout=folder.name, variants=DIRECT_UNIFY))


PORTRAIT_UP = 1.25
PORTRAIT_SCALE = 0.8  # 電腦版圖層（2688 寬）→ 1080 寬的手機版
PORTRAIT_BG_X = 0.45
PORTRAIT_FACE_IN = {"jingcheng": (503, 324), "ying": (443, 312), "yiqing": (544, 392), "fei": (484, 363), "zhixun": (597, 387)}  # 圖層裡的臉中心
PORTRAIT_FACE_AT = {"zhixun": (735, 825), "jingcheng": (345, 850), "ying": (215, 1240), "fei": (850, 1215), "yiqing": (540, 1185)}  # 1080×2340
PORTRAIT_ORDER = ["zhixun", "jingcheng", "ying", "fei", "yiqing"]  # 後 → 前
# 後排往下淡掉的範圍（1080×2340 的 y），淡在被前排擋住的地方，不然芷薰的白袍會從顏緋手臂後面露出一截。
# 前排不各自淡出：半透明的人疊在一起會互相透出來 → 最後整張一起蓋上霧
PORTRAIT_FADE_BACK = (1600, 1690)
PORTRAIT_HAZE = (1760, 2085, 1.0, (253, 233, 240))  # 淡粉色的霧：開始、最濃的 y，最濃的不透明度，顏色


def portrait_fix(char, layer):
    """手機版換了站位，露出來的地方跟電腦版不同。座標是電腦版圖層的座標"""
    import cv2
    import numpy as np
    arr = np.asarray(layer).astype(np.float32)
    rgb, a = arr[..., :3], arr[..., 3]
    h, w = a.shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    if char == "jingcheng":
        # 書和手只從葉縈、以晴之間露出一小塊，像多一塊皮膚（10/25 Roger 也決定手機版拿掉書）→ 毛衣往下延伸
        t = np.clip((yy - 640) / 360, 0, 1)[..., None]
        cloth = np.array([70, 105, 164], np.float32) * (1 - t) + np.array([33, 52, 108], np.float32) * t
        folds = Image.new("L", (w, h), 0)
        draw = ImageDraw.Draw(folds)
        for x0, y0, x1, y1, width in ((470, 742, 640, 800, 7), (500, 806, 700, 842, 9), (470, 885, 650, 905, 6), (520, 960, 700, 940, 9)):
            draw.line([(x0 + (x1 - x0) * v, y0 + (y1 - y0) * v ** 1.7) for v in np.linspace(0, 1, 24)], fill=255, width=width, joint="curve")
        shade = np.asarray(folds).astype(np.float32) / 255
        shade = np.maximum(cv2.GaussianBlur(shade, (0, 0), 2), cv2.GaussianBlur(shade, (0, 0), 9) * 1.3).clip(0, 1)
        cloth = cloth * (1 - 0.3 * shade[..., None])
        k = region_mask((w, h), [(478, 640), (650, 640), (668, 720), (800, 900), (800, 1200), (420, 1200), (430, 900), (482, 720)], 1.2)
        k = (k * np.clip((yy - 650) / 50, 0, 1))[..., None]
        rgb = rgb * (1 - k) + cloth * k
    under = {"yiqing": ([(700, 1020), (790, 1020), (790, 1150), (700, 1150)], (58, 62, 86)),  # 手臂和身體之間的縫，後面換了人，會露出碎塊
             "zhixun": ([(844, 484), (878, 484), (878, 560), (852, 560)], (84, 68, 122))}.get(char)  # 捲髮裡半透明的洞，淺色背景上像白煙
    if under:
        k = region_mask((w, h), under[0], 1) * (1 - a / 255)
        rgb = (rgb * a[..., None] + np.array(under[1], np.float32) * k[..., None] * 255) / np.maximum(a + k * 255, 1)[..., None]
        a = a + k * 255
    return Image.fromarray(np.dstack([rgb, a]).round().clip(0, 255).astype(np.uint8), "RGBA")


def draw_petals(image):
    """下緣的霧上飄幾片花瓣，不然整片是空的。種子固定，重跑一樣"""
    import numpy as np
    from PIL import ImageFilter
    rng = np.random.default_rng(7)
    out = image.convert("RGBA")
    for x, y, size, blur in PORTRAIT_PETALS:
        r, z = size * 4, 4
        tile = Image.new("L", (r * 2, r * 2), 0)
        v = np.linspace(0, np.pi, 40)
        side = np.sin(v) ** 0.8 * r * 0.42
        ys = r * 0.2 + v / np.pi * r * 1.6
        pts = [(r + d, q) for d, q in zip(side, ys)] + [(r - d, q) for d, q in zip(side[::-1], ys[::-1])]
        ImageDraw.Draw(tile).polygon(pts, fill=255)
        ImageDraw.Draw(tile).polygon([(r - r * 0.14, 0), (r + r * 0.14, 0), (r, r * 0.45)], fill=0)  # 花瓣尖端的缺口
        g = np.linspace(0, 1, r * 2)[:, None, None]
        color = np.array([255, 250, 252]) * (1 - g) + np.array([246, 158, 190]) * g
        petal = Image.fromarray(np.broadcast_to(color, (r * 2, r * 2, 3)).round().astype(np.uint8)).convert("RGBA")
        petal.putalpha(tile)
        petal = petal.resize((r * 2, max(8, round(r * 2 * rng.uniform(0.55, 1)))), Image.LANCZOS).rotate(rng.uniform(0, 360), expand=True, resample=Image.BICUBIC,
                                                                                  fillcolor=(250, 204, 220, 0))
        petal = petal.resize((petal.width // z, petal.height // z), Image.LANCZOS)
        # 顏色和透明度分開模糊，透明的地方填花瓣色，不然邊緣會混到黑色、出現一圈灰
        color = Image.new("RGB", (petal.width + 24, petal.height + 24), (250, 204, 220))
        color.paste(petal.convert("RGB"), (12, 12), petal.getchannel("A").point(lambda v: 255 if v > 200 else 0))
        alpha = Image.new("L", color.size, 0)
        alpha.paste(petal.getchannel("A"), (12, 12))
        pad = color.filter(ImageFilter.GaussianBlur(blur)).convert("RGBA")
        pad.putalpha(alpha.filter(ImageFilter.GaussianBlur(blur)))
        out.alpha_composite(pad, (max(0, x - pad.width // 2), y - pad.height // 2))
    return out.convert("RGB")


# x、y、大小、模糊；「開始」的字大約在 y 1500–1700（小手機）到 2130–2200（長手機）的正中間，花瓣避開中間
PORTRAIT_PETALS = [(96, 1905, 21, 0.8), (1002, 1950, 24, 0.8), (212, 2030, 15, 1.2), (846, 2062, 17, 1), (56, 2120, 27, 2.2), (318, 2150, 13, 0.7),
                   (1022, 2176, 19, 0.8), (782, 2236, 23, 1.6), (164, 2250, 20, 0.8), (470, 2290, 16, 1), (930, 2300, 28, 2.6), (640, 2050, 11, 0.9)]


def cmd_direct_esrgan(args):
    import subprocess
    import numpy as np
    Image.MAX_IMAGE_PIXELS = None
    kind = "portrait" if args.portrait else "layout"
    final = cover_qwen.PORTRAIT_SIZE if args.portrait else cover_qwen.FINAL
    layout = cover_qwen.OUT / f"direct_{kind}_{args.tag}"
    folder = OUT / f"esrgan_{kind}_{args.tag}"
    folder.mkdir(exist_ok=True)
    src = layout / "unify" / f"{DIRECT_UNIFY}.png"
    size = Image.open(src).size
    figures = json.loads((layout / "layout.json").read_text(encoding="utf-8"))["figures"]
    mask = np.zeros((size[1], size[0]), np.uint8)
    for char, v in figures.items():
        full = Image.new("L", size, 0)
        full.paste(Image.open(layout / "layers" / f"{char}.png").getchannel("A"), tuple(v["pos"]))
        mask = np.maximum(mask, np.asarray(full))
    out = {}
    for model in ("realesrgan-x4plus-anime", "realesrgan-x4plus"):
        path = folder / f"{model}.png"
        subprocess.run([str(ESRGAN), "-i", str(src), "-o", str(path), "-n", model, "-g", "0", "-t", "128"],
                       check=True, capture_output=True)
        out[model] = Image.open(path).convert("RGB").resize(final, Image.LANCZOS)
    # 外擴 2 px、模糊 2 px，人物和背景的交界沒有白邊
    m = Image.fromarray(mask).resize(final, Image.LANCZOS).filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(2))
    path = OUT / f"direct_{kind}_{args.tag}_esrgan.png"
    Image.composite(out["realesrgan-x4plus-anime"], out["realesrgan-x4plus"], m).save(path)
    print(f"放大：{path}", flush=True)


# ---- 步驟 5：調色、Logo、輸出 ----
# 11/19 Roger 從三種調色挑 g1（彩度 ×1.12、對比 ×1.05）：重畫後比 10/22 的舊封面淡，g2（×1.22、×1.08）橘紅太搶
GRADE = (1.12, 1.05)


def cmd_final(args):
    import numpy as np
    from PIL import ImageEnhance
    src = Path(args.image)
    size = cover_qwen.PORTRAIT_SIZE if args.mobile else cover_qwen.FINAL
    image = Image.open(src).convert("RGB").resize(size, Image.LANCZOS)
    image = ImageEnhance.Contrast(ImageEnhance.Color(image).enhance(GRADE[0])).enhance(GRADE[1])
    if args.mobile:
        y0, y1, top, color = PORTRAIT_HAZE
        t = np.clip((np.arange(size[1], dtype=np.float32) - y0) / (y1 - y0), 0, 1)
        k = (t * t * (3 - 2 * t) * top)[:, None, None]
        image = draw_petals(Image.fromarray((np.asarray(image) * (1 - k) + np.array(color) * k).round().astype(np.uint8)))
    image = image.convert("RGBA")
    logo = Image.open(cover_qwen.LOGO).convert("RGBA")
    if args.mobile:
        w, y = round(size[0] * cover_qwen.LOGO_MOBILE[0]), cover_qwen.LOGO_MOBILE[1]
    else:
        width, anchor, margin = cover_qwen.LOGO_LAYOUTS[cover_qwen.LOGO_PICK]
        w = round(size[0] * width)
        y = size[1] - round(logo.height * w / logo.width) - round(size[1] * margin)
    logo = logo.resize((w, round(logo.height * w / logo.width)), Image.LANCZOS)
    image.alpha_composite(logo, ((size[0] - w) // 2, y))
    image = image.convert("RGB")
    if args.mobile:
        image.save(OUT / "cover-mobile.png")
        image.save(OUT / "cover-mobile.webp", "WEBP", quality=86, method=6)
        names = ("cover-mobile.webp",)
    else:
        image.save(OUT / "cover.png")
        image.save(OUT / "cover.webp", "WEBP", quality=88, method=6)
        image.resize((1200, 675), Image.LANCZOS).save(OUT / "cover-og.jpg", "JPEG", quality=88, optimize=True, progressive=True)
        names = ("cover.webp", "cover-og.jpg")
    for name in names:
        print(f"{OUT / name}（{(OUT / name).stat().st_size // 1024} KB）", flush=True)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("closer")
    p.add_argument("--scale", type=float, nargs="+", default=[1.15, 1.25])
    p.add_argument("--squeeze", type=float, default=0.95, help="水平位置往中間收的比例")
    p.add_argument("--lift", type=int, default=0, help="整排上下移動（px，負的往上）")
    p.add_argument("--shift", nargs="*", default=[], help="個別微調，角色=dx,dy（畫布 px）")
    p.add_argument("--tag", help="輸出檔名後綴")
    p.add_argument("--layer", nargs="*", default=[], help="換掉的圖層，角色=repo 裡的相對路徑")
    p = sub.add_parser("restyle")
    p.add_argument("layout", help="art/bakeoff/cover/qwen/ 底下 closer 做出來的資料夾，例如 closer_s1.3_adj")
    p.add_argument("--strength", type=float, nargs="+", default=[0.45, 0.55, 0.65])
    p.add_argument("--control", type=float, nargs="+", default=[0.7], help="ControlNet 的強度")
    p.add_argument("--seeds", default="1-2")
    p.add_argument("--size", help="寬x高，預設 RESTYLE_SIZE；手機版（1080×2340）用 832x1800")
    p.add_argument("--shot", default="cowboy shot")
    p.add_argument("--variant", default="c", help="unify 的哪一組光線（cover_qwen.UNIFY）")
    p.add_argument("--lit", action="store_true", help="提示詞換成逆光、鮮豔（RESTYLE_LIT）")
    p = sub.add_parser("book")
    p.add_argument("--seeds", default="1-4")
    p = sub.add_parser("book-apply")
    p.add_argument("seed")
    p = sub.add_parser("hand")
    p.add_argument("--book", default="4", help="書用哪個 seed 的圖層")
    p.add_argument("--seeds", default="1-4")
    p.add_argument("--lightning", type=int, default=8, choices=[0, 4, 8])
    p = sub.add_parser("hand-apply")
    p.add_argument("seed")
    p.add_argument("--book", default="4")
    p = sub.add_parser("final")
    p.add_argument("image")
    p.add_argument("--mobile", action="store_true", help="手機版：1080×2340、下緣加霧、Logo 在上方")
    p = sub.add_parser("recolor")
    p.add_argument("image")
    p.add_argument("--weight", type=float, default=1.0, help="顏色用原圖的比例")
    p.add_argument("--blur", type=float, default=1.0)
    p = sub.add_parser("upscale")
    p.add_argument("image")
    p.add_argument("--strength", type=float, default=0.3)
    p.add_argument("--seed", type=int, default=1)
    for name in ("faces", "faces-apply"):
        p = sub.add_parser(name)
        p.add_argument("image")
        p.add_argument("--strength", type=float, default=0.35)
        p.add_argument("--pad", type=int, default=96)
        if name == "faces":
            p.add_argument("--box", nargs="+", required=True, help="角色=x,y,w,h")
            p.add_argument("--seeds", default="1-3")
        else:
            p.add_argument("--pick", nargs="+", required=True, help="角色=x,y,w,h:seed")
    p = sub.add_parser("detail")
    p.add_argument("image", help="逐臉修完的放大圖")
    p.add_argument("--layout", default="closer_s1.3_fix_z140_h3", help="art/bakeoff/cover/qwen/ 底下的排版（細節從這裡裁）")
    p.add_argument("--names", nargs="*", help="DETAIL 的哪幾塊，預設全部")
    p.add_argument("--strength", type=float, nargs="+", default=[0.35, 0.45])
    p.add_argument("--control", type=float, default=0.8)
    p.add_argument("--seeds", default="1-2")
    p = sub.add_parser("figure")
    p.add_argument("image", help="細節修完的放大圖（_detail.png）")
    p.add_argument("--chars", nargs="+", default=["jingcheng", "yiqing"])
    p.add_argument("--height", type=int, default=1536)
    p.add_argument("--strength", type=float, nargs="+", default=[0.45, 0.55])
    p.add_argument("--control", type=float, nargs="+", default=[0.35, 0.5])
    p.add_argument("--seed", type=int, default=1)
    p = sub.add_parser("direct")
    p.add_argument("--chars", nargs="+", default=["yiqing"])
    p.add_argument("--seeds", default="1-8")
    p = sub.add_parser("direct-fix")
    p.add_argument("image", help="direct 資料夾裡的檔名，例如 yiqing_7")
    p.add_argument("--names", nargs="*")
    p.add_argument("--strength", type=float, nargs="+", default=[0.6, 0.8])
    p.add_argument("--seeds", default="1-4")
    p = sub.add_parser("direct-qwen")
    p.add_argument("names", nargs="+", help="steth 或 QWEN_EDITS 的名稱")
    p.add_argument("--seeds", default="1-4")
    p = sub.add_parser("direct-prep")
    p = sub.add_parser("direct-esrgan")
    p.add_argument("--tag", required=True, help="direct-layout 的 tag")
    p.add_argument("--portrait", action="store_true", help="放大手機版（先跑 direct-portrait）")
    p = sub.add_parser("direct-portrait")
    p.add_argument("--tag", required=True, help="用哪一次 direct-layout 的圖層")
    p = sub.add_parser("direct-layout")
    p.add_argument("--pick", nargs="*", default=[], help="換掉 DIRECT_PICK 的某個人，角色=direct 底下的路徑")
    p.add_argument("--face", nargs="*", default=[], help="臉的大小微調，角色=倍率")
    p.add_argument("--tag")
    p = sub.add_parser("hand-ref")
    p.add_argument("--seeds", default="1-12")
    p = sub.add_parser("model-test")
    p.add_argument("image", help="細節修完的放大圖（_detail.png），用它的 _figure 資料夾裡的以晴裁圖")
    p.add_argument("--models", nargs="+", default=["noobai", "wai", "animagine"])
    p.add_argument("--seeds", default="1-2")
    p = sub.add_parser("detail-apply")
    p.add_argument("image")
    p.add_argument("--pick", nargs="+", required=True, help="名稱=s強度_seed")
    args = ap.parse_args()
    if args.cmd == "direct-layout":
        args.face = {k: float(v) for k, v in (a.split("=") for a in args.face)}
    if args.cmd == "model-test":  # 各模型的 i2i 組合（強度, ControlNet）；Animagine 的 0.55 實驗 A 已經有了
        # Animagine 也重跑 0.55：實驗 A 第一輪的提示詞超過 75 個 token、品質 tag 被丟掉，不能直接拿來比
        args.i2i = {"noobai": [(0.55, 0.5), (0.7, 0.4)], "wai": [(0.55, 0.5), (0.7, 0.4)], "animagine": [(0.55, 0.5), (0.7, 0.4)]}
    {"direct": cmd_direct, "direct-prep": cmd_direct_prep, "direct-fix": cmd_direct_fix, "direct-qwen": cmd_direct_qwen, "hand-ref": cmd_hand_ref, "direct-layout": cmd_direct_layout, "direct-esrgan": cmd_direct_esrgan, "direct-portrait": cmd_direct_portrait, "model-test": cmd_model_test, "detail": cmd_detail, "detail-apply": cmd_detail_apply, "figure": cmd_figure, "closer": cmd_closer, "book": cmd_book, "book-apply": cmd_book_apply, "hand": cmd_hand, "hand-apply": cmd_hand_apply, "restyle": cmd_restyle,
     "final": cmd_final, "recolor": cmd_recolor, "upscale": cmd_upscale, "faces": cmd_faces, "faces-apply": cmd_faces_apply}[args.cmd](args)


if __name__ == "__main__":
    main()
