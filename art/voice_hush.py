# 停頓、句首、句尾裡不是說話的聲音（吸氣、「噗」一下、多出來的半個音）改成安靜（12/25）
#
#   .venv-tts/Scripts/python.exe -X utf8 art/voice_hush.py <角色> <設定>    # 列出每句選中的那次清掉哪些、哪些分不清楚
# voice_line_pick.py 的 choose()、render() 寫 final/ 之前會先呼叫 hush()，原始錄音不動。
#
# Roger 聽夏以晴：「最後面有雜音」「看正解後面有雜音才接下一句」。這個模型的停頓是完全靜音，中間突然冒出一小段吸氣或雜音就特別明顯，
# 五個人 572 句裡有 187 句是這樣。以前只量停頓多長，沒看裡面有沒有聲音。
# 他標的句尾雜音比說話小 15–26 dB，小 34 dB 以上的沒有標；這裡不管大小聲全部清掉。
# 不能只看音量：很短的字（「哇！」「嗯，」）對齊有時會算進停頓，所以有音高（念了母音）的都留著；和說話一樣大聲的（沈靜澄句尾沙啞的「得」「吧」）也不清，列出來人工看。
import json
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

HOP = 0.005       # 每 5 毫秒量一次音量
SPLIT = 5         # 安靜滿幾格（25 毫秒）才算分開的兩段。字裡面的塞音停頓比較短，不會被切開
SILENT, DIP = -60, -45  # 比說話小這麼多 dB 算安靜；字尾掉到 DIP 以下滿 SPLIT 格又冒出來的是另一個聲音（沙啞的字尾一下一下的，中間只安靜 10 毫秒左右）
ABOVE = 14        # 有底噪的聲音（葉縈、溫芷薰）：比底噪大聲這麼多 dB 才算
VOICED = 0.04     # 有音高的部分不到這麼多秒，就不是念字
SPEECH = -12      # 比這大聲、又不是一瞬間的，一定要人工看過才清
MID = -20         # 兩句之間的吸氣比這小聲；更大聲的是拉長的尾音（顏緋「欸～」）
BLIP, TAIL = 0.08, 0.12  # 前後都安靜、又短到不可能是一個字的，有音高也清掉；句尾多出來的半個音放寬一點
FADE = 0.005
EVEN = 12         # 拿來填補的底噪，最大聲和最小聲差不到這麼多 dB


def levels(y, sr):
    """每格比說話小幾 dB（說話：第 90 百分位）"""
    n = int(HOP * sr)
    r = np.sqrt((y[:len(y) // n * n].reshape(-1, n) ** 2).mean(1))
    return 20 * np.log10(np.maximum(r, 1e-7) / max(np.percentile(r, 90), 1e-7))


def pitched(y, sr, db):
    """每格有沒有音高：40 毫秒窗的正規化自相關，75–600 Hz 的諧噪比超過 3 dB（沈靜澄句尾會低到 100 Hz 以下）"""
    n, h = int(0.04 * sr), int(HOP * sr)
    pad = np.concatenate([np.zeros(n // 2, np.float32), y, np.zeros(n, np.float32)])
    w = np.hanning(n)
    own = np.fft.irfft(np.abs(np.fft.rfft(w, 2 * n)) ** 2)[:n]
    lo, hi = int(sr / 600), int(sr / 75)
    out = np.zeros(len(db), bool)
    for i in np.nonzero(db > -28)[0]:
        x = pad[i * h + h // 2:i * h + h // 2 + n] * w
        ac = np.fft.irfft(np.abs(np.fft.rfft(x, 2 * n)) ** 2)[:n]
        out[i] = (ac[lo:hi] / own[lo:hi]).max() * own[0] / max(ac[0], 1e-12) > 2 / 3  # r/(1-r) = 2 是 3 dB
    return out


def dips(db):
    """安靜滿 SPLIT 格的地方"""
    out = np.zeros(len(db), bool)
    for a, b in segments(db < DIP, 1):
        out[a:b] = b - a >= SPLIT
    return out


def segments(on, split=SPLIT):
    """有聲音的每一段 [開始, 結束)（格），中間斷掉不到 split 格的併在一起"""
    at = np.nonzero(on)[0]
    if not len(at):
        return []
    cut = np.nonzero(np.diff(at) > split)[0]
    return list(zip(np.r_[at[0], at[cut + 1]], np.r_[at[cut], at[-1]] + 1))


def noises(y, sr, t):
    """([要清掉的 (開始, 結束, 最大幾 dB)], [分不清楚的])，單位秒。t 是 check.json 的結果：
    gaps 是停頓的位置，停頓以外比較大聲的不清（「下次」「是」這種字常常沒有音高，前後又剛好是塞音的停頓）；english 是英文段，字尾的 ch、s 也沒有音高"""
    db = levels(y, sr)
    quiet = min(max(np.percentile(db, 5) + ABOVE, SILENT), DIP + 6)
    segs = segments(db > quiet)
    voice, low = pitched(y, sr, db), dips(db)
    words = [(a - 0.05, a + d + 0.15) for _, d, _, a in t.get('english', [])]
    rests = [(g['at'] - 0.05, g['at'] + g['secs'] + 0.05) for g in t['gaps']]
    clear, unsure = [], []

    def add(a, b, to=clear):
        if (db[a:b] > SPEECH).sum() * HOP > 0.03 and (b - a) * HOP >= TAIL:
            to = unsure
        to.append((round(float(a * HOP), 3), round(float(b * HOP), 3), round(float(db[a:b].max()), 1)))

    spoken = [k for k, (a, b) in enumerate(segs) if voice[a:b].sum() * HOP >= VOICED]
    for k, (a, b) in enumerate(segs):
        size = (b - a) * HOP
        before = (a - segs[k - 1][1]) * HOP if k else 1.0
        after = (segs[k + 1][0] - b) * HOP if k + 1 < len(segs) else 1.0
        last = bool(spoken) and k == spoken[-1] and k > 0 and size < TAIL and before > 0.15  # 句尾多出來的半個音
        blip = size < BLIP and min(before, after) >= 0.05
        if k in spoken and not last and not blip:
            # 字的前後連著的雜音：離開母音以後掉到 DIP 以下、又大聲起來的部分
            on = np.nonzero(voice[a:b])[0] + a
            end = on[-1] + np.nonzero(low[on[-1]:b])[0]
            if len(end) and db[end[0]:b].max() > max(quiet, DIP + 5) and not any(s <= on[-1] * HOP <= e for s, e in words):
                add(end[0], b)
            start = a + np.nonzero(low[a:on[0]])[0]
            if len(start) and db[a:start[-1] + 1].max() > max(quiet, DIP + 5):
                add(a, start[-1] + 1)
            # 兩句之間吸一口氣：前後都掉到 DIP 以下、但沒有安靜到分成兩段，又剛好整個在標點的停頓裡、沒有音高
            for i, j in segments(~low[a:b], 1):
                i, j = a + i, a + j
                if voice[i:j].sum() * HOP < VOICED and max(quiet, DIP + 5) < db[i:j].max() < MID and any(s <= i * HOP and j * HOP <= e for s, e in rests) \
                        and not any(s <= i * HOP and j * HOP <= e for s, e in words):
                    add(i, j)
        elif any(s <= a * HOP and b * HOP <= e for s, e in words):
            continue
        elif not any(s <= a * HOP and b * HOP <= e for s, e in rests) and k and db[a:b].max() > -25:
            continue
        else:
            add(a, b)
    whole = []  # 同一段停頓裡的併成一段，中間不要忽有忽無
    for c in sorted(clear):  # 同一段聲音可能先記句尾、再記句首
        near = whole and c[0] - whole[-1][1] < 0.12 and not any(whole[-1][1] <= segs[k][0] * HOP < c[0] for k in spoken)
        whole[-1:] = [(whole[-1][0], max(whole[-1][1], c[1]), max(whole[-1][2], c[2]))] if near else [*whole[-1:], c]
    return whole, unsure


def steady(db):
    """這段底噪能不能重複接長：從頭到尾一樣安靜。忽大忽小的接起來是規律的噠噠聲（12/31 Roger 聽葉縈「夜燈的拿鐵」的雜音：
    挑到的 40 毫秒一半全靜、一半是氣音，平均起來夠安靜，重複貼了 0.4 秒）"""
    return len(db) > 0 and db.max() < DIP and db.max() - db.min() < EVEN


def hush(y, sr, t):
    """把 noises() 找到的改成安靜。有底噪的聲音用旁邊最安靜的 40 毫秒接長填進去，不然會突然全靜"""
    clear, unsure = noises(y, sr, t)
    y = y.copy()
    n = int(FADE * sr)
    ramp = np.linspace(1, 0, n, dtype=np.float32)
    db = levels(y, sr)
    k = int(0.04 / HOP)
    calm = np.convolve(db, np.ones(k) / k, 'valid')
    ok = [i for i in np.nonzero((-75 < calm) & (calm < DIP))[0] if steady(db[i:i + k])]
    at = min(ok, key=lambda i: calm[i]) * int(HOP * sr) if ok and calm.min() > -75 else None  # 有全靜的地方就填全靜
    bed = y[at:at + int(0.04 * sr)] if at is not None else None
    for a, b, _ in clear:
        i, j = max(int(a * sr) - n, 0), min(int(b * sr) + n, len(y))
        fill = np.zeros(j - i, np.float32)
        if bed is not None:
            fill = np.concatenate([bed, bed[::-1]] * ((j - i) // (2 * len(bed)) + 1))[:j - i].copy()
        keep = np.zeros(j - i, np.float32)  # 原本的聲音留多少：兩端漸弱、漸強
        m = min(n, (j - i) // 2)
        keep[:m], keep[len(keep) - m:] = ramp[:m], ramp[:m][::-1]
        if b * sr >= len(y) - n:
            keep[len(keep) - m:] = 0
        if a <= 0:
            keep[:m] = 0
        y[i:j] = y[i:j] * keep + fill * (1 - keep)
    return y, clear, unsure


def main():
    folder = Path(__file__).resolve().parent / 'bakeoff' / 'voice' / 'breezy' / sys.argv[1] / sys.argv[2]
    picks = json.loads((folder / 'pick.json').read_text(encoding='utf-8'))
    count = 0
    for key, p in picks.items():
        y, sr = sf.read(folder / f"{key}_t{p['take']}.wav", dtype='float32')
        clear, unsure = noises(y, sr, p)
        count += bool(clear)
        if '--all' in sys.argv and clear:
            print(f"{key} 第 {p['take']} 次 {clear}")
        if unsure:
            print(f"{key} 第 {p['take']} 次 分不清楚 {unsure}　{p['raw']}")
    print(f'{sys.argv[1]} {sys.argv[2]}：{len(picks)} 句裡有 {count} 句清掉雜音')


if __name__ == '__main__':
    main()
